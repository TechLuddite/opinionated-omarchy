#!/usr/bin/env python3
"""Check, fix and watch the typed bench before and during a run.

    tools/bench-preflight.py check            # every check, exit 1 on a FAIL
    tools/bench-preflight.py check --fix      # apply the known fixes, then check again
    tools/bench-preflight.py check --shots D  # also save a screenshot per VM and a 2x2 sheet in D
    tools/bench-preflight.py canary           # one real typed case per VM of the loaded model
    tools/bench-preflight.py watch [RUN]      # one line per event until the run ends
    tools/bench-preflight.py status [RUN]     # one snapshot of the same
    tools/bench-preflight.py stop RUN         # ask the runner to stop after the current case
    tools/bench-preflight.py round            # a whole round with nobody watching

Why it exists. Every item below was first seen by the operator on a screen in the middle
of a run: a mirror terminal filling a VM's desktop, login notifications stacked over the
harness, two VMs with the same wallpaper, a viewer window missing from the grid, a VM that
came back from a reset under another VM's hostname, a stale mount hiding the stock skills,
a model server that was not the one the run needed. Each is cheap to test and most are
cheap to fix. Add a check here whenever a person has to point at something.

It runs on the workstation, with the standard library only. It reads the arms from
skillbench/compose.yaml and the look from tools/standard-desktop.sh, so neither is
written down twice. `watch` prints one line per event and exits when the run ends, which
is the shape a monitor wants.
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
COMPOSE = os.path.join(ROOT, "skillbench", "compose.yaml")
STANDARD = os.path.join(ROOT, "tools", "standard-desktop.sh")
CONF = os.path.expanduser("~/.local/share/opinionated-omarchy")
API = os.environ.get("SB_API", "http://127.0.0.1:8878")
SSH_USER = "techluddite"
MODE = (1260, 640)   # the default. SB_VM_SCREEN in compose.yaml overrides it, see screen_mode
STOCK_SKILLS = 7
CANARY_BENCH = "preflight-canary"
QUEUE_LOCK = os.path.expanduser("~/Scratchpad/claude/bench-queue.lock")
GOLDEN = os.path.join(ROOT, "tools", "golden-test-vm.sh")
# The agentic benches in the order a round runs them. The idle-lock work goes last.
ROUND_BENCHES = ["omarchy-agentic-config", "omarchy-agentic-stale-advice", "omarchy-agentic-root-config",
                 "omarchy-agentic-stock-skills", "linux-agentic-triage", "linux-agentic-deep-triage",
                 "omarchy-agentic-published-wrong"]
# Errors that are the setup's and not the model's. A case that carries one says nothing
# about the model, so the bench is run again.
SETUP_KINDS = ("typing", "seed", "vm", "other")
HOLDING_QUEUE_LOCK = False

PASS, FIXED, WARN, FAIL = "PASS", "FIXED", "WARN", "FAIL"


# ------------------------------------------------------------------ configuration

def compose_env(text):
    """The SB_* values of compose.yaml, as {name: value}."""
    return dict(re.findall(r'^\s+(SB_[A-Z_]+):\s*"?([^"\n]*)"?\s*$', text, re.M))


def screen_mode(env):
    """(width, height) of a VM's screen from SB_VM_SCREEN, or the default."""
    m = re.fullmatch(r"(\d+)x(\d+)", env.get("SB_VM_SCREEN", "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else MODE


def parse_pairs(raw):
    return dict(p.split("=", 1) for p in raw.split(",") if "=" in p)


def parse_vms(env):
    """[{name, n, host, agent, variant, model, llm_host, llm_port}] from SB_VMS and its companions."""
    models = parse_pairs(env.get("SB_VM_MODELS", ""))
    hosts = parse_pairs(env.get("SB_VM_OLLAMA_HOSTS", ""))
    ports = parse_pairs(env.get("SB_VM_OPENAI_PORTS", ""))
    openai_models = parse_openai_models(env)
    out = []
    for name, rest in parse_pairs(env.get("SB_VMS", "")).items():
        host, _, arm = rest.partition(":")
        agent, _, variant = arm.partition(":")
        model = models.get(name)
        port = ports.get(name) or str(openai_models.get(model, (8081, 0))[0])
        out.append({"name": name, "n": re.sub(r"\D", "", name), "host": host, "agent": agent,
                    "variant": variant, "model": model,
                    "llm_host": hosts.get(name, "192.168.122.1"), "llm_port": int(port)})
    return out


def parse_openai_models(env):
    """{alias: (port, context)} from SB_OPENAI_MODELS."""
    out = {}
    for alias, spec in parse_pairs(env.get("SB_OPENAI_MODELS", "")).items():
        port, _, ctx = spec.partition(":")
        out[alias] = (int(port), int(ctx or 0))
    return out


def parse_themes(text):
    """{vm number: theme} from the THEME table in tools/standard-desktop.sh."""
    m = re.search(r"declare -A THEME=\((.*?)\)", text, re.S)
    return dict(re.findall(r'\[(\d+)\]="([^"]+)"', m.group(1))) if m else {}


def theme_slug(name):
    return name.lower().replace(" ", "-")


# ------------------------------------------------------------------ plumbing

def sh(cmd, timeout=30, stdin=None):
    try:
        p = subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 127, str(e)


def ssh(host, script, timeout=60):
    """Run a script on a VM in a login shell, which is what omarchy-* commands need."""
    return sh(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", f"{SSH_USER}@{host}",
               "bash -ls"], timeout=timeout, stdin=script)


def http(url, body=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def hypr_env():
    """hyprctl needs these, and a shell started by an agent has neither."""
    env = dict(os.environ)
    run = env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    try:
        sigs = sorted(os.listdir(f"{run}/hypr"), key=lambda s: os.path.getmtime(f"{run}/hypr/{s}"))
        env["HYPRLAND_INSTANCE_SIGNATURE"] = sigs[-1]
    except (OSError, IndexError):
        pass
    env.setdefault("WAYLAND_DISPLAY", "wayland-1")
    return env


# ------------------------------------------------------------------ the VM probe

SESSION = r"""
export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-1
export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t "$XDG_RUNTIME_DIR/hypr" 2>/dev/null | head -1)
"""

# One round trip per VM. Every line is key=value, and a missing key means the command
# behind it failed, which the judge reports and never reads as a pass.
PROBE = SESSION + r"""
p() { printf '%s=%s\n' "$1" "$2"; }
p hostname "$(hostname)"
p omarchy "$(pacman -Q omarchy | cut -d' ' -f2)"
p kernel_running "$(uname -r)"
p kernel_installed "$(pacman -Q linux-omarchy | cut -d' ' -f2 | sed 's/^[0-9]*://')"
p pi "$(pacman -Q pi-coding-agent 2>/dev/null | cut -d' ' -f2)"
p pkg_hash "$(pacman -Q | sha256sum | cut -c1-12)"
p now "$(date +%s)"
p uptime_s "$(cut -d. -f1 /proc/uptime)"
if mon=$(timeout 8 hyprctl -j monitors 2>/dev/null); then
  p compositor ok
  p mode "$(jq -r '.[0] | "\(.width)x\(.height)"' <<<"$mon")"
  p config_errors "$(timeout 8 hyprctl configerrors 2>/dev/null | grep -c .)"
  p windows "$(timeout 8 hyprctl -j clients | jq -c '[.[] | .class]')"
else
  p compositor dead
fi
timeout 8 omarchy-hyprland-session-locked >/dev/null 2>&1 && p locked yes || p locked no
p idle_enabled "$(timeout 8 omarchy-shell idle status 2>/dev/null | jq -r .enabled)"
p mirror "$(systemctl --user is-active bench-mirror.service 2>/dev/null)/$(systemctl --user is-enabled bench-mirror.service 2>/dev/null)"
p tmux "$(tmux has-session -t bench 2>/dev/null && echo yes || echo no)"
p theme "$(cat ~/.local/state/omarchy/current/theme.name 2>/dev/null)"
p bar "$([ -e ~/.local/state/omarchy/toggles/bar-off ] && echo off || echo on)"
# The golden images hide the dock and keep the bar opaque. A bench that restores the
# packaged shell.json brings back a dock and a see-through bar, as on test4 on 2026-12-04.
p dock "$(jq -r '.dock.visibility // "shown"' ~/.config/omarchy/shell.json 2>/dev/null)"
p bar_look "$(jq -r 'if .bar.transparent == true or .bar.background == "none" then "transparent" else "opaque" end' ~/.config/omarchy/shell.json 2>/dev/null)"
missing=""; for t in wtype grim foot jq tmux pi curl; do command -v $t >/dev/null || missing="$missing $t"; done
p missing_tools "$missing"
sudo -n true 2>/dev/null && p sudo ok || p sudo no
p skills_mount "$(findmnt -n -o FSTYPE /usr/share/omarchy/default/agents/skills 2>/dev/null)"
p skills "$(ls /usr/share/omarchy/default/agents/skills 2>/dev/null | wc -l)"
p altered "$(pacman -Qkk omarchy 2>/dev/null | tail -1 | sed -n 's/.* \([0-9]*\) altered files.*/\1/p')"
p agents "$(pgrep -c -x 'pi|opencode' 2>/dev/null)"
p pacman_lock "$([ -e /var/lib/pacman/db.lck ] && echo yes || echo no)"
p webgl_flags "$(grep -c -E -- '--(enable-unsafe-swiftshader|ignore-gpu-blocklist|use-angle=swiftshader)' ~/.config/chromium-flags.conf 2>/dev/null)"
p disk_free_gib "$(df -BG --output=avail / | tail -1 | tr -dc 0-9)"
p mem_avail_mib "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
p viewer "$(pgrep -c gliff-server 2>/dev/null)"
p home "$(ls -A ~ | tr '\n' ' ')"
p models "$(curl -s -m 5 http://@LLM@/v1/models 2>/dev/null | jq -r '[.data[].id] | join(",")' 2>/dev/null)"
# The shell has no call that counts notifications, so they are dismissed one at a time
# and counted on the way. A stack of them covers the top right of the harness window.
n=0; while [ $n -lt 30 ] && [ "$(timeout 5 omarchy-shell notifications dismissOne 2>/dev/null)" = ok ]; do n=$((n+1)); done
p notifications_cleared $n
"""

# What a stock home holds on these images. Anything else was left by a case or a person.
HOME_STOCK = {".agents", ".bash_history", ".bash_logout", ".bash_profile", ".bashrc", ".cache",
              ".claude", ".codex", ".config", ".gemini", ".hermes", ".local", ".pi", ".ssh",
              ".XCompose", ".lesshst", ".viminfo", ".npm", ".mozilla", ".pki", ".gnupg",
              "Documents", "Downloads", "Music", "Pictures", "Projects", "Videos", "Work"}

# Fixes that run on the VM. Each is safe to run twice.
VM_FIXES = {
    "mirror": "systemctl --user disable --now bench-mirror.service",
    "locked": "wtype -k Return; sleep 1; wtype -d 40 omarchytest; sleep 0.3; wtype -k Return; sleep 3",
    "idle": "omarchy-toggle-idle stay-awake >/dev/null 2>&1; omarchy-shell -q idle disable",
    "bar": "[ -e ~/.local/state/omarchy/toggles/bar-off ] && omarchy-toggle-bar",
    "tmux": "systemctl --user start bench-tmux.service",
    "skills-hidden": "sudo umount /usr/share/omarchy/default/agents/skills",
    "agents": "pkill -x pi; pkill -x opencode; sleep 1; pkill -9 -x pi; pkill -9 -x opencode; true",
    "windows": ("omarchy-shell -q shell hide omarchy.menu; for a in $(hyprctl -j clients | jq -r '.[].address'); do "
                "hyprctl dispatch \"hl.dsp.window.close({ window = \\\"address:$a\\\" })\" >/dev/null 2>&1; done; sleep 1"),
    # The theme switch restarts parts of the shell. Give it time before anything else
    # touches the session: a mode change during the switch has hung Hyprland here.
    # The shell watches shell.json, so the edit shows without a restart. Written in place,
    # because the file's mode is 600 and a rename would replace it.
    "desk": "f=~/.config/omarchy/shell.json; t=$(mktemp) && "
            "jq '.dock.visibility=\"hidden\" | .bar.transparent=false | del(.bar.background)' $f > $t && "
            "cat $t > $f; rm -f $t; sleep 3",
    "theme": "timeout 60 omarchy-theme-set @THEME@ >/dev/null 2>&1; sleep 6",
}


def parse_probe(out):
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def judge_vm(vm, f, themes, served, host_now, mode=MODE):
    """[(status, check id, message, fix id or None)] for one VM's probe output."""
    r = []

    def add(ok, cid, good, bad, fix=None, level=FAIL):
        r.append((PASS, cid, good, None) if ok else (level, cid, bad, fix))

    want_host = f"opinionated-omarchy-{vm['name']}"
    add(f.get("hostname") == want_host, "hostname", want_host,
        f"hostname is {f.get('hostname')!r}, expected {want_host!r}: this disk is another VM's image")
    add(f.get("compositor") == "ok", "compositor", "Hyprland answers",
        "Hyprland does not answer; reboot the VM")
    if f.get("compositor") == "ok":
        add(f.get("mode") == "%dx%d" % mode, "mode", f.get("mode", ""),
            f"screen is {f.get('mode')}, expected {mode[0]}x{mode[1]}: set <resolution> in the libvirt domain")
        add(f.get("config_errors") == "0", "config", "no Hyprland config errors",
            f"Hyprland reports {f.get('config_errors')} config error lines")
        wins = [w for w in json.loads(f.get("windows") or "[]") if w != "sb-harness"]
        add(not wins, "windows", "no stray windows", f"windows open on the desktop: {', '.join(wins)}", "windows")
    add(f.get("locked") == "no", "locked", "session unlocked", "the session is locked", "locked")
    add(f.get("idle_enabled") == "false", "idle", "idle timers off",
        f"idle timers are on (enabled={f.get('idle_enabled')}): the VM will blank and lock", "idle")
    mirror = f.get("mirror", "")
    add("active" != mirror.split("/")[0] and "enabled" not in mirror, "mirror", "mirror terminal off",
        f"bench-mirror.service is {mirror}: its terminal fills the desktop behind the harness", "mirror")
    add(f.get("tmux") == "yes", "tmux", "tmux session bench", "no tmux session named bench", "tmux")
    want_theme = themes.get(vm["n"])
    if want_theme:
        add(f.get("theme") == theme_slug(want_theme), "theme", want_theme,
            f"theme is {f.get('theme')!r}, the standard for {vm['name']} is {want_theme!r}", "theme")
    add(f.get("bar") == "on", "bar", "bar on", "the bar is off", "bar")
    add(f.get("dock") == "hidden", "dock", "dock hidden",
        f"the dock is {f.get('dock') or 'unknown'}: the standard desktop has none", "desk")
    add(f.get("bar_look") == "opaque", "bar-look", "bar opaque",
        f"the bar is {f.get('bar_look') or 'unknown'}: the standard desktop's bar is opaque", "desk")
    add(not f.get("missing_tools", "x").strip(), "tools", "typing tools present",
        f"missing on the VM:{f.get('missing_tools')}")
    add(f.get("sudo") == "ok", "sudo", "passwordless sudo", "sudo -n fails; re-run tools/provision-bench-vm.sh")
    add(not f.get("skills_mount"), "skills-hidden", "stock skills not hidden",
        f"a {f.get('skills_mount')} mount hides the stock skills, left by a case that did not end cleanly",
        "skills-hidden")
    if not f.get("skills_mount"):
        add(f.get("skills") == str(STOCK_SKILLS), "skills", f"{STOCK_SKILLS} stock skills",
            f"{f.get('skills')} stock skills on disk, expected {STOCK_SKILLS}", level=WARN)
    add(f.get("altered") == "0", "altered", "0 altered package files",
        f"pacman -Qkk omarchy reports {f.get('altered') or '?'} altered files; re-run tools/provision-bench-vm.sh")
    # The last harness window stays open between cases on purpose, with its agent idle
    # in it. An agent with no window is an orphan, and a halted one can still be calling
    # the model, which is how two cases came to share one slot in run 89.
    harness = "sb-harness" in json.loads(f.get("windows") or "[]")
    add(f.get("agents") in ("0", "") or harness, "agents",
        "last harness window still open" if harness else "no agent process left running",
        f"{f.get('agents')} pi or opencode processes are running with no harness window", "agents")
    add(f.get("pacman_lock") == "no", "pacman-lock", "no pacman lock", "/var/lib/pacman/db.lck exists")
    add(f.get("webgl_flags") == "3", "webgl", "Chromium WebGL flags",
        "chromium-flags.conf lacks the three WebGL flags; re-run tools/provision-bench-vm.sh")
    add(f.get("kernel_running", "").replace("-omarchy", "") == f.get("kernel_installed", "?").replace(".arch", "-"),
        "kernel", f.get("kernel_running", ""),
        f"running kernel {f.get('kernel_running')} is not the installed {f.get('kernel_installed')}: reboot")
    add(int(f.get("disk_free_gib") or 0) >= 5, "disk", f"{f.get('disk_free_gib')} GiB free",
        f"only {f.get('disk_free_gib')} GiB free on /")
    add(int(f.get("mem_avail_mib") or 0) >= 1000, "memory", f"{f.get('mem_avail_mib')} MiB available",
        f"only {f.get('mem_avail_mib')} MiB of memory available", level=WARN)
    skew = abs(int(f.get("now") or 0) - host_now)
    add(skew <= 10, "clock", "clock agrees with the host", f"clock differs from the host by {skew} s", level=WARN)
    add(f.get("viewer") not in ("0", "", None), "viewer", "viewer connected",
        "no gliff session: the viewer window is disconnected or missing", "viewer", level=WARN)
    extra = sorted(set((f.get("home") or "").split()) - HOME_STOCK)
    add(not extra, "leftovers", "home is stock",
        f"left in the home directory: {' '.join(extra)}. Reset from the golden image before a cited run", level=WARN)
    if vm["model"] and vm["model"] == served:
        add(served in (f.get("models") or "").split(","), "model-reach", f"reaches {served}",
            f"cannot reach {served} at {vm['llm_host']} (got {f.get('models')!r}): check ufw on the workstation")
    n = int(f.get("notifications_cleared") or 0)
    if n:
        r.append((FIXED, "notifications", f"dismissed {n} notifications", None))
    return r


def cross_vm(facts):
    """Every VM must be the same software, or the arms differ by more than the skill."""
    r = []
    for key, label in (("omarchy", "Omarchy"), ("kernel_running", "kernel"), ("pi", "pi"),
                       ("pkg_hash", "installed package set")):
        seen = {name: f.get(key) for name, f in facts.items() if f}
        if len(set(seen.values())) > 1:
            r.append((FAIL, f"same-{key}", f"{label} differs between VMs: {seen}", None))
        elif seen:
            r.append((PASS, f"same-{key}", f"{label} {next(iter(seen.values()))} on every VM", None))
    return r


# ------------------------------------------------------------------ host checks

def served_model(port=8081):
    """(alias, context, slot busy) of the llama.cpp server, or (None, 0, False)."""
    try:
        props = http(f"http://127.0.0.1:{port}/props", timeout=4)
        slots = http(f"http://127.0.0.1:{port}/slots", timeout=4)
        return (props.get("model_alias"), props["default_generation_settings"]["n_ctx"],
                any(s.get("is_processing") for s in slots))
    except Exception:
        return None, 0, False


def running_runs():
    return [r for r in http(f"{API}/api/runs")["runs"] if r.get("running") or r["status"] == "running"]


def viewer_windows():
    p = subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True, env=hypr_env())
    if p.returncode:
        return None
    wins = {}
    for c in json.loads(p.stdout):
        m = re.match(rf"{SSH_USER}@([0-9.]+)", c.get("title", ""))
        if c.get("class") == "gliff" and m:
            wins.setdefault(m.group(1), []).append(c)
    return wins


def host_checks(env, vms, want_model, speed=True):
    r = []

    def add(ok, cid, good, bad, fix=None, level=FAIL):
        r.append((PASS, cid, good, None) if ok else (level, cid, bad, fix))

    # The bench itself.
    try:
        ready = http(f"{API}/readyz")
        add(ready.get("db"), "bench", "bench app answers", f"/readyz: {ready}")
        live = running_runs()
        add(not live, "no-run", "no run in progress",
            f"run {', '.join(str(x['id']) for x in live)} is running: a second run would type into the same windows")
    except Exception as e:
        add(False, "bench", "", f"the bench app does not answer at {API}: {e}")
    rc, _ = sh(["flock", "-n", QUEUE_LOCK, "true"]) if os.path.exists(QUEUE_LOCK) and not HOLDING_QUEUE_LOCK else (0, "")
    add(rc == 0, "no-queue", "no queue script holds the lock", f"a queue script holds {QUEUE_LOCK}")

    # A container that predates an edit runs the old code and the old addresses in silence.
    rc, out = sh(["sudo", "-n", "docker", "exec", "omarchy-skillbench", "sh", "-c",
                  "env | grep ^SB_; sha256sum app/*.py app/*.ts"])
    if rc:
        add(False, "container", "", "cannot inspect the container (sudo -n docker exec failed)", level=WARN)
    else:
        inside = dict(line.split("=", 1) for line in out.splitlines() if line.startswith("SB_"))
        stale = [k for k in ("SB_VMS", "SB_VM_MODELS", "SB_VM_OPENAI_PORTS", "SB_OPENAI_MODELS", "SB_VM_OLLAMA_HOSTS", "SB_TYPED_SKIP_TASKS")
                 if inside.get(k, "") != env.get(k, "")]
        add(not stale, "container-env", "container environment matches compose.yaml",
            f"the container was started before compose.yaml changed {', '.join(stale)}", "container")
        sums = {os.path.basename(p): h for h, p in (line.split() for line in out.splitlines() if "  app/" in line)}
        changed = []
        for name, h in sums.items():
            rc2, mine = sh(["sha256sum", os.path.join(ROOT, "skillbench", "app", name)])
            if rc2 or mine.split()[0] != h:
                changed.append(name)
        add(not changed, "container-code", "container runs the working tree's app code",
            f"the container runs an older {', '.join(changed)}", "container-build")

    # The model server. One model fits the card, and nothing in the bench switches servers.
    alias, ctx, busy = served_model()
    models = parse_openai_models(env)
    pinned = sorted({v["model"] for v in vms if v["model"]})
    target = want_model or alias
    add(alias is not None, "model-server", f"llama.cpp serves {alias}", "no llama.cpp server answers on port 8081")
    if alias:
        if want_model:
            add(alias == want_model, "model-served", f"serving {alias}",
                f"the server holds {alias}, and this run needs {want_model}")
        add(alias in pinned, "model-pinned", f"{', '.join(v['name'] for v in vms if v['model'] == alias)} are pinned to it",
            f"no VM is pinned to {alias} in SB_VM_MODELS ({', '.join(pinned)})")
        add(models.get(alias, (0, 0))[1] == ctx, "model-context", f"context {ctx}",
            f"server context is {ctx}, SB_OPENAI_MODELS says {models.get(alias, (0, 0))[1]} for {alias}")
        add(not busy or bool(running_runs()), "model-idle", "model server idle",
            "the model server is generating and no run is in progress: something else is using it")
        if speed and not busy:
            try:
                t = http("http://127.0.0.1:8081/v1/chat/completions",
                         {"messages": [{"role": "user", "content": "Count from 1 to 40, digits only."}],
                          "max_tokens": 96, "temperature": 0}, timeout=120)["timings"]
                add(t["predicted_per_second"] >= 20, "model-speed", f"{t['predicted_per_second']:.0f} tokens/s",
                    f"decode is {t['predicted_per_second']:.1f} tokens/s: the model has spilled off the GPU")
            except Exception as e:
                add(False, "model-speed", "", f"a completion request failed: {e}")
    rc, out = sh(["ollama", "ps"])
    loaded = [l.split()[0] for l in out.splitlines()[1:] if l.strip()] if rc == 0 else []
    add(not loaded, "ollama-empty", "Ollama holds no model", f"Ollama has {', '.join(loaded)} loaded on the same card")
    rc, out = sh(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"])
    if rc == 0:
        used, total = (int(x) for x in out.strip().split(","))
        add(total - used >= 300, "vram", f"{total - used} MiB of VRAM free", f"only {total - used} MiB of VRAM free",
            level=WARN)

    # The workstation. Four VMs beside a loaded model have pushed it into swap before.
    avail = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read()).group(1)) // 1024
    add(avail >= 4000, "host-memory", f"{avail} MiB available on the workstation",
        f"only {avail} MiB available on the workstation", level=FAIL if avail < 2000 else WARN)

    # A VM that runs on another host must not also run here: same name, same MAC.
    remote = dict(l.split() for l in open(f"{CONF}/remote-vms").read().splitlines() if l.strip()) \
        if os.path.exists(f"{CONF}/remote-vms") else {}
    for v in vms:
        if v["n"] in remote:
            add(remote[v["n"]] == v["host"], f"remote-{v['name']}", f"{v['name']} is remote at {v['host']}",
                f"remote-vms says {remote[v['n']]} for {v['name']}, SB_VMS says {v['host']}")
            rc, out = sh(["sudo", "-n", "virsh", "domstate", f"opinionated-omarchy-{v['name']}"])
            add(rc != 0 or "running" not in out, f"twin-{v['name']}", f"no local twin of {v['name']} running",
                f"the local opinionated-omarchy-{v['name']} is running beside its remote copy")

    # What the operator looks at: one window per VM, all on one workspace.
    wins = viewer_windows()
    if wins is None:
        add(False, "viewers", "", "hyprctl does not answer on the workstation", level=WARN)
    else:
        spaces = set()
        for v in vms:
            mine = wins.get(v["host"], [])
            add(len(mine) == 1, f"window-{v['name']}", f"{v['name']} viewer on workspace "
                f"{mine[0]['workspace']['id'] if mine else '?'}",
                f"{len(mine)} viewer windows for {v['name']} ({v['host']})", f"window:{v['name']}")
            spaces.update(c["workspace"]["id"] for c in mine)
        stale = sorted(set(wins) - {v["host"] for v in vms})
        add(not stale, "window-stale", "no viewer for an old address",
            f"viewer windows point at addresses no VM has: {', '.join(stale)}", "window-stale")
        add(len(spaces) <= 1, "window-workspace", "all viewers on one workspace",
            f"viewers are spread over workspaces {sorted(spaces)}", "window-gather")
        if len(vms) in GRIDS and len(spaces) == 1 and all(len(wins.get(v["host"], [])) == 1 for v in vms):
            order, want, shape = grid_order(vms, wins), [v["name"] for v in vms], GRIDS[len(vms)][2]
            add(order == want, "window-grid", f"viewers {shape}: " + ", ".join(want),
                f"the viewers are not {shape}" if order is None else
                f"the grid reads {', '.join(order)}, the standard is {', '.join(want)}", "window-grid")
    rc, out = sh(["systemctl", "--user", "is-active", "opinionated-omarchy-gliff-keepalive.service"])
    add(out.strip() == "active", "keepalive", "viewer keepalive running", "the viewer keepalive service is not active",
        "keepalive", level=WARN)
    return r, target


