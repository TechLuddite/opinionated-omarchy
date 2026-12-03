"""Tests for the parts of tools/bench-preflight.py that decide, with no VM and no network.

    python3 -m unittest discover -s tools/tests
"""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("bench_preflight", os.path.join(HERE, "..", "bench-preflight.py"))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

VM = {"name": "test3", "n": "3", "host": "172.20.20.7", "agent": "pi", "variant": "none",
      "model": "m", "llm_host": "172.20.20.131"}
GOOD = {
    "hostname": "opinionated-omarchy-test3", "compositor": "ok", "mode": "1260x640", "config_errors": "0",
    "windows": "[]", "locked": "no", "idle_enabled": "false", "mirror": "inactive/disabled", "tmux": "yes",
    "theme": "kanagawa", "bar": "on", "missing_tools": "", "sudo": "ok", "skills_mount": "", "skills": "7",
    "altered": "0", "agents": "0", "pacman_lock": "no", "webgl_flags": "3", "kernel_running": "7.3.6-11-omarchy",
    "kernel_installed": "7.3.6-11", "disk_free_gib": "37", "mem_avail_mib": "2500", "now": "1000", "viewer": "1",
    "home": ".config Documents .pi", "models": "m", "notifications_cleared": "0",
}
THEMES = {"3": "Kanagawa"}


def failed(facts, model="m"):
    return {cid: (status, fix) for status, cid, _, fix in bp.judge_vm(VM, facts, THEMES, model, 1000)
            if status in (bp.FAIL, bp.WARN)}


class Config(unittest.TestCase):
    def test_the_repository_files_parse(self):
        env = bp.compose_env(__import__("pathlib").Path(bp.COMPOSE).read_text(encoding="utf-8"))
        vms = bp.parse_vms(env)
        self.assertEqual([v["name"] for v in vms], ["test1", "test2", "test3", "test4"])
        self.assertTrue(all(v["agent"] and v["variant"] and v["model"] for v in vms))
        self.assertTrue(set(v["model"] for v in vms) <= set(bp.parse_openai_models(env)))
        themes = bp.parse_themes(__import__("pathlib").Path(bp.STANDARD).read_text(encoding="utf-8"))
        self.assertEqual(len(set(themes.values())), 4, "every VM needs its own theme")

    def test_a_remote_vm_gets_its_own_model_host(self):
        env = {"SB_VMS": "test1=10.0.0.1:pi:none,test4=10.0.0.4:pi:stock", "SB_VM_OLLAMA_HOSTS": "test4=10.0.0.9"}
        vms = {v["name"]: v for v in bp.parse_vms(env)}
        self.assertEqual(vms["test1"]["llm_host"], "192.168.122.1")
        self.assertEqual(vms["test4"]["llm_host"], "10.0.0.9")


class Judge(unittest.TestCase):
    def test_a_good_vm_has_no_findings(self):
        self.assertEqual(failed(GOOD), {})

    def test_each_fault_is_found_and_names_its_fix(self):
        cases = {
            "hostname": ({"hostname": "opinionated-omarchy-test1"}, None),
            "mirror": ({"mirror": "active/enabled"}, "mirror"),
            "theme": ({"theme": "catppuccin"}, "theme"),
            "windows": ({"windows": '["foot"]'}, "windows"),
            "locked": ({"locked": "yes"}, "locked"),
            "idle": ({"idle_enabled": "true"}, "idle"),
            "skills-hidden": ({"skills_mount": "tmpfs"}, "skills-hidden"),
            "altered": ({"altered": "83"}, None),
            "mode": ({"mode": "1280x800"}, None),
            "compositor": ({"compositor": "dead"}, None),
            "kernel": ({"kernel_running": "7.3.6-10-omarchy"}, None),
            "model-reach": ({"models": ""}, None),
            "agents": ({"agents": "1"}, "agents"),
            "leftovers": ({"home": ".config sb-canary"}, None),
            "viewer": ({"viewer": "0"}, "viewer"),
        }
        for cid, (change, fix) in cases.items():
            with self.subTest(cid):
                found = failed({**GOOD, **change})
                self.assertIn(cid, found)
                self.assertEqual(found[cid][1], fix)

    def test_a_missing_answer_is_never_a_pass(self):
        """A probe line that did not come back must fail its check, not skip it."""
        for key, cid in (("altered", "altered"), ("idle_enabled", "idle"), ("sudo", "sudo"), ("locked", "locked"),
                         ("webgl_flags", "webgl"), ("hostname", "hostname"), ("compositor", "compositor")):
            with self.subTest(key):
                facts = {k: v for k, v in GOOD.items() if k != key}
                self.assertIn(cid, failed(facts))

    def test_the_last_harness_window_is_not_an_orphan(self):
        self.assertNotIn("agents", failed({**GOOD, "agents": "1", "windows": '["sb-harness"]'}))

    def test_model_reach_only_counts_for_the_loaded_model(self):
        self.assertNotIn("model-reach", failed({**GOOD, "models": ""}, model="another"))

    def test_vms_must_match_each_other(self):
        rows = bp.cross_vm({"test1": {"omarchy": "4.6.0rc3-1"}, "test2": {"omarchy": "4.6.0rc2-1"}})
        self.assertIn(bp.FAIL, [r[0] for r in rows])


class Grid(unittest.TestCase):
    def win(self, x, y, w=1261, h=686):
        return {"at": [x, y], "size": [w, h]}

    def test_a_two_by_two_grid_reads_in_order(self):
        wins = {"a": [self.win(12, 42)], "b": [self.win(1287, 42)], "c": [self.win(12, 742)], "d": [self.win(1287, 742)]}
        vms = [{"name": n, "host": h} for n, h in (("test1", "a"), ("test2", "b"), ("test3", "c"), ("test4", "d"))]
        self.assertEqual(bp.grid_order(vms, wins), ["test1", "test2", "test3", "test4"])
        wins["a"], wins["d"] = wins["d"], wins["a"]
        self.assertEqual(bp.grid_order(vms, wins), ["test4", "test2", "test3", "test1"])

    def test_one_tall_window_is_not_a_grid(self):
        wins = [self.win(12, 42), self.win(1287, 42, 1261, 1386), self.win(12, 742, 626), self.win(652, 742, 621)]
        self.assertIsNone(bp.grid_cells(wins))


class Watch(unittest.TestCase):
    def test_errors_are_sorted_into_kinds(self):
        self.assertEqual(bp.classify("the typed prompt did not arrive intact; the harness recorded: x"), "typing")
        self.assertEqual(bp.classify("agent stalled, ended after 61s: the agent made the same tool call"), "timeout")
        self.assertEqual(bp.classify("agent exceeded 900s"), "timeout")
        self.assertEqual(bp.classify("seed failed: exit 32"), "seed")
        self.assertEqual(bp.classify("pi ended the turn with an error: Connection error."), "other")
        self.assertIsNone(bp.classify(None))


if __name__ == "__main__":
    unittest.main()
