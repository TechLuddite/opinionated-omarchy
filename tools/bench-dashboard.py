#!/usr/bin/env python3
"""Live multi-model A/B bench telemetry and progress dashboard for skillbench.

Reads skillbench's SQLite database in read-only mode alongside local llama.cpp
slot telemetry and host GPU/RAM stats, and renders a compact ANSI terminal
dashboard comparing a baseline variant (default: stock) against a skill variant
(default: skill:this-device-and-os).
"""

import argparse
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO / "skillbench" / "data" / "skillbench.db"
DEFAULT_BENCHES = REPO / "skillbench" / "benches"

RST = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
MAGENTA = "\033[35m"

_BENCH_TASK_CACHE = {}


def short_model(name):
    s = (name or "").replace("@pi", "")
    if "gemma4-26b" in s:
        return "Gemma4-26B", "G4"
    if "qwen4-35b" in s:
        return "Qwen4-35B", "Q4"
    if "devstral" in s:
        return "Devstral-24B", "DV"
    if "qwen3-coder" in s:
        return "Qwen3Coder", "QC"
    if "qwen3.8" in s:
        return "Qwen3.8-27B", "Q3"
    if "inkling" in s:
        return "Inkling-2M", "IK"
    if "muse" in s:
        return "Muse-30B", "MU"
    if "nemotron" in s:
        return "Nemotron-4B", "NM"
    return s[:14], (s[:2].upper() if s else "??")


def bench_task_ids(bench_name, benches_dir=DEFAULT_BENCHES):
    key = (str(benches_dir), bench_name)
    if key in _BENCH_TASK_CACHE:
        return _BENCH_TASK_CACHE[key]
    p = Path(benches_dir) / f"{bench_name}.yaml"
    tasks = []
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="replace")
        tasks = re.findall(r"^\s*-\s+id:\s*([A-Za-z0-9._-]+)\s*$", txt, re.M)
    _BENCH_TASK_CACHE[key] = tasks
    return tasks


def fetch_json(url, timeout=1.2):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def read_gpu():
    try:
        p = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if p.returncode == 0 and p.stdout.strip():
            parts = [x.strip() for x in p.stdout.strip().splitlines()[0].split(",")]
            if len(parts) == 6:
                raw_name = parts[0].replace("NVIDIA GeForce ", "").replace("NVIDIA ", "")
                return {
                    "name": raw_name[:16],
                    "util": int(float(parts[1])),
                    "vram_used": int(float(parts[2])),
                    "vram_total": int(float(parts[3])),
                    "temp": float(parts[4]),
                    "power": float(parts[5]),
                }
    except Exception:
        pass
    return None


def read_host_mem_load():
    avail_gb, total_gb = 0.0, 0.0
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    total_gb = int(line.split()[1]) / 1048576.0
                elif line.startswith("MemAvailable:"):
                    avail_gb = int(line.split()[1]) / 1048576.0
    except OSError:
        pass
    try:
        load = os.getloadavg()[0]
    except OSError:
        load = 0.0
    return avail_gb, total_gb, load