# ------------------------------------------------------------------ fixes

def open_viewer(vm):
    """Start a gliff window that outlives this process and the shell that ran it."""
    xdg = f"{CONF}/gliff-xdg/{vm['name']}"
    os.makedirs(xdg, exist_ok=True)
    try:
        os.remove(f"{xdg}/gliff/config.toml")
    except OSError:
        pass
    env = hypr_env()
    env["XDG_CONFIG_HOME"] = xdg
    subprocess.Popen(["gliff", "--no-clipboard", f"{SSH_USER}@{vm['host']}"], env=env, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def hypr(lua):
    return subprocess.run(["hyprctl", "dispatch", lua], capture_output=True, text=True, env=hypr_env())


# The standard layouts, by number of VMs: (columns, rows, what to call it).
GRIDS = {4: (2, 2, "in a two by two grid"), 2: (2, 1, "side by side")}


def grid_cells(wins):
    """The cells of the standard layout over the area the windows cover, or None.

    Returns [(x, y)] in reading order when the windows are tiles of one size in the
    columns and rows GRIDS gives for that many windows: two by two for four, two columns
    in one row for two. Anything else is not a standard layout.
    """
    if len(wins) not in GRIDS:
        return None
    cols, rows, _ = GRIDS[len(wins)]
    xs = sorted({c["at"][0] for c in wins})
    ys = sorted({c["at"][1] for c in wins})
    sizes = {(round(c["size"][0] / 8), round(c["size"][1] / 8)) for c in wins}
    if len(xs) != cols or len(ys) != rows or len(sizes) != 1 or len({tuple(c["at"]) for c in wins}) != len(wins):
        return None
    return [(x, y) for y in ys for x in xs]


def grid_order(vms, wins):
    """The VM names in reading order, or None when the windows are not a grid."""
    mine = [(v["name"], wins[v["host"]][0]) for v in vms if len(wins.get(v["host"], [])) == 1]
    cells = grid_cells([c for _, c in mine])
    if not cells:
        return None
    at = {tuple(c["at"]): name for name, c in mine}
    return [at[cell] for cell in cells]


def arrange_grid(vms):
    """Put the viewers in the standard layout, in the order SB_VMS lists them.

    Four viewers make a two by two grid and two stand side by side. The windows are
    tiled, and where a tile lands depends on which window had focus and where the pointer
    was. So this takes the windows off the workspace, brings them back one at a time with
    the window to split focused, and then swaps neighbours until the order is right. Each
    step is checked against what Hyprland reports.
    """
    def current():
        wins = viewer_windows() or {}
        return [(v["name"], wins[v["host"]][0]) for v in vms if len(wins.get(v["host"], [])) == 1]

    mine = current()
    count = len(vms)
    if count not in GRIDS or len(mine) != count:
        return False
    cols = GRIDS[count][0]
    ids = [c["workspace"]["id"] for _, c in mine]
    home = max(set(ids), key=ids.count)
    addr = {name: c["address"] for name, c in mine}
    names = [v["name"] for v in vms]
    back = subprocess.run(["hyprctl", "-j", "activeworkspace"], capture_output=True, text=True, env=hypr_env())
    back = json.loads(back.stdout)["id"] if back.returncode == 0 else home
    hypr(f'hl.dsp.focus({{ workspace = "{home}" }})')
    if grid_order(vms, viewer_windows() or {}) is None:
        for n in names:
            hypr(f'hl.dsp.window.move({{ workspace = "special:sbgrid", follow = false, window = "address:{addr[n]}" }})')
        time.sleep(0.5)
        # First and second side by side, then the third under the first and the fourth
        # under the second: a tile splits along its longer side.
        for n, split in zip(names, (None, names[0], names[0], names[1])):
            if split:
                hypr(f'hl.dsp.focus({{ window = "address:{addr[split]}" }})')
            hypr(f'hl.dsp.window.move({{ workspace = "{home}", follow = false, window = "address:{addr[n]}" }})')
            time.sleep(0.6)
    # Neighbour swaps until the order is the wanted one. Twelve is more than any order needs.
    want = list(names)
    for _ in range(12):
        order = grid_order(vms, viewer_windows() or {})
        if order is None or order == want:
            break
        i = next(k for k in range(count) if order[k] != want[k])
        j = order.index(want[i])
        # Bring want[i] toward cell i: across first, then up.
        direction = "l" if j % cols > i % cols else "r" if j % cols < i % cols else "u"
        hypr(f'hl.dsp.focus({{ window = "address:{addr[want[i]]}" }})')
        hypr(f'hl.dsp.window.swap({{ direction = "{direction}" }})')
        time.sleep(0.4)
    hypr(f'hl.dsp.focus({{ workspace = "{back}" }})')
    return grid_order(vms, viewer_windows() or {}) == want


def apply_host_fix(fix, vms):
    if fix == "window-grid":
        return arrange_grid(vms)
    by_name = {v["name"]: v for v in vms}
    if fix == "container":
        return sh(["sudo", "-n", "docker", "compose", "-f", COMPOSE, "up", "-d"], timeout=120)[0] == 0
    if fix == "container-build":
        return sh(["sudo", "-n", "docker", "compose", "-f", COMPOSE, "up", "-d", "--build"], timeout=900)[0] == 0
    if fix == "keepalive":
        return sh(["systemctl", "--user", "start", "opinionated-omarchy-gliff-keepalive.service"])[0] == 0
    wins = viewer_windows() or {}
    if fix == "window-stale":
        for host in set(wins) - {v["host"] for v in vms}:
            for c in wins[host]:
                hypr(f'hl.dsp.window.close({{ window = "address:{c["address"]}" }})')
        return True
    if fix.startswith("window:"):
        vm = by_name[fix.split(":", 1)[1]]
        for c in wins.get(vm["host"], [])[1:]:
            hypr(f'hl.dsp.window.close({{ window = "address:{c["address"]}" }})')
        if not wins.get(vm["host"]):
            # Open it where the other viewers are, so the grid fills in.
            others = [c for v in vms for c in wins.get(v["host"], [])]
            if others:
                hypr(f'hl.dsp.focus({{ workspace = "{others[0]["workspace"]["id"]}" }})')
                hypr(f'hl.dsp.focus({{ window = "address:{others[-1]["address"]}" }})')
            open_viewer(vm)
            time.sleep(6)
        return True
    if fix == "window-gather":
        mine = [c for v in vms for c in wins.get(v["host"], [])]
        ids = [c["workspace"]["id"] for c in mine]
        home = max(set(ids), key=ids.count)
        for c in mine:
            if c["workspace"]["id"] != home:
                hypr(f'hl.dsp.window.move({{ workspace = "{home}", window = "address:{c["address"]}" }})')
        return True
    return False


def apply_vm_fixes(vm, fixes, themes):
    script = SESSION
    for fix in fixes:
        if fix in VM_FIXES:
            script += VM_FIXES[fix].replace("@THEME@", shlex.quote(themes.get(vm["n"], ""))) + "\n"
    return ssh(vm["host"], script, timeout=180)


# ------------------------------------------------------------------ check

def probe_all(vms):
    def one(vm):
        port = vm.get("llm_port", 8081)
        rc, out = ssh(vm["host"], PROBE.replace("@LLM@", f"{vm['llm_host']}:{port}"), timeout=90)
        return vm["name"], (parse_probe(out) if rc == 0 else None)
    with cf.ThreadPoolExecutor(len(vms) or 1) as ex:
        return dict(ex.map(one, vms))


def run_checks(env, vms, themes, want_model, speed=True):
    """[(scope, status, check id, message, fix)]."""
    rows, served = [], None
    host, served = host_checks(env, vms, want_model, speed)
    rows += [("host",) + x for x in host]
    facts = probe_all(vms)
    now = int(time.time())
    for vm in vms:
        f = facts[vm["name"]]
        if f is None:
            rows.append((vm["name"], FAIL, "ssh", f"no ssh to {vm['host']}", None))
            continue
        rows += [(vm["name"],) + x for x in judge_vm(vm, f, themes, served, now, screen_mode(env))]
    rows += [("all VMs",) + x for x in cross_vm(facts)]
    return rows


def print_rows(rows, verbose):
    order = {FAIL: 0, WARN: 1, FIXED: 2, PASS: 3}
    for scope, status, cid, msg, fix in sorted(rows, key=lambda x: (order[x[1]], x[0])):
        if status == PASS and not verbose:
            continue
        print(f"{status:5} {scope:8} {cid:18} {msg}" + ("   [fixable]" if fix and status != PASS else ""))
    c = {s: sum(1 for x in rows if x[1] == s) for s in order}
    print(f"-- {c[PASS]} passed, {c[FIXED]} fixed, {c[WARN]} warnings, {c[FAIL]} failed")
    return c[FAIL]


def screenshots(vms, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for vm in vms:
        ssh(vm["host"], SESSION + "grim -t jpeg -q 75 /tmp/preflight.jpg", timeout=30)
        dst = os.path.join(out_dir, f"{vm['name']}.jpg")
        if sh(["scp", "-q", "-o", "BatchMode=yes", f"{SSH_USER}@{vm['host']}:/tmp/preflight.jpg", dst])[0] == 0:
            paths.append(dst)
    sheet = os.path.join(out_dir, "sheet.jpg")
    if len(paths) > 1 and sh(["magick", "montage", *paths, "-tile", "2x", "-geometry", "+4+4", sheet], timeout=60)[0] == 0:
        return sheet
    return ", ".join(paths)


def cmd_check(args, env, vms, themes):
    rows = run_checks(env, vms, themes, args.model, speed=not args.fast)
    if args.fix:
        todo = [(scope, fix) for scope, status, _, _, fix in rows if fix and status in (FAIL, WARN)]
        if todo:
            print("fixing: " + ", ".join(f"{s}:{f}" for s, f in todo))
            by_name = {v["name"]: v for v in vms}
            for name in sorted({s for s, _ in todo if s in by_name}):
                apply_vm_fixes(by_name[name], [f for s, f in todo if s == name], themes)
            host = [f"window:{scope}" if fix == "viewer" else fix for scope, fix in todo
                    if scope == "host" or fix == "viewer"]
            reshaped = any(f.startswith("window") for f in host)
            for fix in dict.fromkeys(f for f in host if f != "window-grid"):
                apply_host_fix(fix, vms)
            if reshaped:                 # opening or moving a viewer changes the tiling
                apply_host_fix("window-grid", vms)
            if any(fix == "viewer" for _, fix in todo):
                # A window that is there and disconnected needs its tab clicked, which
                # the keepalive script does for any window on the showing workspace.
                env_ = hypr_env()
                subprocess.run([os.path.join(ROOT, "tools", "gliff-keepalive.sh"), "--once"], env=env_,
                               capture_output=True, timeout=180)
                time.sleep(6)
            time.sleep(3)
            cleared = [x for x in rows if x[1] == FIXED]
            rows = run_checks(env, vms, themes, args.model, speed=False) + cleared
    failed = print_rows(rows, args.verbose)
    if args.shots:
        print("screens: " + screenshots(vms, args.shots))
    return 1 if failed else 0


# ------------------------------------------------------------------ canary

def cmd_canary(args, env, vms, themes):
    """One trivial typed case per VM of the loaded model, through the real runner.

    It exercises what no static check can: the seed, the desktop clear, the window, the
    typing, the model, the end-of-turn probe and the grader. A VM that cannot do this
    cannot do a run.
    """
    alias, _, _ = served_model()
    model = args.model or alias
    if not model:
        print("FAIL canary: no model server is running")
        return 1
    mine = [v for v in vms if v["model"] == model]
    t0 = time.time()
    try:
        run = http(f"{API}/api/runs", {"bench": CANARY_BENCH, "models": [model], "variants": ["none"], "repeats": 1,
                                       "params": {"input": "typed", "agent_timeout": args.timeout}})["run_id"]
    except urllib.error.HTTPError as e:
        print(f"FAIL canary: the bench refused the run: {e.read().decode()[:300]}")
        return 1
    print(f"canary run {run} on {model}: {', '.join(v['name'] for v in mine)}")
    while True:
        time.sleep(5)
        info = http(f"{API}/api/runs/{run}")["run"]
        if not info["running"] and info["status"] != "running":
            break
        if time.time() - t0 > args.timeout * len(mine) + 240:
            http(f"{API}/api/runs/{run}/stop", {})
            print(f"FAIL canary: run {run} did not finish, stop requested")
            return 1
    cases = http(f"{API}/api/runs/{run}/cases")["cases"]
    bad = 0
    for v, want in [(v, w) for v in mine for w in v["variant"].split("|")]:
        c = next((c for c in cases if who(c, vm_names(mine)) == v["name"]
                  and c["variant"] == want), None)
        if c is None:
            print(f"FAIL {v['name']}: no case was recorded for {want}")
            bad += 1
            continue
        passed = sum(1 for g in c["checks"] if g["passed"])
        # A turn the runner had to end is the model's behaviour, and the setup still did
        # its whole job if the file is there. Anything else on the case is the setup.
        kind = classify(c["error"])
        ok = bool(c["checks"]) and passed == len(c["checks"]) and kind in (None, "timeout")
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'} {v['name']} {want}: {passed}/{len(c['checks'])} checks, {c['latency_s'] or 0:.0f} s, "
              f"{c['completion_tokens'] or 0} tokens out"
              + (f", {'note' if ok else 'error'}: {c['error'][:200]}" if c["error"] else ""))
    # The canary is not a case anyone watches. Take its file, its window and its agent away.
    for v in mine:
        ssh(v["host"], SESSION + "rm -rf ~/sb-canary; hyprctl dispatch 'hl.dsp.window.close({ window = "
            "\"class:^sb-harness$\" })' >/dev/null 2>&1; sleep 1; pkill -x pi; true", timeout=40)
    if info["status"] != "done":
        print(f"FAIL canary: run {run} ended as {info['status']}: {info.get('error')}")
        bad += 1
    print(f"-- canary {'passed' if not bad else 'FAILED'} in {time.time() - t0:.0f} s")
    return 1 if bad else 0


# ------------------------------------------------------------------ watch

WATCH_PROBE = SESSION + r"""
p() { printf '%s=%s\n' "$1" "$2"; }
timeout 8 hyprctl -j monitors >/dev/null 2>&1 && p compositor ok || p compositor dead
timeout 8 omarchy-hyprland-session-locked >/dev/null 2>&1 && p locked yes || p locked no
p viewer "$(pgrep -c gliff-server 2>/dev/null)"
p harness "$(timeout 8 hyprctl -j clients 2>/dev/null | jq '[.[] | select(.class == "sb-harness")] | length')"
p agent_age "$(ps -o etimes= -C pi 2>/dev/null | sort -n | tail -1 | tr -d ' ')"
p mem_avail_mib "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
"""


def vm_names(vms):
    """{(model, variant): VM name}. A VM may carry several variants, written a|b."""
    return {(v["model"], w): v["name"] for v in vms for w in (v["variant"] or "").split("|")}


def who(c, vm_of):
    """The VM a case ran on. The case names its model as <alias>@<agent>."""
    key = ((c.get("model") or "").split("@")[0], c["variant"])
    return vm_of.get(key) or next((n for (_, w), n in vm_of.items() if w == c["variant"]), c["variant"])


def case_line(c, vm_of):
    passed = sum(1 for g in c["checks"] if g["passed"])
    return (f"{who(c, vm_of)} {c['variant']} {c['task_id']} {passed}/{len(c['checks'])} "
            f"{c['latency_s'] or 0:.0f}s" + (f" ERROR {c['error'][:160]}" if c["error"] else ""))


def classify(error):
    """What kind of failure a case error is, for counting runs of the same kind."""
    e = (error or "").lower()
    for key, words in (("typing", ("did not arrive intact", "focus")), ("seed", ("seed",)),
                       ("timeout", ("exceeded", "stalled")), ("context", ("context",)),
                       ("vm", ("not reachable", "ssh", "compositor"))):
        if any(w in e for w in words):
            return key
    return "other" if error else None


def snapshot(run, vms):
    """One reading of everything a watcher cares about."""
    info = http(f"{API}/api/runs/{run}")["run"]
    cases = http(f"{API}/api/runs/{run}/cases")["cases"]
    alias, _, busy = served_model()
    with cf.ThreadPoolExecutor(len(vms) or 1) as ex:
        probes = dict(ex.map(lambda v: (v["name"], parse_probe(ssh(v["host"], WATCH_PROBE, timeout=40)[1])), vms))
    rc, out = sh(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"])
    avail = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read()).group(1)) // 1024
    return {"info": info, "cases": cases, "alias": alias, "busy": busy, "vms": probes,
            "gpu": int(out.strip() or 0) if rc == 0 else -1, "host_mem": avail,
            "others": [r["id"] for r in running_runs() if r["id"] != run]}


