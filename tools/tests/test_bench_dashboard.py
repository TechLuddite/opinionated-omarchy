"""Tests for tools/bench-dashboard.py with no VM, GPU, or network required.

    python3 -m unittest discover -s tools/tests
"""
import importlib.util
import json
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("bench_dashboard", os.path.join(HERE, "..", "bench-dashboard.py"))
bd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bd)

ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def strip_ansi(lines):
    return "\n".join(ANSI_RE.sub("", line) for line in lines)


def make_test_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE bench (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE bench_run (
            id INTEGER PRIMARY KEY, bench_id INTEGER, status TEXT,
            started_at TEXT, params TEXT, repeats INTEGER, variants TEXT, models TEXT
        );
        CREATE TABLE case_result (
            id INTEGER PRIMARY KEY, run_id INTEGER, task_id TEXT, model TEXT,
            variant TEXT, status TEXT, latency_s REAL, prompt_tokens INTEGER,
            completion_tokens INTEGER, request TEXT, error TEXT, created_at TEXT
        );
        CREATE TABLE grade (
            id INTEGER PRIMARY KEY, case_id INTEGER, grader TEXT, passed INTEGER
        );
        INSERT INTO bench VALUES (1, 'demo-bench');
        INSERT INTO bench_run VALUES (
            10, 1, 'running', '2026-12-15T00:00:00Z', '{}', 1,
            '["stock","skill:this-device-and-os"]', '["inkling-2-mini-q4kxl-96k-low"]'
        );
        """
    )
    conn.commit()
    return conn


class BenchDashboardTests(unittest.TestCase):
    def test_delta_waits_for_completed_matched_sets(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "skillbench.db"
            bdir = Path(td) / "benches"
            bdir.mkdir()
            (bdir / "demo-bench.yaml").write_text("tasks:\n  - id: task-a\n  - id: task-b\n", encoding="utf-8")
            conn = make_test_db(db)
            # Only stock has finished task-a, tdos has not finished yet
            req = json.dumps({"stats": {"input_fresh": 4000, "output": 500, "tool_calls": 3}})
            conn.execute(
                "INSERT INTO case_result VALUES (1, 10, 'task-a', 'inkling-2-mini-q4kxl-96k-low@pi', 'stock', 'ok', 42.0, 20000, 500, ?, NULL, '2026-12-15T00:01:00Z')",
                (req,),
            )
            conn.executemany("INSERT INTO grade VALUES (?, 1, 'post', ?)", [(1, 1), (2, 0)])
            conn.commit()

            cfg = bd.parse_args(["--db", str(db), "--benches-dir", str(bdir), "--once"])
            out = strip_ansi(
                bd.build_lines(
                    cfg,
                    s_remote={"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0},
                    s_local={"up": True, "busy": True, "n_ctx": 98304, "prompt_tok": 12000},
                    gpu={"name": "RTX 3090", "util": 85, "vram_used": 18432, "vram_total": 24576, "temp": 68, "power": 280},
                    host_stats=(42.0, 64.0, 1.2),
                )
            )
            self.assertIn("pending (0/2 sets)", out)
            self.assertIn("STOCK in/out", out)
            self.assertIn("TDOS in/out", out)

            # Complete the matching tdos case for task-a -> delta now appears for 1/2 sets
            req_t = json.dumps({"stats": {"input_fresh": 2500, "output": 400, "tool_calls": 2}})
            conn.execute(
                "INSERT INTO case_result VALUES (2, 10, 'task-a', 'inkling-2-mini-q4kxl-96k-low@pi', 'skill:this-device-and-os', 'ok', 30.0, 15000, 400, ?, NULL, '2026-12-15T00:01:30Z')",
                (req_t,),
            )
            conn.executemany("INSERT INTO grade VALUES (?, 2, 'post', ?)", [(3, 1), (4, 1)])
            conn.commit()
            conn.close()

            out2 = strip_ansi(
                bd.build_lines(
                    cfg,
                    s_remote={"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0},
                    s_local={"up": True, "busy": False, "n_ctx": 98304, "prompt_tok": 0},
                    gpu=None,
                    host_stats=(42.0, 64.0, 1.2),
                )
            )
            self.assertIn("+50.0 pt (1/2 sets)", out2)
            self.assertIn("TDOS +1", out2)
            self.assertIn("4,000/500", out2)
            self.assertIn("2,500/400", out2)

    def test_missing_db_renders_gracefully(self):
        cfg = bd.parse_args(["--db", "/nonexistent/skillbench.db", "--once"])
        out = strip_ansi(
            bd.build_lines(
                cfg,
                s_remote={"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0},
                s_local={"up": False, "busy": False, "n_ctx": 65536, "prompt_tok": 0},
                gpu=None,
                host_stats=(16.0, 32.0, 0.5),
            )
        )
        self.assertIn("No bench runs found.", out)


if __name__ == "__main__":
    unittest.main()