def read_slot(port):
    if not port:
        return {"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0}
    data = fetch_json(f"http://127.0.0.1:{port}/slots", timeout=1.2)
    if isinstance(data, list) and data:
        s = data[0]
        return {
            "up": True,
            "busy": bool(s.get("is_processing")),
            "n_ctx": int(s.get("n_ctx") or 65536),
            "prompt_tok": int(s.get("n_prompt_tokens") or 0),
        }
    return {"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0}


def parse_utc(ts):
    if not ts:
        return None
    try:
        dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        try:
            return datetime.datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=datetime.timezone.utc
            )
        except ValueError:
            return None


def read_db(db_path=DEFAULT_DB):
    db_file = Path(db_path)
    if not db_file.is_file():
        return None, [], [], 0, 0
    conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute(
            """
            SELECT r.id, b.name AS bench, r.status, r.started_at, r.params, r.repeats, r.variants, r.models
            FROM bench_run r JOIN bench b ON b.id = r.bench_id
            ORDER BY CASE WHEN r.status = 'running' THEN 0 ELSE 1 END, r.id DESC
            LIMIT 1
            """
        ).fetchone()
        if not run:
            return None, [], [], 0, 0
        cases = conn.execute(
            """
            SELECT c.id, c.task_id, c.model, c.variant, c.status, c.latency_s,
                   c.prompt_tokens, c.completion_tokens, c.request, c.error, c.created_at,
                   (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post') AS n_post,
                   (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post' AND g.passed=1) AS k_post
            FROM case_result c
            WHERE c.run_id = ?
            ORDER BY c.id ASC
            """,
            (run["id"],),
        ).fetchall()
        # Group contiguous recent runs sharing the active run's model list
        same_ids = []
        for r_row in conn.execute(
            "SELECT id, models, status FROM bench_run WHERE id <= ? ORDER BY id DESC LIMIT 30",
            (run["id"],),
        ):
            if r_row["models"] == run["models"]:
                same_ids.append(r_row["id"])
            else:
                break
        suite_start = min(same_ids) if same_ids else run["id"]
        suite_cases = conn.execute(
            """
            SELECT c.id, c.task_id, c.model, c.variant, c.status, c.latency_s,
                   c.prompt_tokens, c.completion_tokens, c.request,
                   (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post') AS n_post,
                   (SELECT count(*) FROM grade g WHERE g.case_id=c.id AND g.grader='post' AND g.passed=1) AS k_post
            FROM case_result c
            JOIN bench_run r ON r.id = c.run_id
            WHERE c.run_id >= ? AND r.models = ? AND r.status = 'done'
            ORDER BY c.id ASC
            """,
            (suite_start, run["models"]),
        ).fetchall()
        n_suite_runs = conn.execute(
            "SELECT count(*) FROM bench_run WHERE id >= ? AND models = ?",
            (suite_start, run["models"]),
        ).fetchone()[0]
        n_suite_done = conn.execute(
            "SELECT count(*) FROM bench_run WHERE id >= ? AND models = ? AND status = 'done'",
            (suite_start, run["models"]),
        ).fetchone()[0]
        return (
            dict(run),
            [dict(x) for x in cases],
            [dict(x) for x in suite_cases],
            int(n_suite_runs),
            int(n_suite_done),
        )
    finally:
        conn.close()


def agg_arm(cases, model, variant):
    mine = [c for c in cases if c["model"] == model and c["variant"] == variant]
    n_cases = len(mine)
    k_post = sum(c["k_post"] or 0 for c in mine)
    n_post = sum(c["n_post"] or 0 for c in mine)
    perfect = sum(1 for c in mine if c["n_post"] and c["k_post"] == c["n_post"])
    errs = sum(1 for c in mine if c["status"] != "ok")
    lat = sum(c["latency_s"] or 0.0 for c in mine)
    fresh = cached = out_tok = peak = tools = terrs = 0
    for c in mine:
        st = json.loads(c["request"] or "{}").get("stats") or {}
        fresh += int(st.get("input_fresh") or c["prompt_tokens"] or 0)
        cached += int(st.get("input_cached") or 0)
        out_tok += int(st.get("output") or c["completion_tokens"] or 0)
        peak = max(peak, int(st.get("context_peak") or 0))
        tools += int(st.get("tool_calls") or 0)
        terrs += int(st.get("tool_errors") or 0)
    pct = (100.0 * k_post / n_post) if n_post else 0.0
    return {
        "cases": n_cases,
        "k": k_post,
        "n": n_post,
        "pct": pct,
        "perfect": perfect,
        "errs": errs,
        "lat": lat,
        "fresh": fresh,
        "cached": cached,
        "out": out_tok,
        "peak": peak,
        "tools": tools,
        "terrs": terrs,
    }


def fmt_k(v):
    if v >= 1_000_000:
        return f"{v/1_000_000:.2f}M"
    if v >= 10_000:
        return f"{v/1_000:.1f}k"
    return f"{v:,}"


def fmt_dur(sec):
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m"
    return f"{m}m{s:02d}s"


def fmt_bar(done, total, width=20):
    total = max(1, total)
    frac = min(1.0, max(0.0, done / total))
    filled = int(round(frac * width))
    return f"{GREEN}{'#' * filled}{DIM}{'.' * (width - filled)}{RST} {frac*100:5.1f}%"


def fmt_slot(s):
    if not s["up"]:
        return f"{RED}DOWN{RST}"
    state = f"{GREEN}BUSY{RST}" if s["busy"] else f"{DIM}IDLE{RST}"
    pct = 100.0 * s["prompt_tok"] / max(1, s["n_ctx"])
    return f"{state} ctx={fmt_k(s['prompt_tok'])}/{fmt_k(s['n_ctx'])} ({pct:4.1f}%)"


def col(txt, width):
    vis = len(re.sub(r"\033\[[0-9;]*m", "", txt))
    return txt + (" " * max(0, width - vis))


def build_lines(cfg, cols=124, rows=34, now_utc=None, s_remote=None, s_local=None, gpu=None, host_stats=None):
    w = max(92, min(cols, 150))
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    now_local = now_utc.astimezone().strftime("%H:%M:%S")

    run, cases, suite_cases, n_suite_runs, n_suite_done = read_db(cfg.db)
    if s_remote is None:
        s_remote = read_slot(cfg.remote_port)
    if s_local is None:
        s_local = read_slot(cfg.local_port)
    if gpu is None:
        gpu = read_gpu()
    if host_stats is None:
        host_stats = read_host_mem_load()
    mem_avail, mem_total, load1 = host_stats

    models = []
    if run:
        try:
            raw_m = json.loads(run["models"] or "[]")
        except Exception:
            raw_m = []
        seen = set()
        for m in raw_m:
            m_pi = m if m.endswith("@pi") else f"{m}@pi"
            if m_pi not in seen:
                seen.add(m_pi)
                models.append(m_pi)
        for c in cases:
            if c["model"] not in seen:
                seen.add(c["model"])
                models.append(c["model"])

    model_labels = " + ".join(short_model(m)[0] for m in models) if models else "Idle"
    lines = []
    title = f" STOCK vs OPINIONATED (tdos) | {model_labels} | {now_local} "
    lines.append(f"{BOLD}{CYAN}{title[:w]}{RST}")
    lines.append(f"{DIM}{'-' * w}{RST}")

    task_ids = []
    by_mt = {}
    if run:
        task_ids = bench_task_ids(run["bench"], cfg.benches_dir)
        try:
            variants = json.loads(run["variants"] or "[]")
        except Exception:
            variants = [cfg.baseline, cfg.variant]
        n_vars = max(1, len(variants))
        n_models = max(1, len(models))
        repeats = int(run["repeats"] or 1)
        total_cases = len(task_ids) * n_vars * n_models * repeats if task_ids else max(1, len(cases))

        for c in cases:
            by_mt.setdefault((c["model"], c["task_id"]), {})[c["variant"]] = c

        started = parse_utc(run["started_at"])
        elapsed_s = (now_utc - started).total_seconds() if started else 0.0
        done_cases = len(cases)
        if done_cases > 0 and run["status"] == "running":
            rem_cases = max(0, total_cases - done_cases)
            eta_txt = f"ETA ~{fmt_dur((elapsed_s / done_cases) * rem_cases)}"
        elif run["status"] == "running":
            eta_txt = "ETA ..."
        else:
            eta_txt = "COMPLETE"

        cloud_txt = ""
        if cfg.cloud_start and cfg.cloud_rate > 0:
            c_start = parse_utc(cfg.cloud_start)
            if c_start:
                c_hrs = max(0.0, (now_utc - c_start).total_seconds() / 3600.0)
                cloud_txt = f" | {cfg.remote_label} {c_hrs*60:.0f}m (~${c_hrs * cfg.cloud_rate:.2f})"

        st_col = GREEN if run["status"] == "running" else CYAN
        lines.append(
            f" {BOLD}Run #{run['id']}{RST} {run['bench']} [{st_col}{run['status'].upper()}{RST}] "
            f"Bench {n_suite_runs}/{cfg.suite_benches} | {fmt_dur(elapsed_s)} {eta_txt}{cloud_txt}"
        )
        lines.append(
            f" {BOLD}Progress:{RST} [{fmt_bar(done_cases, total_cases, 20)}] "
            f"{done_cases}/{total_cases} cases (suite total: {len(suite_cases)} cases)"
        )
    else:
        lines.append(" No bench runs found.")

    if gpu:
        gpu_str = (
            f"{gpu['name']} {gpu['util']:2d}% "
            f"{gpu['vram_used']/1024:.1f}/{gpu['vram_total']/1024:.0f}G "
            f"{gpu['temp']:.0f}C {gpu['power']:.0f}W"
        )
    else:
        gpu_str = "GPU n/a"
    lines.append(
        f" {BOLD}{cfg.remote_label:<6s} :{cfg.remote_port} (test3):{RST} {fmt_slot(s_remote)} | "
        f"RAM {mem_avail:.1f}/{mem_total:.0f}G Ld {load1:.1f}"
    )
    lines.append(f" {BOLD}LOCAL  :{cfg.local_port} (test4):{RST} {fmt_slot(s_local)} | {gpu_str}")
    lines.append(f"{DIM}{'-' * w}{RST}")

    c0, c1, c2 = 22, 25, 25
    lines.append(
        " "
        + col(f"{BOLD}MODEL / METRIC{RST}", c0)
        + col(f"{YELLOW}{BOLD}STOCK{RST}", c1)
        + col(f"{GREEN}{BOLD}OPINIONATED (tdos){RST}", c2)
        + f"{BOLD}DELTA (tdos-stock){RST}"
    )

    for m in models:
        m_name, _ = short_model(m)
        a_st = agg_arm(cases, m, cfg.baseline)
        a_td = agg_arm(cases, m, cfg.variant)

        # Compute deltas only across completed matched (baseline, variant) task sets
        matched_tids = [
            tid
            for tid in (task_ids or sorted({c["task_id"] for c in cases if c["model"] == m}))
            if cfg.baseline in by_mt.get((m, tid), {}) and cfg.variant in by_mt.get((m, tid), {})
        ]
        matched_cases = [
            c
            for tid in matched_tids
            for c in (by_mt[(m, tid)][cfg.baseline], by_mt[(m, tid)][cfg.variant])
        ]
        m_st = agg_arm(matched_cases, m, cfg.baseline)
        m_td = agg_arm(matched_cases, m, cfg.variant)
        n_sets = len(matched_tids)
        tot_sets = len(task_ids) if task_ids else n_sets

        if n_sets > 0:
            diff_pt = m_td["pct"] - m_st["pct"]
            diff_col = GREEN if diff_pt > 0.5 else (RED if diff_pt < -0.5 else CYAN)
            lat_diff = m_td["lat"] - m_st["lat"]
            lat_col = GREEN if lat_diff < -5 else (RED if lat_diff > 5 else CYAN)
            fresh_diff = m_td["fresh"] - m_st["fresh"]
            f_col = GREEN if fresh_diff < 0 else (YELLOW if fresh_diff > 0 else CYAN)
            set_lbl = f" {DIM}({n_sets}/{tot_sets} sets){RST}"
            d_checks = f"{diff_col}{diff_pt:+.1f} pt{RST}{set_lbl}"
            d_time = f"{lat_col}{lat_diff:+.0f}s{RST}  err {m_td['errs']-m_st['errs']:+d}"
            d_fresh = f"{f_col}{fresh_diff:+,} fresh{RST}"
        else:
            d_checks = f"{DIM}pending (0/{tot_sets} sets){RST}"
            d_time = f"{DIM}-{RST}"
            d_fresh = f"{DIM}-{RST}"

        lines.append(
            " "
            + col(f"{BOLD}{CYAN}{m_name}{RST} checks", c0)
            + col(f"{a_st['k']}/{a_st['n']} ({a_st['pct']:.1f}%) {a_st['perfect']}/{a_st['cases']}p", c1)
            + col(f"{a_td['k']}/{a_td['n']} ({a_td['pct']:.1f}%) {a_td['perfect']}/{a_td['cases']}p", c2)
            + d_checks
        )
        lines.append(
            " "
            + col("  time / err", c0)
            + col(f"{a_st['lat']:.0f}s  err={a_st['errs']} tc={a_st['tools']}", c1)
            + col(f"{a_td['lat']:.0f}s  err={a_td['errs']} tc={a_td['tools']}", c2)
            + d_time
        )
        lines.append(
            " "
            + col("  fresh / out", c0)
            + col(f"{fmt_k(a_st['fresh'])} / {fmt_k(a_st['out'])}", c1)
            + col(f"{fmt_k(a_td['fresh'])} / {fmt_k(a_td['out'])}", c2)
            + d_fresh
        )

    if n_suite_done > 0 and models:
        parts = []
        for m in models:
            _, tag = short_model(m)
            s_st = agg_arm(suite_cases, m, cfg.baseline)
            s_td = agg_arm(suite_cases, m, cfg.variant)
            if s_st["n"] and s_td["n"]:
                sd = s_td["pct"] - s_st["pct"]
                sc = GREEN if sd > 0.5 else (RED if sd < -0.5 else CYAN)
                parts.append(f"{tag} {s_st['pct']:.1f}%->{s_td['pct']:.1f}% ({sc}{sd:+.1f}pt{RST})")
        if parts:
            lines.append(
                f" {DIM}Completed ({n_suite_done}/{cfg.suite_benches} benches):{RST} "
                + "  |  ".join(parts)
            )

    lines.append(f"{DIM}{'-' * w}{RST}")

    t0, t1, t2, t3, t4, t5 = 4, 21, 12, 12, 12, 15
    lines.append(
        " "
        + col(f"{BOLD}MDL{RST}", t0)
        + col(f"{BOLD}TASK{RST}", t1)
        + col(f"{YELLOW}{BOLD}STOCK{RST}", t2)
        + col(f"{GREEN}{BOLD}TDOS{RST}", t3)
        + col(f"{BOLD}RESULT{RST}", t4)
        + col(f"{YELLOW}{BOLD}STOCK in/out{RST}", t5)
        + f"{GREEN}{BOLD}TDOS in/out{RST}"
    )

    def fmt_score(c):
        err = "!" if c["status"] != "ok" else ""
        return f"{c['k_post']}/{c['n_post']} {c['latency_s']:3.0f}s{err}"

    def fmt_io(c):
        st = json.loads(c["request"] or "{}").get("stats") or {}
        tok_in = int(st.get("input_fresh") or c["prompt_tokens"] or 0)
        tok_out = int(st.get("output") or c["completion_tokens"] or 0)
        return f"{fmt_k(tok_in)}/{fmt_k(tok_out)}"

    ordered_rows = []
    for tid in task_ids:
        for m in models:
            ordered_rows.append((m, tid))
    if not ordered_rows:
        ordered_rows = list(by_mt.keys())

    max_task_rows = max(4, rows - len(lines))
    active_per_model = set()
    rendered_rows = []
    for m, tid in ordered_rows:
        _, tag = short_model(m)
        pair = by_mt.get((m, tid), {})
        cs = pair.get(cfg.baseline)
        ct = pair.get(cfg.variant)
        if cs and ct:
            state = 2
            s_txt, t_txt = fmt_score(cs), fmt_score(ct)
            s_io, t_io = fmt_io(cs), fmt_io(ct)
            ks, kt = (cs["k_post"] or 0), (ct["k_post"] or 0)
            if kt > ks:
                verdict = f"{GREEN}TDOS +{kt-ks}{RST}"
            elif ks > kt:
                verdict = f"{RED}STOCK +{ks-kt}{RST}"
            else:
                dt = (ct["latency_s"] or 0) - (cs["latency_s"] or 0)
                verdict = f"{CYAN}TIE {dt:+.0f}s{RST}"
        elif cs or ct or (run and run["status"] == "running" and m not in active_per_model):
            active_per_model.add(m)
            state = 1
            s_txt = fmt_score(cs) if cs else f"{YELLOW}run...{RST}"
            t_txt = fmt_score(ct) if ct else f"{YELLOW}run...{RST}"
            s_io = fmt_io(cs) if cs else f"{DIM}-{RST}"
            t_io = fmt_io(ct) if ct else f"{DIM}-{RST}"
            verdict = f"{MAGENTA}ACTIVE{RST}"
        else:
            state = 0
            s_txt = t_txt = f"{DIM}queued{RST}"
            s_io = t_io = f"{DIM}-{RST}"
            verdict = f"{DIM}pending{RST}"
        rendered_rows.append(
            (
                state,
                " "
                + col(f"{CYAN}{tag}{RST}", t0)
                + col(tid[:20], t1)
                + col(s_txt, t2)
                + col(t_txt, t3)
                + col(verdict, t4)
                + col(s_io, t5)
                + t_io,
            )
        )

    if len(rendered_rows) > max_task_rows:
        done_r = [r[1] for r in rendered_rows if r[0] == 2]
        act_r = [r[1] for r in rendered_rows if r[0] == 1]
        que_r = [r[1] for r in rendered_rows if r[0] == 0]
        keep_done = max(0, max_task_rows - len(act_r) - min(2, len(que_r)))
        visible = done_r[-keep_done:] + act_r + que_r[: max(0, max_task_rows - keep_done - len(act_r))]
    else:
        visible = [r[1] for r in rendered_rows]

    lines.extend(visible)
    return lines[:rows]


def render(cfg, once=False):
    cols, rows = shutil.get_terminal_size((124, 34))
    lines = build_lines(cfg, cols=cols, rows=rows)
    if once:
        print("\n".join(lines))
        return
    out = "\033[H" + "\n".join(line + "\033[K" for line in lines) + "\033[J"
    sys.stdout.write(out)
    sys.stdout.flush()


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Live skillbench A/B telemetry dashboard.")
    p.add_argument("--db", default=os.environ.get("SB_DB", str(DEFAULT_DB)), help="Path to skillbench SQLite DB")
    p.add_argument("--benches-dir", default=str(DEFAULT_BENCHES), help="Directory containing bench YAML files")
    p.add_argument("--local-port", type=int, default=8081, help="Local llama.cpp OpenAI port (0 to disable)")
    p.add_argument("--remote-port", type=int, default=8082, help="Remote/tunnel llama.cpp OpenAI port (0 to disable)")
    p.add_argument("--remote-label", default="REMOTE", help="Short label for the remote/cloud slot")
    p.add_argument("--suite-benches", type=int, default=13, help="Total benches in the active suite")
    p.add_argument("--baseline", default="stock", help="Baseline variant name")
    p.add_argument("--variant", default="skill:this-device-and-os", help="Treatment variant name")
    p.add_argument("--cloud-start", default="", help="Optional UTC ISO start timestamp for cloud cost estimate")
    p.add_argument("--cloud-rate", type=float, default=0.0, help="Optional hourly cloud GPU rate in USD")
    p.add_argument("--interval", type=float, default=2.0, help="Refresh interval in seconds")
    p.add_argument("--once", action="store_true", help="Render one snapshot and exit")
    return p.parse_args(argv)


def main(argv=None):
    cfg = parse_args(argv)
    if cfg.once:
        render(cfg, once=True)
        return
    sys.stdout.write("\033[?25l\033[2J")
    sys.stdout.flush()
    try:
        while True:
            try:
                render(cfg)
            except Exception as exc:
                sys.stdout.write(f"\033[H{RED}dashboard error: {exc}{RST}\033[J")
                sys.stdout.flush()
            time.sleep(max(0.2, cfg.interval))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