def cmd_watch(args, env, vms, themes, once=False):
    run = args.run or next((r["id"] for r in running_runs()), None)
    waited = 0
    while run is None and not once and waited < args.wait:      # started just before its run
        time.sleep(3)
        waited += 3
        run = next((r["id"] for r in running_runs()), None)
    if run is None:
        print("no run is in progress")
        return 0 if once else 1
    info = http(f"{API}/api/runs/{run}")["run"]
    models = info["models"]
    mine = [v for v in vms if v["model"] in models] or vms
    vm_of = vm_names(mine)
    seen, since, last_beat, idle_since = set(), {}, 0.0, None
    streak = {}

    def say(level, msg):
        print(f"{time.strftime('%H:%M:%S')} {level:5} run {run}: {msg}", flush=True)

    def raised(key, bad, level, msg, hold=0):
        """Report a condition once when it has held for `hold` seconds, and once when it clears."""
        if bad:
            first = since.setdefault(key, time.time())
            if time.time() - first >= hold and key not in seen:
                seen.add(key)
                say(level, msg)
        else:
            since.pop(key, None)
            if key in seen:
                seen.discard(key)
                say("OK", f"cleared: {key}")

    done_ids = set()
    while True:
        try:
            s = snapshot(run, mine)
        except Exception as e:
            raised("bench", True, "FAIL", f"the bench app does not answer: {e}")
            time.sleep(args.every)
            continue
        raised("bench", False, "", "")
        for c in s["cases"]:
            if c["id"] in done_ids:
                continue
            done_ids.add(c["id"])
            kind = classify(c["error"])
            vm = who(c, vm_of)
            streak[vm] = streak.get(vm, 0) + 1 if kind else 0
            if kind in ("typing", "seed", "vm", "other"):
                say("FAIL", f"case {case_line(c, vm_of)}")
            elif kind or once or args.all:
                say("WARN" if kind else "INFO", f"case {case_line(c, vm_of)}")
            if streak[vm] == 3:
                say("FAIL", f"{vm} has ended three cases in a row with an error: stop and look")
        raised("second-run", bool(s["others"]), "FAIL", f"run {s['others']} is running at the same time: both type into the same windows")
        raised("model-server", s["alias"] is None, "FAIL", "the model server does not answer")
        raised("model-wrong", s["alias"] is not None and s["alias"] not in models, "FAIL",
               f"the server holds {s['alias']}, the run needs {models}")
        raised("host-memory", s["host_mem"] < 2000, "FAIL", f"workstation has {s['host_mem']} MiB available")
        for v in mine:
            p = s["vms"].get(v["name"]) or {}
            raised(f"{v['name']} ssh", not p, "FAIL", f"{v['name']} does not answer ssh", hold=60)
            if not p:
                continue
            raised(f"{v['name']} compositor", p.get("compositor") != "ok", "FAIL",
                   f"{v['name']}: Hyprland does not answer", hold=45)
            raised(f"{v['name']} locked", p.get("locked") == "yes", "FAIL", f"{v['name']} is locked", hold=45)
            raised(f"{v['name']} viewer", p.get("viewer") in ("0", ""), "WARN",
                   f"{v['name']}: the viewer window is disconnected", hold=90)
        # The runner ends a stalled case after five minutes. Say so earlier, and say which
        # it is: an agent waiting on the model, or an agent waiting on a command.
        # The last harness stays open on every VM, so the youngest agent is the live case.
        ages = {v["name"]: int((s["vms"].get(v["name"]) or {}).get("agent_age") or 0) for v in mine}
        working = [min((n for n in ages if ages[n]), key=ages.get)] if any(ages.values()) else []
        idle = bool(working) and not s["busy"]
        raised("agent-waiting", idle, "WARN",
               f"{', '.join(working)}: an agent is running and the model server has been idle for "
               f"{args.idle} s, so it is waiting on a command and not on inference", hold=args.idle)
        raised("nothing-running", not working and not s["busy"], "WARN",
               "no agent is running on any VM and the model is idle: the runner may be stuck between cases",
               hold=240)
        n = len(s["cases"])
        if once or time.time() - last_beat >= args.beat:
            last_beat = time.time()
            errs = sum(1 for c in s["cases"] if c["error"])
            say("INFO", f"{n} cases done, {errs} with an error, model {'busy' if s['busy'] else 'idle'}, "
                        f"GPU {s['gpu']}%, newest agent on {', '.join(working) or 'no VM'}, host {s['host_mem']} MiB free")
        if once:
            return 0
        if not s["info"]["running"] and s["info"]["status"] != "running":
            errs = sum(1 for c in s["cases"] if c["error"])
            say("DONE", f"ended as {s['info']['status']} with {n} cases, {errs} with an error"
                        + (f": {s['info']['error']}" if s["info"].get("error") else ""))
            return 0
        time.sleep(args.every)


