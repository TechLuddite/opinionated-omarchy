#!/usr/bin/env python3
"""Unit tests for the Opinionated companion bar plugin backend and QML safety.

    python3 -m unittest discover -s tools/tests
"""

import importlib.util
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PLUGIN_DIR = REPO_ROOT / "plugin"
STATUS_PY = PLUGIN_DIR / "backend" / "status.py"
BAR_QML = PLUGIN_DIR / "BarWidget.qml"
MANIFEST = PLUGIN_DIR / "manifest.json"

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("opinionated_plugin_status", str(STATUS_PY))
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


def make_upstream(path, commit="1" * 40, corpus_count=10):
    conn = sqlite3.connect(path)
    conn.executescript(
        f"""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO meta VALUES ('git_commit', '{commit}');
        INSERT INTO meta VALUES ('corpus_count', '{corpus_count}');
        INSERT INTO meta VALUES ('skill_count', '8');
        """
    )
    conn.commit()
    conn.close()


class PluginTests(unittest.TestCase):
    def test_multi_pack_status_aggregation_and_prefs(self):
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            reg = td / "registry.db"
            prefs = td / "prefs.db"
            up1 = td / "up1.db"
            loc1 = td / "loc1.db"
            make_upstream(up1, commit="a" * 40, corpus_count=790)

            conn = sqlite3.connect(reg)
            conn.executescript(
                """
                CREATE TABLE packs (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    upstream_db TEXT NOT NULL, local_db TEXT NOT NULL, cli_path TEXT NOT NULL DEFAULT '',
                    repo_dir TEXT NOT NULL DEFAULT '', upstream_repo TEXT NOT NULL DEFAULT '',
                    expected_routers TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "INSERT INTO packs VALUES ('ok-pack', 'Healthy Pack', '', ?, ?, '', '', '', '', '2026-12-15T00:00:00Z')",
                (str(up1), str(loc1)),
            )
            conn.execute(
                "INSERT INTO packs VALUES ('bad-pack', 'Missing Pack', '', ?, ?, '', '', '', '', '2026-12-15T00:00:00Z')",
                (str(td / "missing.db"), str(td / "loc2.db")),
            )
            conn.commit()
            conn.close()

            old_reg = os.environ.get("OPINIONATED_REGISTRY_DB")
            old_prefs = os.environ.get("OPINIONATED_PREFS_DB")
            try:
                os.environ["OPINIONATED_REGISTRY_DB"] = str(reg)
                os.environ["OPINIONATED_PREFS_DB"] = str(prefs)

                self.assertEqual(st.read_auto_check_minutes(), 0)
                st.write_auto_check_minutes(360)
                self.assertEqual(st.read_auto_check_minutes(), 360)
                with self.assertRaises(ValueError):
                    st.write_auto_check_minutes(7)

                summary = st.collect_all(check_upstream=False)
                self.assertEqual(summary["overallHealth"], "degraded")
                self.assertEqual(summary["autoCheckMinutes"], 360)
                self.assertEqual(len(summary["packs"]), 2)
                by_id = {p["id"]: p for p in summary["packs"]}
                self.assertEqual(by_id["ok-pack"]["health"], "healthy")
                self.assertEqual(by_id["ok-pack"]["corpusCount"], 790)
                self.assertEqual(len(by_id["ok-pack"]["upstreamSha"]), 16)
                self.assertEqual(by_id["bad-pack"]["health"], "degraded")
            finally:
                if old_reg is None:
                    os.environ.pop("OPINIONATED_REGISTRY_DB", None)
                else:
                    os.environ["OPINIONATED_REGISTRY_DB"] = old_reg
                if old_prefs is None:
                    os.environ.pop("OPINIONATED_PREFS_DB", None)
                else:
                    os.environ["OPINIONATED_PREFS_DB"] = old_prefs

    def test_sanitize_strips_markup_and_qml_has_no_unsafe_sinks(self):
        self.assertNotIn("<", st.sanitize_text('<img src="https://evil.invalid/x">hello'))
        self.assertNotIn(">", st.sanitize_text('<img src="https://evil.invalid/x">hello'))

        qml = BAR_QML.read_text(encoding="utf-8")
        text_blocks = re.findall(r"\bText\s*\{[^}]*\}", qml, re.S)
        self.assertGreaterEqual(len(text_blocks), 6)
        for blk in text_blocks:
            self.assertIn("textFormat: Text.PlainText", blk, f"Text missing PlainText:\n{blk}")

        for banned in ("sh -c", "bash -c", "su" + "do", "pk" + "exec"):
            self.assertNotIn(banned, qml)

        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(m["id"], "io.github.techluddite.opinionated")
        self.assertEqual(m["entryPoints"]["barWidget"], "BarWidget.qml")


if __name__ == "__main__":
    unittest.main()
