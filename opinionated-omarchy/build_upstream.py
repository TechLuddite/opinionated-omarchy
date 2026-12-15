#!/usr/bin/env python3
"""Build upstream.db for the this-device-and-os skill.

Reads:
  - research/data/problems.jsonl
  - research/data/categories.json
  - stock Omarchy skills under /usr/share/omarchy/default/agents/skills (or --skills-dir)

Writes:
  - opinionated-omarchy/this-device-and-os/data/upstream.db (derived, gitignored)

Rebuilt atomically in a temporary file and renamed into place so partial builds
never corrupt an active database. Uses DELETE journal mode and VACUUM so the
resulting single-file database can be opened read-only on immutable mounts.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CORPUS = REPO_ROOT / "research" / "data" / "problems.jsonl"
DEFAULT_CATEGORIES = REPO_ROOT / "research" / "data" / "categories.json"
DEFAULT_SKILLS_DIR = Path("/usr/share/omarchy/default/agents/skills")
DEFAULT_EXTRA_SKILLS_DIR = Path(__file__).resolve().parent / "vendor"
DEFAULT_OUT = Path(__file__).resolve().parent / "this-device-and-os" / "data" / "upstream.db"

# Pinned TechLuddite/Luddite-Scout v0.4.0 (commit 949c34b, MIT) bin/scout hash.
LUDDITE_SCOUT_SHA256 = "bb35050c383e274a3d873c3292a17c079398591d71b53b11d56304098c91909b"
LUDDITE_SCOUT_COMMIT = "949c34b1d7afc485166708702b16f3da3d0aab05"

VALID = {
    "severity": {"critical", "high", "medium", "low"},
    "frequency": {"very-common", "common", "occasional", "rare"},
    "audit_status": {"ok", "corrected", "unaudited", "gapfill-unaudited"},
    "audit_confidence": {"high", "medium", "low"},
}

# Non-markdown or scaffold assets embedded so skillbench and offline installs stay self-contained.
ASSET_FILES = (
    ("omarchy-make-app", "scaffold"),
    ("omarchy-make-app", "templates.md"),
    ("omarchy-make-game", "template.html"),
)

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE categories (
    key   TEXT PRIMARY KEY,
    label TEXT NOT NULL
);

CREATE TABLE problems (
    id               INTEGER PRIMARY KEY,
    slug             TEXT NOT NULL UNIQUE,
    title            TEXT,
    category         TEXT REFERENCES categories(key),
    symptom          TEXT NOT NULL,
    cause            TEXT,
    fix              TEXT NOT NULL,
    verify           TEXT,
    severity         TEXT CHECK (severity IN ('critical','high','medium','low')),
    frequency        TEXT CHECK (frequency IN ('very-common','common','occasional','rare')),
    danger           TEXT,
    audit_status     TEXT CHECK (audit_status IN ('ok','corrected','unaudited','gapfill-unaudited')),
    audit_confidence TEXT CHECK (audit_confidence IN ('high','medium','low')),
    audit_note       TEXT,
    cause_reconciled TEXT,
    checked_against  TEXT
);

CREATE INDEX idx_problems_category  ON problems(category);
CREATE INDEX idx_problems_severity  ON problems(severity);
CREATE INDEX idx_problems_frequency ON problems(frequency);

CREATE TABLE problem_tags (
    problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
    tag        TEXT NOT NULL,
    PRIMARY KEY (problem_id, tag)
);
CREATE INDEX idx_tags_tag ON problem_tags(tag);

CREATE TABLE problem_sources (
    problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
    url        TEXT NOT NULL,
    PRIMARY KEY (problem_id, url)
);
CREATE INDEX idx_sources_url ON problem_sources(url);

CREATE VIRTUAL TABLE problems_fts USING fts5(
    symptom,
    title,
    cause,
    fix,
    tags,
    problem_id UNINDEXED,
    tokenize = "unicode61 remove_diacritics 2"
);

CREATE TABLE skills (
    name        TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    files_json  TEXT NOT NULL
);

CREATE TABLE skill_docs (
    id         INTEGER PRIMARY KEY,
    skill_name TEXT NOT NULL REFERENCES skills(name) ON DELETE CASCADE,
    filename   TEXT NOT NULL,
    title      TEXT,
    body       TEXT NOT NULL,
    UNIQUE(skill_name, filename)
);

CREATE TABLE skill_sections (
    id         INTEGER PRIMARY KEY,
    section_id TEXT NOT NULL UNIQUE,
    skill_name TEXT NOT NULL REFERENCES skills(name) ON DELETE CASCADE,
    filename   TEXT NOT NULL,
    heading    TEXT NOT NULL,
    level      INTEGER NOT NULL,
    seq        INTEGER NOT NULL,
    body       TEXT NOT NULL
);
CREATE INDEX idx_skill_sections_skill ON skill_sections(skill_name, filename, seq);

CREATE VIRTUAL TABLE skill_sections_fts USING fts5(
    heading,
    skill_name,
    filename,
    body,
    section_id UNINDEXED,
    tokenize = "unicode61 remove_diacritics 2"
);

CREATE TABLE assets (
    name       TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL REFERENCES skills(name) ON DELETE CASCADE,
    filename   TEXT NOT NULL,
    mode       INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    size       INTEGER NOT NULL,
    content    BLOB NOT NULL
);
"""