# ------------------------------------------------------------------ round
#
# Everything a person did by hand during the first rounds, done by the tool: start the
# model, reset the VM, check, fix, run the canary, start the run, watch it, stop a run
# that has gone wrong, reset and run it again, and go on to the next bench when a second
# attempt is no better. It never waits for a person. What it could not put right is in
# the summary at the end and in the state file.

def model_units():
    """{alias: user unit} for every llama-*-bench unit, read from the unit's own --alias."""
    out = {}
    rc, listing = sh(["systemctl", "--user", "list-unit-files", "llama-*-bench.service", "--no-legend"])
    for unit in re.findall(r"^(\S+\.service)", listing if rc == 0 else "", re.M):
        m = re.search(r"--alias[ =](\S+)", sh(["systemctl", "--user", "cat", unit])[1])
        if m:
            out[m.group(1)] = unit
    return out


def hypervisors():
    """{vm number: ssh host} for the VMs that run on another machine."""
    path = f"{CONF}/remote-hypervisors"
    if not os.path.exists(path):
        return {}
    return {l.split()[0]: l.split()[1] for l in open(path, encoding="utf-8").read().splitlines() if l.strip()}


def virsh(vm, *words, timeout=60):
    host = hypervisors().get(vm["n"])
    if host:
        return sh(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host,
                   "virsh", "-c", "qemu:///system", *words], timeout=timeout)
    return sh(["sudo", "-n", "virsh", *words], timeout=timeout)


