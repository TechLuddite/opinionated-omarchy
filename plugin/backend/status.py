#!/usr/bin/env python3
"""Read-only multi-pack status helper for the Opinionated Omarchy bar plugin.

Reads ~/.local/share/opinionated/registry.db (auto-discovering the default Omarchy
pack if no registry exists yet), inspects each pack's upstream.db and local.db,
and stores the user's opt-in auto-check interval in SQLite (plugin-prefs.db).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_ROUTERS = (
    "this-device-and-os",
    "omarchy-make-game",
    "omarchy-make-app",
    "omarchy-make-plugin",
    "omarchy-make-theme",
    "omarchy-diagnose-crash",
    "omarchy-contribute",
    "luddite-scout",
)
VALID_INTERVALS = (0, 30, 360, 1440)
HEALTH_RANK = {
    "healthy": 0,
    "rebuild-needed": 1,
    "update-available": 2,
    "incomplete-install": 3,
    "degraded": 4,
}


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def xdg_data_dir():
    env = os.environ.get("XDG_DATA_HOME")
    return Path(env) if env else (Path.home() / ".local" / "share")


def xdg_state_dir():
    env = os.environ.get("XDG_STATE_HOME")
    return Path(env) if env else (Path.home() / ".local" / "state")


def registry_db_path():
    env = os.environ.get("OPINIONATED_REGISTRY_DB")
    return Path(env) if env else (xdg_data_dir() / "opinionated" / "registry.db")


def prefs_db_path():
    env = os.environ.get("OPINIONATED_PREFS_DB")
    return Path(env) if env else (xdg_state_dir() / "opinionated" / "plugin-prefs.db")


def sanitize_text(val, limit=120):
    s = re.sub(r"[<>\r\n\t]+", " ", str(val or "")).strip()
    return s[:limit]


def read_auto_check_minutes():
    p = prefs_db_path()
    if not p.is_file():
        return 0
    try:
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=2.0)
        try:
            row = conn.execute("SELECT value FROM prefs WHERE key = 'auto_check_minutes'").fetchone()
            val = int(row[0]) if row else 0
            return val if val in VALID_INTERVALS else 0
        finally:
            conn.close()
    except (sqlite3.Error, ValueError):
        return 0


def write_auto_check_minutes(minutes):
    val = int(minutes)
    if val not in VALID_INTERVALS:
        raise ValueError(f"unsupported interval: {minutes}")
    p = prefs_db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=3.0)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT OR REPLACE INTO prefs(key, value) VALUES ('auto_check_minutes', ?)", (str(val),))
        conn.commit()
    finally:
        conn.close()
    return val


def file_sha256_prefix(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def quick_check(path):
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
            return bool(row and row[0] == "ok")
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def git_head(repo_dir):
    if not repo_dir or not (Path(repo_dir) / ".git").exists():
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=4, check=False,
        )
        out = res.stdout.strip()
        return out if res.returncode == 0 and len(out) == 40 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def fetch_remote_head(upstream_repo):
    if not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", upstream_repo or ""):
        return "", ""
    url = f"https://api.github.com/repos/{upstream_repo}/commits/main"
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "opinionated-plugin/0.1"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read(262144)
        sha = str(json.loads(raw.decode("utf-8", "replace")).get("sha") or "")
        if re.fullmatch(r"[0-9a-f]{40}", sha):
            return sha, ""
        return "", "invalid sha"
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        return "", sanitize_text(exc, 80)


def load_registered_packs():
    reg = registry_db_path()
    packs = []
    if reg.is_file():
        try:
            conn = sqlite3.connect(f"file:{reg}?mode=ro", uri=True, timeout=2.0)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(
                    "SELECT id, name, upstream_db, local_db, cli_path, repo_dir, upstream_repo, expected_routers "
                    "FROM packs ORDER BY name ASC, id ASC"
                ).fetchall()
                for r in rows[:20]:
                    packs.append(dict(r))
            finally:
                conn.close()
        except sqlite3.Error:
            pass
    if packs:
        return packs

    # Fallback auto-discovery for an installed or sibling Omarchy pack.
    here = Path(__file__).resolve().parent.parent.parent
    candidates = [
        os.environ.get("TDOS_UPSTREAM_DB", ""),
        str(Path.home() / ".agents" / "skills" / "this-device-and-os" / "data" / "upstream.db"),
        str(here / "opinionated-omarchy" / "this-device-and-os" / "data" / "upstream.db"),
    ]
    found_up = next((c for c in candidates if c and Path(c).is_file()), "")
    repo_dir = str(here) if (here / ".git").exists() else ""
    packs.append({
        "id": "omarchy",
        "name": "Omarchy",
        "upstream_db": found_up or candidates[1],
        "local_db": str(xdg_data_dir() / "this-device-and-os" / "local.db"),
        "cli_path": str(Path.home() / ".local" / "bin" / "tdos"),
        "repo_dir": repo_dir,
        "upstream_repo": "TechLuddite/opinionated-omarchy",
        "expected_routers": ",".join(DEFAULT_ROUTERS),
    })
    return packs


def inspect_pack(pack, check_upstream=False):
    pid = sanitize_text(pack.get("id", "unknown"), 64)
    pname = sanitize_text(pack.get("name", pid), 64)
    up_path = Path(pack.get("upstream_db") or "")
    loc_path = Path(pack.get("local_db") or "")

    up_exists = up_path.is_file()
    up_ok = up_exists and quick_check(up_path)
    up_sha = file_sha256_prefix(up_path) if up_exists else ""
    meta = {}
    if up_ok:
        try:
            conn = sqlite3.connect(f"file:{up_path}?mode=ro&immutable=1", uri=True)
            try:
                meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    loc_exists = loc_path.is_file()
    loc_ok = (not loc_exists) or quick_check(loc_path)
    local_active = 0
    local_overrides = 0
    if loc_exists and loc_ok:
        try:
            conn = sqlite3.connect(f"file:{loc_path}?mode=ro", uri=True, timeout=2.0)
            try:
                local_active = conn.execute("SELECT count(*) FROM local_entries WHERE active = 1").fetchone()[0]
                local_overrides = conn.execute(
                    "SELECT count(*) FROM local_entries WHERE active = 1 AND kind = 'override'"
                ).fetchone()[0]
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    expected = [r.strip() for r in str(pack.get("expected_routers") or "").split(",") if r.strip()]
    skills_dir = Path.home() / ".agents" / "skills"
    routers_installed = sum(1 for r in expected if (skills_dir / r / "SKILL.md").exists())

    built_commit = sanitize_text(meta.get("git_commit", ""), 40)
    repo_commit = git_head(pack.get("repo_dir", ""))
    remote_commit = ""
    update_state = "unchecked"
    update_error = ""

    if repo_commit and built_commit and repo_commit != built_commit:
        update_state = "rebuild-needed"

    if check_upstream:
        remote_commit, update_error = fetch_remote_head(pack.get("upstream_repo", ""))
        if update_error:
            if update_state == "unchecked":
                update_state = "check-failed"
        elif remote_commit:
            if (built_commit and remote_commit != built_commit) or (repo_commit and remote_commit != repo_commit):
                update_state = "update-available"
            elif update_state != "rebuild-needed":
                update_state = "up-to-date"

    if not up_exists or not up_ok or not loc_ok:
        health = "degraded"
    elif expected and routers_installed < len(expected):
        health = "incomplete-install"
    elif update_state in ("update-available", "rebuild-needed"):
        health = update_state
    else:
        health = "healthy"

    return {
        "id": pid,
        "name": pname,
        "health": health,
        "upstreamOk": up_ok,
        "upstreamSha": up_sha,
        "corpusCount": int(meta.get("corpus_count") or 0),
        "skillCount": int(meta.get("skill_count") or 0),
        "localActive": int(local_active),
        "localOverrides": int(local_overrides),
        "routersInstalled": int(routers_installed),
        "routersExpected": len(expected),
        "updateState": update_state,
        "builtCommit": built_commit[:10],
        "remoteCommit": remote_commit[:10],
        "updateError": update_error,
    }


def collect_all(check_upstream=False):
    raw_packs = load_registered_packs()
    results = [inspect_pack(p, check_upstream=check_upstream) for p in raw_packs]
    overall = "healthy"
    for r in results:
        if HEALTH_RANK.get(r["health"], 0) > HEALTH_RANK.get(overall, 0):
            overall = r["health"]
    return {
        "overallHealth": overall,
        "checkedAt": utc_now(),
        "autoCheckMinutes": read_auto_check_minutes(),
        "packs": results,
    }


def main():
    ap = argparse.ArgumentParser(description="Multi-pack status helper for Opinionated plugin.")
    ap.add_argument("--check-upstream", action="store_true")
    ap.add_argument("--set-interval", type=int, default=None)
    args = ap.parse_args()

    if args.set_interval is not None:
        write_auto_check_minutes(args.set_interval)
    print(json.dumps(collect_all(check_upstream=args.check_upstream)))


if __name__ == "__main__":
    main()