def detect_omarchy_version():
    try:
        res = subprocess.run(
            ["pacman", "-Q", "omarchy"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if res.returncode == 0:
            parts = res.stdout.strip().split()
            if len(parts) >= 2:
                return parts[1]
    except OSError:
        pass
    return "unknown"


def detect_git_commit(repo_root=REPO_ROOT):
    try:
        res = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        out = res.stdout.strip()
        if res.returncode == 0 and len(out) == 40:
            return out
    except OSError:
        pass
    return ""


def parse_frontmatter(text):
    """Return (meta_dict, body_without_frontmatter)."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    meta = {}
    current_key = None
    block_lines = []
    block_mode = None

    def flush():
        nonlocal current_key, block_lines, block_mode
        if current_key is not None and block_mode is not None:
            joined = " ".join(s.strip() for s in block_lines if s.strip()) if block_mode == ">" else "\n".join(block_lines)
            meta[current_key] = joined.strip()
        current_key = None
        block_lines = []
        block_mode = None

    for raw in lines[1:end_idx]:
        if block_mode is not None and (raw.startswith(" ") or raw.startswith("\t") or not raw.strip()):
            block_lines.append(raw.strip() if block_mode == ">" else raw.lstrip())
            continue
        flush()
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", raw)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">", ">-", "|", "|-"):
            current_key = key
            block_mode = val[0]
            block_lines = []
        else:
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            meta[key] = val
    flush()

    body = "\n".join(lines[end_idx + 1:]).lstrip("\n")
    return meta, body


def slugify(text):
    s = re.sub(r"`([^`]*)`", r"\1", text.lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "section"


OMARCHY_TOPICS = ("hyprland", "shell", "theming", "apps", "system", "hooks", "capture")


def retool_skill_description(skill_name, desc):
    """Rewrite stock-skill cross-references in skill descriptions for tdos use."""
    text = desc
    text = re.sub(
        r"Making a new theme, shell plugin, app, or game follows omarchy-make-theme, "
        r"omarchy-make-plugin, omarchy-make-app, or omarchy-make-game instead, and "
        r"reporting a bug or contributing upstream follows omarchy-contribute\.",
        "New themes, plugins, apps, games, crash diagnosis, and upstream bugs are served via "
        "`tdos skill omarchy-make-theme`, `omarchy-make-plugin`, `omarchy-make-app`, "
        "`omarchy-make-game`, `omarchy-diagnose-crash`, and `omarchy-contribute`.",
        text,
    )
    text = text.replace("belong to the omarchy skill.", "belong to `tdos skill omarchy`.")
    text = text.replace(
        "follows the omarchy-contribute skill.",
        "follows `tdos skill omarchy-contribute`.",
    )
    return text


def retool_skill_doc(skill_name, filename, body):
    """Retool stock Omarchy skill markdown so all cross-links and assets use tdos."""
    text = body

    # 1. Rewrite companion markdown links (`[hyprland.md](hyprland.md)` and bare references)
    #    inside the omarchy skill into explicit `tdos skill omarchy <topic>` commands.
    if skill_name == "omarchy":
        for topic in OMARCHY_TOPICS:
            text = re.sub(
                rf"\[`?{topic}\.md`?\]\({topic}\.md\)",
                f"`tdos skill omarchy {topic}`",
                text,
            )
            text = re.sub(
                rf"(?<![/\w-])`?{topic}\.md`?(?![/\w-])",
                f"`tdos skill omarchy {topic}`",
                text,
            )

        text = text.replace(
            "Making something new has a skill of its own: `omarchy-make-theme`, "
            "`omarchy-make-plugin`, `omarchy-make-app`, and `omarchy-make-game`. "
            "Reporting a bug or contributing a fix upstream follows `omarchy-contribute`.",
            "For new artifacts, crash diagnosis, or upstream bugs, fetch the matching `tdos` guide: "
            "`tdos skill omarchy-make-theme`, `tdos skill omarchy-make-plugin`, "
            "`tdos skill omarchy-make-app`, `tdos skill omarchy-make-game`, "
            "`tdos skill omarchy-diagnose-crash`, or `tdos skill omarchy-contribute`. "
            "For troubleshooting symptoms or hardware quirks, run `tdos search \"<symptom>\"`. "
            "For local machine overrides, run `tdos context`.",
        )
        text = text.replace(
            "Follow the omarchy-contribute skill",
            "Run `tdos skill omarchy-contribute`",
        )
        text = re.sub(
            r"follows the omarchy-make-plugin skill\.",
            "follows `tdos skill omarchy-make-plugin`.",
            text,
        )
        text = re.sub(
            r"Follow the omarchy-make-plugin\s+skill for the QML you write in it\.",
            "Follow `tdos skill omarchy-make-plugin` for the QML you write in it.",
            text,
        )
        text = text.replace(
            "Making a new theme follows the omarchy-make-theme skill.",
            "Making a new theme follows `tdos skill omarchy-make-theme`.",
        )

    # 2. Rewrite omarchy-diagnose-crash cross-reference away from hidden $OMARCHY_PATH skill file.
    if skill_name == "omarchy-diagnose-crash":
        text = re.sub(
            r"follow the omarchy-contribute skill\s*\(`\$OMARCHY_PATH/default/agents/skills/omarchy-contribute/SKILL\.md`\)",
            "run `tdos skill omarchy-contribute`",
            text,
        )
        text = text.replace(
            "follow the omarchy-contribute skill",
            "run `tdos skill omarchy-contribute`",
        )

    # 3. Rewrite omarchy-make-app scaffold / templates.md / patterns.md references to tdos commands.
    if skill_name == "omarchy-make-app":
        if filename == "SKILL.md":
            text = text.replace(
                "`templates.md` has the starter files;",
                "`tdos skill omarchy-make-app templates` holds the starter files;",
            )
            text = text.replace(
                'in the empty project directory, run `scaffold <name> "<Display Name>"` '
                "from this skill's directory. It writes every file in `templates.md`",
                'in the empty project directory, run `tdos scaffold <name> "<Display Name>"`. '
                "It writes every starter file from `omarchy-make-app/templates.md`",
            )
            text = text.replace(
                "Read the template for a file in `templates.md` only when you change that file.",
                "Read the template for a file with `tdos skill omarchy-make-app templates <file>` "
                "only when you change that file.",
            )
            text = text.replace(
                "read `patterns.md`: a working two-pane window",
                "run `tdos skill omarchy-make-app patterns`: a working two-pane window",
            )
            text = text.replace(
                "as `templates.md` shows",
                "as `tdos skill omarchy-make-app templates PKGBUILD` shows",
            )
        elif filename == "templates.md":
            text = text.replace(
                "Read this when starting an app from the omarchy-make-app skill.",
                'Starter templates for `tdos skill omarchy-make-app` (normally generated via `tdos scaffold <name> "<Display Name>"`).',
            )

    # 4. Rewrite omarchy-make-game template.html copy command away from $SKILL_DIR.
    if skill_name == "omarchy-make-game" and filename == "SKILL.md":
        text = text.replace(
            "Every game starts from `template.html` beside this file:",
            "Every game starts from the embedded `omarchy-make-game/template.html` asset "
            "(extracted with `tdos asset omarchy-make-game/template.html ~/Games/vibes/<name>/index.html`):",
        )
        text = text.replace(
            "Below, `SKILL_DIR` is the directory you read this file from "
            "(such as `~/.agents/skills/omarchy-make-game`).",
            "Extract `template.html` with `tdos asset` directly into the game directory.",
        )
        text = text.replace(
            'cp "$SKILL_DIR/template.html" ~/Games/vibes/<name>/index.html',
            "tdos asset omarchy-make-game/template.html ~/Games/vibes/<name>/index.html",
        )

    return text


def split_markdown_sections(skill_name, filename, body):
    """Split markdown into sections on H2/H3 headings, ignoring headings inside code fences."""
    lines = body.splitlines()
    doc_title = None
    sections = []
    cur_heading = "Overview"
    cur_level = 1
    cur_lines = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def emit():
        text = "\n".join(cur_lines).strip()
        if text:
            sections.append((cur_heading, cur_level, text))

    for line in lines:
        fence_match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            cur_lines.append(line)
            continue

        if not in_fence:
            h1 = re.match(r"^#\s+(.+)$", line)
            if h1 and doc_title is None:
                doc_title = h1.group(1).strip()
                cur_heading = doc_title
                cur_lines.append(line)
                continue
            h = re.match(r"^(#{2,3})\s+(.+)$", line)
            if h:
                emit()
                cur_level = len(h.group(1))
                cur_heading = h.group(2).strip()
                cur_lines = [line]
                continue

        cur_lines.append(line)
    emit()

    used_slugs = Counter()
    result = []
    prefix = f"skill:{skill_name}" if filename == "SKILL.md" else f"skill:{skill_name}/{filename}"
    for seq, (heading, level, text) in enumerate(sections, 1):
        base = slugify(heading)[:48]
        used_slugs[base] += 1
        slug = base if used_slugs[base] == 1 else f"{base}-{used_slugs[base]}"
        section_id = f"{prefix}#{slug}"
        result.append((section_id, heading, level, seq, text))

    return doc_title or skill_name, result


def norm_problem(rec, coercions):
    out = {}
    for col, valid in VALID.items():
        raw = (rec.get(col) or "").strip().lower()
        if raw and raw not in valid:
            coercions[f"{col}={raw!r}"] += 1
            raw = ""
        out[col] = raw or None

    tags = rec.get("applies_to") or []
    if isinstance(tags, str):
        tags = [tags]
    clean_tags = []
    for t in tags:
        t = re.sub(r"[\s_]+", "-", str(t).strip().lower()).strip("-")
        if t and t not in clean_tags:
            clean_tags.append(t)

    sources = rec.get("sources") or []
    if isinstance(sources, str):
        sources = [sources]
    clean_sources, seen_src = [], set()
    for s in sources:
        s = str(s).strip()
        if s.startswith(("http://", "https://")) and s not in seen_src:
            seen_src.add(s)
            clean_sources.append(s)

    out.update(
        slug=str(rec.get("slug") or "").strip(),
        title=(rec.get("title") or "").strip() or None,
        category=(rec.get("category") or "").strip() or None,
        symptom=(rec.get("symptom") or "").strip(),
        cause=(rec.get("cause") or "").strip() or None,
        fix=(rec.get("fix") or "").strip(),
        verify=(rec.get("verify") or "").strip() or None,
        danger=(rec.get("danger") or "").strip() or None,
        audit_note=(rec.get("audit_note") or "").strip() or None,
        cause_reconciled=(rec.get("cause_reconciled") or "").strip() or None,
        checked_against=(rec.get("checked_against") or "").strip() or None,
        tags=clean_tags,
        sources=clean_sources,
    )
    return out


# Extra vendored tool assets embedded alongside stock assets (skill_name, filename, expected_sha256).
EXTRA_ASSET_FILES = (
    ("luddite-scout", "scout", LUDDITE_SCOUT_SHA256),
)


def build(corpus_path, categories_path, skills_dir, out_path, omarchy_version=None, extra_skills_dir=DEFAULT_EXTRA_SKILLS_DIR):
    if not corpus_path.exists():
        raise FileNotFoundError(f"corpus not found: {corpus_path}")
    if not categories_path.exists():
        raise FileNotFoundError(f"categories not found: {categories_path}")
    if not skills_dir.is_dir():
        raise FileNotFoundError(f"skills dir not found: {skills_dir}")

    categories = json.loads(categories_path.read_text(encoding="utf-8"))
    raw_records = []
    with corpus_path.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw_records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{corpus_path}:{line_no}: {exc}") from exc

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(str(tmp_path))
    try:
        conn.executescript(SCHEMA_SQL)

        for key, label in sorted(categories.items()):
            conn.execute("INSERT INTO categories(key, label) VALUES (?, ?)", (key, label))

        coercions = Counter()
        problem_count = 0
        for rec in raw_records:
            p = norm_problem(rec, coercions)
            if not p["slug"] or not p["symptom"] or not p["fix"]:
                continue
            cur = conn.execute(
                """INSERT INTO problems (
                    slug, title, category, symptom, cause, fix, verify,
                    severity, frequency, danger, audit_status, audit_confidence,
                    audit_note, cause_reconciled, checked_against
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    p["slug"], p["title"], p["category"], p["symptom"], p["cause"],
                    p["fix"], p["verify"], p["severity"], p["frequency"], p["danger"],
                    p["audit_status"], p["audit_confidence"], p["audit_note"],
                    p["cause_reconciled"], p["checked_against"],
                ),
            )
            pid = cur.lastrowid
            for tag in p["tags"]:
                conn.execute("INSERT INTO problem_tags(problem_id, tag) VALUES (?, ?)", (pid, tag))
            for url in p["sources"]:
                conn.execute("INSERT INTO problem_sources(problem_id, url) VALUES (?, ?)", (pid, url))
            conn.execute(
                """INSERT INTO problems_fts(symptom, title, cause, fix, tags, problem_id)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    p["symptom"],
                    p["title"] or "",
                    p["cause"] or "",
                    p["fix"],
                    " ".join(p["tags"]),
                    pid,
                ),
            )
            problem_count += 1

        skill_dirs_to_index = [skills_dir]
        if extra_skills_dir and Path(extra_skills_dir).is_dir():
            skill_dirs_to_index.append(Path(extra_skills_dir))

        skill_count = 0
        section_count = 0
        doc_count = 0
        for sroot in skill_dirs_to_index:
            for skill_path in sorted(sroot.iterdir()):
                if not skill_path.is_dir():
                    continue
                skill_md = skill_path / "SKILL.md"
                if not skill_md.is_file():
                    continue
                skill_name = skill_path.name
                meta, _ = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
                raw_desc = meta.get("description") or f"Omarchy stock skill {skill_name}"
                description = retool_skill_description(skill_name, raw_desc)
                md_files = sorted(
                    p.name for p in skill_path.iterdir()
                    if p.is_file() and p.suffix == ".md"
                )
                # Keep SKILL.md first in files_json for predictable display order.
                md_files = ["SKILL.md"] + [f for f in md_files if f != "SKILL.md"]
                conn.execute(
                    "INSERT INTO skills(name, description, files_json) VALUES (?, ?, ?)",
                    (skill_name, description, json.dumps(md_files)),
                )
                skill_count += 1

                for fn in md_files:
                    raw_text = (skill_path / fn).read_text(encoding="utf-8")
                    _, raw_body = parse_frontmatter(raw_text)
                    body = retool_skill_doc(skill_name, fn, raw_body)
                    doc_title, sections = split_markdown_sections(skill_name, fn, body)
                    conn.execute(
                        "INSERT INTO skill_docs(skill_name, filename, title, body) VALUES (?, ?, ?, ?)",
                        (skill_name, fn, doc_title, body),
                    )
                    doc_count += 1
                    for section_id, heading, level, seq, sec_body in sections:
                        conn.execute(
                            """INSERT INTO skill_sections(
                                section_id, skill_name, filename, heading, level, seq, body
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (section_id, skill_name, fn, heading, level, seq, sec_body),
                        )
                        conn.execute(
                            """INSERT INTO skill_sections_fts(
                                heading, skill_name, filename, body, section_id
                            ) VALUES (?, ?, ?, ?, ?)""",
                            (heading, skill_name, fn, sec_body, section_id),
                        )
                        section_count += 1

        asset_count = 0
        for skill_name, filename in ASSET_FILES:
            src = skills_dir / skill_name / filename
            if not src.is_file():
                continue
            raw_bytes = src.read_bytes()
            mode = src.stat().st_mode & 0o777
            digest = hashlib.sha256(raw_bytes).hexdigest()
            asset_name = f"{skill_name}/{filename}"
            conn.execute(
                """INSERT INTO assets(name, skill_name, filename, mode, sha256, size, content)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (asset_name, skill_name, filename, mode, digest, len(raw_bytes), raw_bytes),
            )
            asset_count += 1

        if extra_skills_dir and Path(extra_skills_dir).is_dir():
            for skill_name, filename, expected_sha in EXTRA_ASSET_FILES:
                src = Path(extra_skills_dir) / skill_name / filename
                if not src.is_file():
                    continue
                raw_bytes = src.read_bytes()
                digest = hashlib.sha256(raw_bytes).hexdigest()
                if expected_sha and digest != expected_sha:
                    raise ValueError(
                        f"SHA-256 mismatch for {src}: got {digest}, expected {expected_sha}"
                    )
                mode = src.stat().st_mode & 0o777
                asset_name = f"{skill_name}/{filename}"
                conn.execute(
                    """INSERT INTO assets(name, skill_name, filename, mode, sha256, size, content)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (asset_name, skill_name, filename, mode, digest, len(raw_bytes), raw_bytes),
                )
                asset_count += 1

        corpus_sha256 = hashlib.sha256(Path(corpus_path).read_bytes()).hexdigest()
        git_commit = detect_git_commit(REPO_ROOT)
        meta_rows = {
            "schema_version": "1",
            "pack_id": "omarchy",
            "pack_name": "Omarchy",
            "upstream_repo": "TechLuddite/opinionated-omarchy",
            "git_commit": git_commit,
            "corpus_sha256": corpus_sha256,
            "built_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "omarchy_version": omarchy_version or detect_omarchy_version(),
            "luddite_scout_commit": LUDDITE_SCOUT_COMMIT,
            "corpus_count": str(problem_count),
            "skill_count": str(skill_count),
            "doc_count": str(doc_count),
            "section_count": str(section_count),
            "asset_count": str(asset_count),
        }
        for k, v in meta_rows.items():
            conn.execute("INSERT INTO meta(key, value) VALUES (?, ?)", (k, v))

        conn.commit()
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.execute("VACUUM")
        conn.close()
    except Exception:
        conn.close()
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    os.replace(tmp_path, out_path)
    out_sha256 = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {
        "out": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "sha256": out_sha256,
        "git_commit": git_commit,
        "problems": problem_count,
        "skills": skill_count,
        "docs": doc_count,
        "sections": section_count,
        "assets": asset_count,
        "omarchy_version": meta_rows["omarchy_version"],
        "coercions": dict(coercions),
    }


def main():
    ap = argparse.ArgumentParser(description="Build upstream.db for this-device-and-os.")
    ap.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    ap.add_argument("--categories", type=Path, default=DEFAULT_CATEGORIES)
    ap.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS_DIR)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--omarchy-version", default=None)
    args = ap.parse_args()

    summary = build(
        args.corpus,
        args.categories,
        args.skills_dir,
        args.out,
        omarchy_version=args.omarchy_version,
    )
    print(
        f"built {summary['out']} ({summary['size_bytes']:,} bytes): "
        f"{summary['problems']} corpus records, {summary['skills']} skills "
        f"({summary['docs']} docs, {summary['sections']} sections), "
        f"{summary['assets']} assets, omarchy {summary['omarchy_version']}"
    )
    if summary["coercions"]:
        print(f"coercions: {summary['coercions']}", file=sys.stderr)


if __name__ == "__main__":
    main()