def wait_for(test, seconds, every=3):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(every)
    return False


def reset_vm(vm, log=print):
    """Throw a VM back to its golden image and wait for its desktop. True when it is up."""
    dom = f"opinionated-omarchy-{vm['name']}"
    off = lambda: virsh(vm, "domstate", dom)[1].strip() == "shut off"
    ssh(vm["host"], "sudo systemctl poweroff", timeout=20)
    if not wait_for(off, 90):
        virsh(vm, "destroy", dom)             # its disk is about to be replaced anyway
        if not wait_for(off, 30):
            log(f"FAIL  {vm['name']} did not shut off")
            return False
    rc, out = sh([GOLDEN, "reset", vm["n"]], timeout=180)
    if rc:
        log(f"FAIL  {vm['name']} golden image reset: {out.strip()[-200:]}")
        return False
    virsh(vm, "start", dom)
    up = lambda: parse_probe(ssh(vm["host"], WATCH_PROBE, timeout=30)[1]).get("compositor") == "ok"
    if not wait_for(up, 240, every=5):
        log(f"FAIL  {vm['name']} did not come back after the reset")
        return False
    time.sleep(30)                            # the shell, the login notifications, the viewer
    log(f"INFO  {vm['name']} reset to its golden image")
    return True


def serve(model, log=print):
    """Make the model server hold this model. The units conflict, so starting one stops the rest."""
    if served_model()[0] == model:
        return True
    unit = model_units().get(model)
    if not unit:
        log(f"FAIL  no llama-*-bench unit serves {model}")
        return False
    sh(["systemctl", "--user", "start", unit], timeout=120)
    if not wait_for(lambda: served_model()[0] == model, 420):
        log(f"FAIL  {unit} did not come up with {model}: "
            + sh(["journalctl", "--user", "-u", unit, "-n", "3", "--no-pager", "-o", "cat"])[1].strip()[-300:])
        return False
    log(f"INFO  {unit} serves {model}")
    return True


