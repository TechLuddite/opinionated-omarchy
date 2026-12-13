# Working on opinionated-omarchy

Orientation pointer for `AGENTS.md`-aware harnesses (`agy`, `pi`, `codex`, `opencode`). The full project orientation currently lives in [CLAUDE.md](CLAUDE.md), which is scheduled to move into a standard docs folder later. Do not move it unprompted.

## Start here

1. Read [CLAUDE.md](CLAUDE.md) for environment facts, test VM rules, `skillbench` workflows, and corpus tooling.
2. Read [JOURNAL.md](JOURNAL.md) (top and latest session) for current status and open work.
3. Read [opinionated-omarchy/CLAUDE.md](opinionated-omarchy/CLAUDE.md) before changing the skill, retrieval architecture, or provenance presentation.

## Non-negotiable rules

- Keep `omarchy/SKILL.md` byte-identical. Published baselines were measured against that exact file.
- Never edit `/usr/share/omarchy/` or run `omarchy update` on the workstation. Test system changes on the disposable libvirt VMs instead.
- Never print `~/.config/runpod/api_key`, and never create, start, resize, or delete a RunPod pod without the operator's explicit go-ahead for that action.
- Any commit that changes `research/data/problems.jsonl` must regenerate and stage `research/docs/` in the same commit (`cd research && python3 tools/build_db.py`), and pass `python3 tools/lint_corpus.py --check` and `./tests/run.sh`.
- Check all authored prose against the writing standard in [CLAUDE.md](CLAUDE.md) (no em dashes, en dashes, semicolons, or spaced hyphens in prose, and recompute every count from the repo).