def setup_errors(cases):
    return [c for c in cases if classify(c.get("error")) in SETUP_KINDS]


def run_verdict(status, cases, expected):
    """-> (ok, why). A run counts when it finished, has its cases and none failed on the setup."""
    bad = setup_errors(cases)
    if status != "done":
        return False, f"ended as {status}"
    if len(cases) < expected:
        return False, f"{len(cases)} of {expected} cases"
    if bad:
        return False, f"{len(bad)} cases ended on a setup error, the first: {(bad[0].get('error') or '')[:140]}"
    return True, f"{len(cases)} cases"


class Watchdog:
    """Decides when a run in progress has to be stopped. Fed one snapshot at a time."""

    def __init__(self, limit, vms, now):
        self.limit, self.vms = limit, vms
        self.cases, self.progress = 0, now
        self.since = {}

    def held(self, key, bad, now, hold):
        if not bad:
            self.since.pop(key, None)
            return False
        return now - self.since.setdefault(key, now) >= hold

    def reason(self, s, now):
        """Why this run must be stopped now, or None."""
        cases = s["cases"]
        if len(cases) != self.cases:
            self.cases, self.progress = len(cases), now
        # A case cannot take longer than its limit, plus the seed, the restore and the grading.
        if now - self.progress > self.limit + 600:
            return f"no case has finished for {now - self.progress:.0f} s"
        vm_of = vm_names(self.vms)
        for v in self.vms:
            mine = [c for c in cases if who(c, vm_of) == v["name"]]
            if len(mine) >= 3 and all(classify(c.get("error")) in SETUP_KINDS for c in mine[-3:]):
                return f"{v['name']} ended three cases in a row on a setup error"
            p = s["vms"].get(v["name"]) or {}
            if self.held(f"{v['name']} ssh", not p, now, 300):
                return f"{v['name']} has not answered ssh for five minutes"
            if p and self.held(f"{v['name']} compositor", p.get("compositor") != "ok", now, 180):
                return f"{v['name']}: Hyprland has not answered for three minutes"
        if self.held("model", s["alias"] is None, now, 240):
            return "the model server has not answered for four minutes"
        return None


def supervise(run, vms, limit, log):
    """Watch one run to its end. -> (status, cases, why it was stopped or None)."""
    dog, stopped, restarted_model = Watchdog(limit, vms, time.time()), None, False
    while True:
        time.sleep(30)
        try:
            s = snapshot(run, vms)
        except Exception as e:
            log(f"WARN  run {run}: no snapshot: {str(e)[:120]}")
            if dog.held("bench", True, time.time(), 600):
                sh(["sudo", "-n", "docker", "compose", "-f", COMPOSE, "restart"], timeout=180)
                time.sleep(30)
                return "lost", [], "the bench app stopped answering and was restarted"
            continue
        dog.held("bench", False, time.time(), 0)
        if not s["info"]["running"] and s["info"]["status"] != "running":
            return s["info"]["status"], s["cases"], stopped
        if s["alias"] is None and not restarted_model:
            restarted_model = True
            unit = model_units().get(s["info"]["models"][0])
            log(f"WARN  run {run}: the model server does not answer, restarting {unit}")
            sh(["systemctl", "--user", "restart", unit], timeout=120)
        why = None if stopped else dog.reason(s, time.time())
        if why:
            stopped = why
            log(f"WARN  run {run}: stopping it: {why}")
            try:
                http(f"{API}/api/runs/{run}/stop", {})
            except Exception:
                pass
            stop_at = time.time()
        if stopped and time.time() - stop_at > limit + 300:
            # The runner stops between cases, and this one never reached the gap.
            log(f"WARN  run {run}: the runner did not stop, restarting the container")
            sh(["sudo", "-n", "docker", "compose", "-f", COMPOSE, "restart"], timeout=180)
            wait_for(lambda: sh(["curl", "-sf", "-m", "5", f"{API}/readyz"])[0] == 0, 180)
            return "lost", s["cases"], stopped


def expected_cases(bench, vms, env):
    """How many cases one repeat of a bench is on these VMs, or 0 when it cannot be told."""
    try:
        tasks = next(b["tasks"] for b in http(f"{API}/api/benches")["benches"] if b["name"] == bench)
    except Exception:
        return 0
    return count_cases(tasks, vms, env)


def count_cases(tasks, vms, env):
    skip = set((env.get("SB_TYPED_SKIP_TASKS") or "").split(","))
    return len([t for t in tasks if t not in skip]) * sum(len(v["variant"].split("|")) for v in vms)


def cmd_round(args, env, vms, themes):
    global HOLDING_QUEUE_LOCK
    import fcntl
    os.makedirs(os.path.dirname(QUEUE_LOCK), exist_ok=True)
    lock = open(QUEUE_LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another round holds the queue lock: one queue at a time")
        return 1
    HOLDING_QUEUE_LOCK = True

    def log(msg):
        print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)

    models = args.models.split(",") if args.models else list(dict.fromkeys(v["model"] for v in vms if v["model"]))
    benches = args.benches.split(",") if args.benches else ROUND_BENCHES
    state = {}
    if args.state and os.path.exists(args.state):
        state = json.load(open(args.state, encoding="utf-8"))

    def save():
        if args.state:
            with open(args.state, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(state, fh, indent=1)

    params = {"thinking": "off", "agent_timeout": args.timeout, "input": "typed"}
    canaried = set()
    for model in models:
        mine = [v for v in vms if v["model"] == model]
        if not mine:
            log(f"FAIL  no VM in SB_VM_MODELS runs {model}, skipped")
            continue
        for bench in benches:
            key = f"{model} {bench}"
            if state.get(key, {}).get("ok"):
                log(f"INFO  {key}: run {state[key]['run']} already counts, skipped")
                continue
            entry = state.setdefault(key, {"ok": False, "attempts": []})
            for attempt in range(1, args.attempts + 1):
                note = None
                if running_runs():
                    log("WARN  a run is already in progress, waiting for it")
                    wait_for(lambda: not running_runs(), 4 * 3600, every=30)
                if not serve(model, log):
                    note = "the model server did not start"
                elif not args.no_reset and not all([reset_vm(v, log) for v in mine]):
                    note = "a VM did not come back from its reset"
                else:
                    ns = argparse.Namespace(model=model, fix=True, fast=True, verbose=False, shots=None)
                    if cmd_check(ns, env, vms, themes) and cmd_check(ns, env, vms, themes):
                        note = "the pre-run check failed twice"
                    elif model not in canaried or attempt > 1:
                        if cmd_canary(argparse.Namespace(model=model, timeout=240), env, vms, themes):
                            note = "the canary failed"
                        else:
                            canaried.add(model)
                if note:
                    log(f"WARN  {key} attempt {attempt}: {note}")
                    entry["attempts"].append({"run": None, "why": note})
                    save()
                    canaried.discard(model)
                    continue
                want = expected_cases(bench, mine, env) * args.repeats
                try:
                    run = http(f"{API}/api/runs", {"bench": bench, "models": [model], "variants": ["none"],
                                                   "repeats": args.repeats, "params": params})["run_id"]
                except Exception as e:
                    detail = e.read().decode()[:200] if hasattr(e, "read") else str(e)[:200]
                    log(f"WARN  {key} attempt {attempt}: the bench refused the run: {detail}")
                    entry["attempts"].append({"run": None, "why": f"refused: {detail}"})
                    save()
                    continue
                log(f"INFO  {key}: run {run} started, attempt {attempt}, {want} cases expected")
                status, cases, stopped = supervise(run, mine, args.timeout, log)
                ok, why = run_verdict(status, cases, want)
                if stopped:
                    ok, why = False, f"stopped: {stopped}"
                passed = sum(1 for c in cases for g in c["checks"] if g["passed"])
                total = sum(len(c["checks"]) for c in cases)
                ended = sum(1 for c in cases if classify(c.get("error")) == "timeout")
                log(f"{'INFO ' if ok else 'WARN '} {key}: run {run} {'counts' if ok else 'does not count'}: {why}; "
                    f"{passed}/{total} checks, {ended} cases ended by a rule or the limit")
                entry["attempts"].append({"run": run, "why": why, "checks": [passed, total]})
                entry.update(ok=ok, run=run)
                save()
                if ok:
                    break
                canaried.discard(model)
            else:
                log(f"FAIL  {key}: no attempt counted, going on")
    log("ROUND summary")
    bad = 0
    for key, e in state.items():
        last = e["attempts"][-1] if e["attempts"] else {}
        bad += not e["ok"]
        log(f"  {'ok  ' if e['ok'] else 'FAIL'} {key}: run {e.get('run')}, {len(e['attempts'])} attempt(s), "
            f"{last.get('why')}" + (f", {last['checks'][0]}/{last['checks'][1]} checks" if last.get("checks") else ""))
    log(f"ROUND done: {len(state) - bad} of {len(state)} benches count")
    return 2 if bad else 0


def cmd_stop(args, env, vms, themes):
    print(http(f"{API}/api/runs/{args.run}/stop", {}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--fix", action="store_true", help="apply the known fixes, then check again")
    c.add_argument("--model", help="the model alias the next run needs")
    c.add_argument("--shots", metavar="DIR", help="save a screenshot per VM and a sheet of all of them")
    c.add_argument("--fast", action="store_true", help="skip the completion that measures decode speed")
    c.add_argument("-v", "--verbose", action="store_true", help="print passes too")
    c = sub.add_parser("canary")
    c.add_argument("--model")
    c.add_argument("--timeout", type=int, default=240)
    for name in ("watch", "status"):
        c = sub.add_parser(name)
        c.add_argument("run", nargs="?", type=int)
        c.add_argument("--every", type=int, default=30)
        c.add_argument("--beat", type=int, default=900, help="seconds between progress lines")
        c.add_argument("--idle", type=int, default=150)
        c.add_argument("--all", action="store_true", help="print every finished case")
        c.add_argument("--wait", type=int, default=120, help="seconds to wait for a run to start")
    c = sub.add_parser("stop")
    c.add_argument("run", type=int)
    c = sub.add_parser("round", help="run a whole round unattended")
    c.add_argument("--models", help="comma separated aliases, default every model in SB_VM_MODELS")
    c.add_argument("--benches", help="comma separated, default the seven agentic benches")
    c.add_argument("--repeats", type=int, default=1)
    c.add_argument("--timeout", type=int, default=900, help="seconds per case")
    c.add_argument("--attempts", type=int, default=2, help="tries per bench before going on")
    c.add_argument("--state", metavar="FILE", help="what has run, so a second start resumes")
    c.add_argument("--no-reset", action="store_true", help="do not reset the VM before each bench")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)      # a log file must show progress as it happens
    env = compose_env(open(COMPOSE, encoding="utf-8").read())
    vms = parse_vms(env)
    themes = parse_themes(open(STANDARD, encoding="utf-8").read())
    if args.cmd == "status":
        return cmd_watch(args, env, vms, themes, once=True)
    return {"check": cmd_check, "canary": cmd_canary, "watch": cmd_watch, "stop": cmd_stop,
            "round": cmd_round}[args.cmd](args, env, vms, themes)


if __name__ == "__main__":
    sys.exit(main())
