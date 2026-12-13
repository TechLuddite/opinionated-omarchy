"""Test-VM targets for the agentic lane: ssh, tmux, isolation, skill delivery.

Every case in the agentic lane runs on a real Omarchy VM. This module is the whole of
the contact surface with those machines, and four decisions in it are load-bearing.

WHY TMUX AND NOT PLAIN SSH. The runner could just `ssh vm pi ...` and read stdout. It
runs each case as its own window inside a long-lived tmux session instead, because a
person watching the VM's console sees exactly what the runner sees, live, with no
second copy of anything. The console terminal is attached READ-ONLY, which is why the
runner must never use `tmux send-keys`: tmux refuses it outright while a read-only
client is attached ("client is read-only"). Launching the command AS the window is the
supported path and is more robust anyway -- nothing is typed at a shell prompt, so
there is no prompt to be confused by.

WHY THE RUNNER NEVER TOUCHES LIBVIRT. A full disk rollback between cases would be the
strongest isolation available, and on btrfs it costs about a second (tools/golden-test-vm.sh).
The container cannot do it: it runs with cap_drop ALL, no-new-privileges and no libvirt
socket, and handing it the host's hypervisor would trade a real security property for
convenience. So per-case isolation happens INSIDE the VM -- the paths a bench declares
are tarred once at run start and restored before every case. That is weaker than a disk
reset and the README says so plainly: it resets what the bench declares, and nothing
else. The disk-level reset stays an operator action between runs.

WHY A DEDICATED KEY. The container gets skillbench/secrets/bench_ed25519, never the
operator's own key. It guards two disposable VMs and nothing else.

WHY SKILLS ARE MATERIALISED AS FILES. In the chat lane a skill is injected as a system
prompt with its frontmatter stripped. Here pi loads it the way the real harness does:
`pi --skill <dir>`, a directory of real files WITH their frontmatter, because the
frontmatter is what pi's own discovery consumes. Same bundle, same order, delivered
the way the tool actually reads it.
"""
import asyncio
import hashlib
import json
import os
import posixpath
import re
import shlex

SSH_KEY = os.environ.get("SB_SSH_KEY", "/secrets/bench_ed25519")
SSH_USER = os.environ.get("SB_VM_USER", "techluddite")
TMUX_SESSION = os.environ.get("SB_TMUX_SESSION", "bench")
REMOTE_ROOT = "/tmp/skillbench"

SSH_OPTS = [
    "-i", SSH_KEY,
    "-o", "BatchMode=yes",
    "-o", "IdentitiesOnly=yes",
    "-o", "ConnectTimeout=10",
    # These are throwaway VMs on a NAT bridge whose host keys change on every rebuild.
    # Pinning them would mean a rebuild breaks the bench with a MITM warning; the
    # threat model here (loopback-only libvirt bridge, disposable targets) does not
    # justify that trade.
    "-o", "StrictHostKeyChecking=no",
    "-o", "UserKnownHostsFile=/dev/null",
    "-o", "LogLevel=ERROR",
]


class VMError(RuntimeError):
    pass


class StartGate:
    """Holds every VM of a side by side step at "prompt typed" until all are there.

    Each VM types its prompt, opens the connection that will press Return, and calls
    arrive(). The last arrival releases all of them in the same turn of the event loop,
    so the Returns leave within a few milliseconds of each other. A VM whose case fails
    before it gets that far calls leave(), or the others would wait for it forever.
    """

    def __init__(self, parties):
        self.left = parties
        self.seen = set()
        self.open = asyncio.Event()
        if parties <= 0:
            self.open.set()

    def _count(self, who):
        if who not in self.seen:
            self.seen.add(who)
            self.left -= 1
            if self.left <= 0:
                self.open.set()

    async def arrive(self, who):
        self._count(who)
        await self.open.wait()

    def leave(self, who):
        self._count(who)


def _parse_hosts(raw):
    """'test4=172.20.20.131,test5=10.0.0.2' -> {'test4': '172.20.20.131', ...}"""
    out = {}
    for chunk in (raw or "").split(","):
        name, _, host = chunk.strip().partition("=")
        if name and host:
            out[name.strip()] = host.strip()
    return out


# Per-VM Ollama address, for VMs that do not sit on the workstation's libvirt bridge.
OLLAMA_HOSTS = _parse_hosts(os.environ.get("SB_VM_OLLAMA_HOSTS", ""))
# Per-VM model pin for typed runs, as name=model. Same shape as the map above.
VM_MODELS = _parse_hosts(os.environ.get("SB_VM_MODELS", ""))
# Optional per-VM OpenAI server port override, as name=port (e.g. test3=8081,test4=8082),
# so two VMs can run the same model side by side on two separate GPUs.
VM_OPENAI_PORTS = {
    k: int(v) for k, v in _parse_hosts(os.environ.get("SB_VM_OPENAI_PORTS", "")).items()
    if v.isdigit()
}


def _parse_targets(raw):
    """'test1=192.168.122.177,test2=192.168.122.112:pi:skill:omarchy' -> [(name, host, agent, variant), ...]

    The optional `:agent:variant` suffix pins an arm to a machine for the typed lane
    (see VM.run_typed): that VM always runs that harness with that skill variant. The
    variant may itself contain a colon, so only the first two are separators. A bare
    `name=host` carries no arm and is what the headless lane has always used.

    A VM may carry several variants, written `none|stock`. It then runs every case
    once per variant, which is the layout with one model per VM. The fourth item of
    each tuple is that list joined as written, and VM.variants splits it.
    """
    out = []
    for chunk in (raw or "").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        name, _, rest = chunk.partition("=")
        if not rest:
            raise VMError(f"malformed SB_VMS entry {chunk!r}; want name=host[:agent:variant]")
        host, _, arm = rest.strip().partition(":")
        agent, _, variant = arm.partition(":")
        if arm and not (agent and variant and all(v.strip() for v in variant.split("|"))):
            raise VMError(f"malformed SB_VMS entry {chunk!r}; an arm needs both agent and variant")
        out.append((name.strip(), host.strip(), agent or None, variant or None))
    return out


# The terminal the typed lane opens on a VM's desktop. Matched by app id, never by
# title: pi retitles its window to "π - <user>" and opencode to its session title.
HARNESS_APP_ID = "sb-harness"

# The VM's screen and the harness window on it. SB_VM_SCREEN names the screen, and it is
# the picture area of one gliff window in the standard layout on a 2560x1440 monitor, so
# a VM pixel is a screen pixel and nothing is letterboxed: 1260x640 for four VMs in a two
# by two grid, 1260x1340 for two tall VMs side by side. It is the PREFERRED mode of the
# VM's video device, set in the libvirt domain (<resolution x='1260' y='640'/>), and not
# something this module sets. Setting it live was tried first and lasted until the first
# `hyprctl reload`, which agents run to apply their own edits: in run 60 three of four VMs
# were back on 1280x800 within one task.
# An even 40 px of desktop shows on every side below the 26 px bar: the operator wants
# the harness to take most of the room and the background to stay visible around it.
def parse_screen(text):
    """'1260x640' -> (1260, 640). Anything else raises, because a wrong size letterboxes."""
    w, sep, h = (text or "").strip().lower().partition("x")
    if not (sep and w.isdigit() and h.isdigit() and int(w) >= 640 and int(h) >= 480):
        raise VMError(f"malformed SB_VM_SCREEN {text!r}; expected WIDTHxHEIGHT, for example 1260x640")
    return int(w), int(h)


SCREEN_W, SCREEN_H = parse_screen(os.environ.get("SB_VM_SCREEN") or "1260x640")
HARNESS_W, HARNESS_H = SCREEN_W - 80, SCREEN_H - 106
# The test VMs' login password, committed in CLAUDE.md on purpose. Used only to unlock.
VM_PASSWORD = os.environ.get("SB_VM_PASSWORD", "omarchytest")

# What a command needs to reach the VM's graphical session from ssh. None of it is in
# a login shell's environment, because the session belongs to a different process tree.
SESSION_ENV = (
    "export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-1 "
    "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; "
    "export HYPRLAND_INSTANCE_SIGNATURE=$(ls -t \"$XDG_RUNTIME_DIR/hypr\" | head -1); "
)

# A typed case is observed once a minute. An agent that starts a game, an app or a
# server in the foreground gets no reply from that command, so it waits until the time
# limit, and in run 121 that was 15 minutes on three of the first four cases. The
# observation is a screenshot for a person and one line from the process table for the
# runner: the oldest command the harness is waiting on, its age, whether anything it
# started has a window open, and the CPU time its process tree has used.
WATCH_EVERY = float(os.environ.get("SB_WATCH_EVERY", "60"))
# A command still open after this long with a window on screen is waiting for somebody
# to close the window, and nobody will.
STALL_WINDOW_S = float(os.environ.get("SB_STALL_WINDOW_S", "120"))
# With no window the same call needs more evidence, because a build or a download is
# also one long command: the tree must have used almost no CPU since the last look.
STALL_IDLE_S = float(os.environ.get("SB_STALL_IDLE_S", "300"))
STALL_IDLE_TICKS = 100          # one CPU-second at the usual 100 ticks per second
# The other way a turn never ends: the model repeats one tool call. In run 121 a
# finished qwen3-coder case sent the same summary and `bash exit` every four seconds
# for the rest of its 900. The caller supplies the probe, because reading a session
# record is harness-specific. It prints "<count> <call>" for the run of identical
# calls at the end of the record.
LOOP_REPEATS = int(os.environ.get("SB_LOOP_REPEATS", "8"))
# A second shape, from run 134: qwen3-coder finished `binding-user-tree` and then rotated
# through a handful of `echo "SUCCESS: ..."` calls, 185 tool calls in ten minutes, with
# no call ever repeated eight times in a row. The probe's second line is
# "window <calls> <distinct>" for the last LOOP_WINDOW calls. In that session the last
# 32 calls were 5 different ones from the 79th call on. An agent that is still working
# changes what it calls: an edit differs each time even when the build after it does not.
LOOP_WINDOW = int(os.environ.get("SB_LOOP_WINDOW", "32"))
LOOP_DISTINCT = int(os.environ.get("SB_LOOP_DISTINCT", "6"))
# A third shape, from run 141: the same model finished `app-dice` and then announced it,
# 133 tool calls in thirteen minutes, each an `echo` with the wording changed, so 22 of
# the last 32 calls were different. The probe's "call <json>" lines carry the calls, and
# a case ends when at least LOOP_PRINT_ONLY of the last LOOP_WINDOW only print.
LOOP_PRINT_ONLY = int(os.environ.get("SB_LOOP_PRINT_ONLY", "28"))
_PRINTS = ("echo", "printf", "true", ":", "exit")


def prints_only(call):
    """True for a bash tool call that changes nothing and reads nothing: echo and the like.

    A leading `cd <dir>` is allowed, because the model prefixes every command with one.
    Anything with a pipe, a redirect or a substitution is not print-only.
    """
    try:
        name, args = json.loads(call)
        command = args["command"]
    except (ValueError, TypeError, KeyError):
        return False
    if name != "bash" or not isinstance(command, str) or re.search(r"[|><`]|\$\(", command):
        return False
    parts = [p.strip() for p in re.split(r"&&|;|\n", command) if p.strip()]
    if parts and parts[0].split()[0] == "cd":
        parts = parts[1:]
    return bool(parts) and all(p.split()[0] in _PRINTS for p in parts)

WATCH_SCRIPT = r"""#!/usr/bin/env bash
# <work> <frame>  ->  "<pid> <age s> <window 0|1> <cpu ticks> <command>", or nothing
work=$1; frame=$2
mkdir -p "$work/watch"
timeout 15 grim -t jpeg -q 60 "$work/watch/$frame.jpg" 2>/dev/null
clients=$(timeout 5 hyprctl -j clients) || exit 0
fp=$(jq -r '.[]|select(.class=="%(app)s")|.pid' <<<"$clients" | head -1)
[ -n "$fp" ] || exit 0
tool=
for sh in $(pgrep -P "$fp"); do            # bash -l harness.sh
  for h in $(pgrep -P "$sh"); do           # the harness
    tool=$(pgrep -o -P "$h" -x 'bash|sh|zsh')
    # A shell that was handed one command replaces itself with it, so the child is then
    # named for the command. Run 139: pi's child was `xdg-open`, a browser sat open for
    # twelve minutes, and this script printed nothing because it looked only for a shell.
    [ -n "$tool" ] || tool=$(pgrep -o -P "$h")
    [ -n "$tool" ] && break 2
  done
done
[ -n "$tool" ] || exit 0
tree() { echo "$1"; for k in $(pgrep -P "$1"); do tree "$k"; done; }
pids=$(tree "$tool")
wins=$(jq -r '.[].pid' <<<"$clients")
win=0; ticks=0
for p in $pids; do
  grep -qx "$p" <<<"$wins" && win=1
  if read -r -a f < <(sed 's/^.*) //' "/proc/$p/stat" 2>/dev/null); then
    ticks=$((ticks + f[11] + f[12] + f[13] + f[14]))
  fi
done
age=$(ps -o etimes= -p "$tool" | tr -d ' ')
[ -n "$age" ] || exit 0
printf '%%s %%s %%s %%s %%s\n' "$tool" "$age" "$win" "$ticks" "$(ps -o args= -p "$tool" | cut -c1-300)"
""" % {"app": HARNESS_APP_ID}


def parse_watch(out):
    """One line of WATCH_SCRIPT -> dict, or None when the harness waits on nothing."""
    for line in (out or "").splitlines():
        parts = line.split(None, 4)
        if len(parts) == 5 and all(p.isdigit() for p in parts[:4]):
            return {"pid": int(parts[0]), "age": int(parts[1]), "window": parts[2] == "1",
                    "ticks": int(parts[3]), "command": parts[4]}
    return None


def loop_reason(out):
    """A loop probe's output -> why the case is looping, or None.

    Line one is "<count> <call>", the run of identical calls at the end of the record.
    Line two, which an older probe does not print, is "window <calls> <distinct>".
    The "call <json>" lines after it are the last LOOP_WINDOW calls, oldest first.
    """
    lines = (out or "").strip().splitlines()
    count, _, call = (lines[0] if lines else "").partition(" ")
    if count.isdigit() and int(count) >= LOOP_REPEATS:
        return f"the agent made the same tool call {count} times in a row: {call[:300]}"
    for line in lines[1:]:
        parts = line.split()
        if len(parts) == 3 and parts[0] == "window" and parts[1].isdigit() and parts[2].isdigit():
            calls, distinct = int(parts[1]), int(parts[2])
            if calls >= LOOP_WINDOW and distinct <= LOOP_DISTINCT:
                return (f"the agent's last {calls} tool calls were only {distinct} different "
                        f"calls, the latest: {call[:300]}")
    recent = [line[5:] for line in lines[1:] if line.startswith("call ")]
    printing = sum(prints_only(c) for c in recent)
    if len(recent) >= LOOP_WINDOW and printing >= LOOP_PRINT_ONLY:
        return (f"{printing} of the agent's last {len(recent)} tool calls only printed "
                f"text, the latest: {recent[-1][:300]}")
    return None


def stall_reason(seen, before):
    """Why this case will not finish on its own, or None. `before` is the last look."""
    if not seen:
        return None
    if seen["window"] and seen["age"] >= STALL_WINDOW_S:
        return (f"a command the agent started has kept a window open for {seen['age']}s "
                f"and has not returned: {seen['command']}")
    if (seen["age"] >= STALL_IDLE_S and before and before["pid"] == seen["pid"]
            and seen["ticks"] - before["ticks"] < STALL_IDLE_TICKS):
        return (f"a command the agent started has run for {seen['age']}s and used no CPU "
                f"since the last look: {seen['command']}")
    return None



class VM:
    def __init__(self, name, host, user=SSH_USER, agent=None, variant=None):
        self.name = name
        self.host = host
        self.user = user
        self.agent = agent              # typed lane only: the harness this VM runs
        # Typed lane only: the skill variants it runs, in the order written. `variant`
        # is the first, kept for callers that predate a VM carrying more than one.
        self.variants = [v.strip() for v in variant.split("|")] if variant else []
        if len(set(self.variants)) != len(self.variants):
            raise VMError(f"SB_VMS entry for {name} names a variant twice: {variant!r}")
        self.variant = self.variants[0] if self.variants else None
        # Where THIS VM reaches Ollama. None means the runner's default, the libvirt
        # bridge address. A VM on another host needs the workstation's LAN address.
        self.ollama_host = OLLAMA_HOSTS.get(name)
        # The one model THIS VM runs in a typed run, or None for every model. With it a
        # suite can give each model its own pair of VMs, one per skill variant.
        self.model = VM_MODELS.get(name)
        self.openai_port = VM_OPENAI_PORTS.get(name)

    def __repr__(self):
        return f"<VM {self.name} {self.host}>"

    # ------------------------------------------------------------- primitives

    async def run(self, command, timeout=60):
        """Run a shell command on the VM, in a LOGIN shell. -> (returncode, output).

        The login shell is not cosmetic. Omarchy exports OMARCHY_PATH from ~/.bashrc, so
        a plain non-interactive `ssh host omarchy ...` runs with it unset and every
        omarchy subcommand fails with `find: '/themes/': No such file or directory`.
        A bench that hit that would be measuring an environment no real user ever has.

        Never raises on a non-zero exit: a failing command is data here (a post
        assertion that did not hold, a probe that says the VM is not ready), and the
        caller decides what it means.
        """
        argv = ["ssh", *SSH_OPTS, f"{self.user}@{self.host}",
                f"bash -lc {shlex.quote(command)}"]
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        except FileNotFoundError as e:                  # no ssh client in the image
            raise VMError(f"cannot exec ssh: {e}") from e
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return 124, f"[timed out after {timeout}s]"
        return proc.returncode, (out or b"").decode("utf-8", "replace")

    async def check(self, command, timeout=60):
        rc, out = await self.run(command, timeout)
        if rc != 0:
            raise VMError(f"{self.name}: `{command[:120]}` exited {rc}: {out.strip()[:300]}")
        return out

    async def put(self, remote_path, content, mode=None):
        """Write a file on the VM, content passed on stdin rather than argv.

        Bench prompts and seed scripts contain quotes, newlines and $; putting them in a
        command line is how a bench spec silently becomes a different bench spec.
        """
        quoted = shlex.quote(remote_path)
        cmd = f"mkdir -p {shlex.quote(posixpath.dirname(remote_path))} && cat > {quoted}"
        if mode:
            cmd += f" && chmod {mode} {quoted}"
        argv = ["ssh", *SSH_OPTS, f"{self.user}@{self.host}", cmd]
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        payload = content if isinstance(content, (bytes, bytearray)) else content.encode("utf-8")
        out, _ = await proc.communicate(payload)
        if proc.returncode != 0:
            raise VMError(f"{self.name}: writing {remote_path} failed: "
                          f"{(out or b'').decode('utf-8', 'replace')[:200]}")

    async def ready(self):
        rc, _ = await self.run("true", timeout=15)
        return rc == 0

    # ------------------------------------------------------------- the mirror

    async def run_in_tmux(self, window, command, timeout, linger=3):
        """Run a command as its own tmux window. -> (returncode, output, timed_out).

        The window is the unit of work, so nothing is ever typed into a shell and the
        read-only console viewer follows each case automatically as it becomes the
        active window.

        Completion is signalled by an rc file rather than by watching tmux: a window
        can vanish for reasons that are not the command finishing, and an rc file that
        exists means the command definitely ran to completion.
        """
        work = posixpath.join(REMOTE_ROOT, window)
        script = (
            "#!/usr/bin/env bash\n"
            f"cd {shlex.quote(work)}\n"
            "{ " + command + " ; } 2>&1 | tee output.log\n"
            "echo ${PIPESTATUS[0]} > rc\n"
            # Hold the window open briefly so a person watching sees the final frame
            # instead of the window disappearing the instant the agent stops.
            f"sleep {int(linger)}\n"
        )
        # Clear only the completion markers, never the directory: the caller has
        # already staged prompt.txt (and any seed) in here, and wiping it would delete
        # the very inputs this window is about to run.
        await self.run(
            f"mkdir -p {shlex.quote(work)} && "
            f"rm -f {shlex.quote(posixpath.join(work, 'rc'))} "
            f"{shlex.quote(posixpath.join(work, 'output.log'))}", timeout=30)
        await self.put(posixpath.join(work, "case.sh"), script, mode="755")

        # -d so the new window does not steal focus from a window still being watched;
        # tmux still makes it the active window for a client that has none.
        # `bash -l`, for the same reason run() uses a login shell -- and here it matters
        # twice over. A tmux window inherits the TMUX SERVER's environment, not this ssh
        # session's, and that server was started by a systemd user unit with no profile
        # sourced at all. pi then passes what it inherits to every command its own bash
        # tool runs, so without this the AGENT would be the thing without OMARCHY_PATH.
        rc, out = await self.run(
            f"tmux new-window -t {shlex.quote(TMUX_SESSION)} -n {shlex.quote(window)} "
            f"{shlex.quote('bash -l ' + posixpath.join(work, 'case.sh'))}", timeout=30)
        if rc != 0:
            raise VMError(f"{self.name}: could not open tmux window {window!r}: {out.strip()[:200]}")

        rc_path = posixpath.join(work, "rc")
        deadline = asyncio.get_event_loop().time() + timeout
        while asyncio.get_event_loop().time() < deadline:
            code, body = await self.run(f"cat {shlex.quote(rc_path)} 2>/dev/null", timeout=20)
            if code == 0 and body.strip().isdigit():
                _, output = await self.run(
                    f"cat {shlex.quote(posixpath.join(work, 'output.log'))} 2>/dev/null",
                    timeout=60)
                return int(body.strip()), output, False
            await asyncio.sleep(2)

        # Timed out. Kill the window so a hung agent cannot occupy the console (and the
        # VM) for the rest of the run, but keep whatever it managed to print.
        await self.run(f"tmux kill-window -t {shlex.quote(TMUX_SESSION + ':' + window)} "
                       f"2>/dev/null || true", timeout=30)
        _, output = await self.run(
            f"cat {shlex.quote(posixpath.join(work, 'output.log'))} 2>/dev/null", timeout=60)
        return 124, output, True

    # ------------------------------------------------------------- the typed lane

    async def fetch(self, remote_path, local_path):
        """Copy one file off the VM, bytes intact. -> True when it arrived non-empty."""
        argv = ["ssh", *SSH_OPTS, f"{self.user}@{self.host}", f"cat {shlex.quote(remote_path)}"]
        proc = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        data, _ = await proc.communicate()
        if proc.returncode != 0 or not data:
            return False
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        with open(local_path, "wb") as f:
            f.write(data)
        return True

    async def _harness_focused(self):
        _, out = await self.run(
            SESSION_ENV + f"hyprctl dispatch 'hl.dsp.focus({{ window = \"class:^{HARNESS_APP_ID}$\" }})' "
            ">/dev/null 2>&1; sleep 0.4; hyprctl -j activewindow | jq -r .class", timeout=20)
        return out.strip().splitlines()[-1:] == [HARNESS_APP_ID]

    async def close_harness(self):
        await self.run(
            SESSION_ENV + f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"class:^{HARNESS_APP_ID}$\" }})' "
            ">/dev/null 2>&1; true", timeout=20)

    async def clear_desktop(self):
        """Dismiss any open menu and close every window, the last harness included.

        A case inherits whatever the previous agent left on screen, and agents leave
        things. In run 59 one tested its new keybinding by sending keys itself, which
        opened terminals and left Omarchy's System menu (Lock, Suspend, Reboot,
        Shutdown) holding focus, so the next two cases on that VM could not be typed.
        The menu is hidden through the shell's own IPC first: it is a layer, not a
        window, it takes the keyboard while it is up, and an Escape key did not close it.
        """
        # The desktop shell first: the bar, the menu, the lock and the idle timers are all
        # one Quickshell process, and an agent can kill it. After run 141's twenty-four
        # stock-skills cases test4 had no shell, and nothing had said which case took it:
        # every `omarchy-shell` call below fails in silence without one. omarchy-restart-shell
        # returns when the new shell answers. On a session that is locked with no locker it
        # locks again, which the unlock below then types its way out of.
        _, out = await self.run(
            SESSION_ENV + "if OMARCHY_SHELL_IPC_TIMEOUT=3s omarchy-shell shell ping >/dev/null 2>&1; "
            "then echo up; elif timeout 120 omarchy-restart-shell >/dev/null 2>&1; "
            "then echo restarted; else echo dead; fi", timeout=150)
        self.shell_state = (out or "").strip().splitlines()[-1] if (out or "").strip() else "unknown"
        # Unlock next. A locked session takes every keystroke, and Omarchy's lock has no
        # unlock call, so the only way in is the password, typed. A VM locks while it
        # waits its turn whenever a seed or an agent has re-enabled the idle lock: the
        # idle-lock bench's seed restores the stock shell.json, which does exactly that.
        # The password is the test VMs' published one and guards nothing.
        await self.run(
            SESSION_ENV + "if timeout 8 omarchy-hyprland-session-locked; then "
            f"wtype -k Return; sleep 1; wtype -d 40 {shlex.quote(VM_PASSWORD)}; sleep 0.3; "
            "wtype -k Return; sleep 3; fi; true", timeout=40)
        # Keep the screen on. A seed, a restore or an agent can put the idle timers back,
        # and a VM that blanks, locks or starts its screensaver shows nothing to a
        # watcher. So every case re-asserts stay-awake, wakes the display and makes sure
        # the screensaver is marked off, whatever the last case left behind.
        await self.run(
            # `omarchy-shell idle disable` is the call that counts. omarchy-toggle-idle only
            # touches a state file the shell watches, and after a restore has replaced
            # ~/.local/state/omarchy the shell no longer sees it: test4 locked on its idle
            # timer on 2026-12-01 with the file present and the shell reporting
            # stayAwake=false.
            SESSION_ENV + "omarchy-toggle-idle stay-awake >/dev/null 2>&1; "
            "omarchy-shell -q idle disable >/dev/null 2>&1; "
            "[ -e ~/.local/state/omarchy/toggles/screensaver-off ] || "
            "omarchy-toggle-screensaver >/dev/null 2>&1; "
            "timeout 8 hyprctl dispatch 'hl.dsp.dpms({ action = \"on\" })' >/dev/null 2>&1; true",
            timeout=40)
        await self.run(
            # Notifications too: 4.6 raises "Switch to Google Chrome?" at every login,
            # and it sits over the top right corner of the harness window.
            SESSION_ENV + "omarchy-shell -q shell hide omarchy.menu; "
            "omarchy-shell -q notifications dismissAll; wtype -k Escape; sleep 0.3; "
            "for a in $(hyprctl -j clients | jq -r '.[].address'); do "
            "hyprctl dispatch \"hl.dsp.window.close({ window = \\\"address:$a\\\" })\" "
            ">/dev/null 2>&1; done; sleep 1; true", timeout=40)

    async def _arm_return(self):
        """Open a connection that presses Return the moment it is sent a line.

        Making an ssh connection takes a few hundred milliseconds and varies, so a
        Return sent with a fresh connection per VM lands at a different moment on each.
        This one is made ahead of time and waits on stdin. It checks focus again before
        the key, on the VM, because other VMs may have kept this one waiting.
        """
        command = (SESSION_ENV + "echo armed; read -r _ || exit 4; "
                   f"timeout 5 hyprctl dispatch 'hl.dsp.focus({{ window = \"class:^{HARNESS_APP_ID}$\" }})' "
                   ">/dev/null 2>&1; sleep 0.4; "
                   f'[ "$(timeout 5 hyprctl -j activewindow | jq -r .class)" = {HARNESS_APP_ID} ] || exit 3; '
                   "wtype -k Return")
        proc = await asyncio.create_subprocess_exec(
            "ssh", *SSH_OPTS, f"{self.user}@{self.host}", f"bash -lc {shlex.quote(command)}",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT)
        try:
            line = await asyncio.wait_for(proc.stdout.readline(), 30)
        except asyncio.TimeoutError:
            line = b""
        if line.strip() != b"armed":
            proc.kill()
            raise VMError(f"{self.name}: could not prepare the Return key: {line.decode(errors='replace').strip()[:200]}")
        return proc

    async def _fire_return(self, proc):
        proc.stdin.write(b"\n")
        await proc.stdin.drain()
        try:
            rc = await asyncio.wait_for(proc.wait(), 20)
        except asyncio.TimeoutError:
            proc.kill()
            raise VMError(f"{self.name}: the Return key did not go through")
        if rc == 3:
            raise VMError(f"{self.name}: focus left the harness terminal before Return")
        if rc != 0:
            raise VMError(f"{self.name}: pressing Return failed with exit {rc}")

    async def run_typed(self, window, launch, prompt, done_probe, timeout,
                        startup=10, poll=4, loop_probe=None, gate=None):
        """Run one case the way a person would. -> timed_out.

        Opens the harness's own interactive TUI in a floating terminal on the VM's
        desktop, TYPES the prompt into it as keystrokes, presses Return, and waits for
        the harness's session record to say the turn is over. Nothing is passed on a
        command line and nothing runs headless, so the agent meets what a user meets:
        its real startup, its real permission model, its real working directory.

        `launch` is the shell command that starts the TUI. `done_probe` is a shell
        command that exits 0 once the session record shows the agent idle. Both are the
        caller's, because they are the only harness-specific parts.

        Everything happens inside the guest over ssh (wtype, hyprctl, grim), for the
        reason the module docstring gives for never touching libvirt.

        The focus guard runs before the text and again before Return. Keystrokes go to
        whatever holds focus, and a prompt typed into the wrong window is a case that
        silently never ran. A failed guard raises, which records an error and not a
        zero score.

        The window is left open, and the next call closes it before opening its own.
        A screenshot is written to <work>/final.png either way, and one a minute to
        <work>/watch/. A case whose agent is waiting on a command that will not return
        (see stall_reason), or is repeating one tool call (see loop_reason, checked when
        the caller gives a `loop_probe`), ends early: it returns True like a timeout, the harness is
        halted the same way, and self.stalled says why.
        """
        work = posixpath.join(REMOTE_ROOT, window)
        await self.clear_desktop()
        await self.put(posixpath.join(work, "harness.sh"),
                       "#!/usr/bin/env bash\n" + launch + "\n", mode="755")
        # Launch stock Omarchy tiled foot with default font and full viewport room (no float/resize/center).
        rc, out = await self.run(
            SESSION_ENV +
            f"setsid -f foot --app-id {HARNESS_APP_ID} -T {shlex.quote(window)} "
            f"bash -l {shlex.quote(posixpath.join(work, 'harness.sh'))} >/dev/null 2>&1; "
            "sleep 2",
            timeout=40)
        if rc != 0:
            raise VMError(f"{self.name}: could not open the harness terminal: {out.strip()[:200]}")
        await asyncio.sleep(startup)

        if not await self._harness_focused():
            # Once more after a pause, then give up with what was on screen, because
            # "not focused" alone does not say what took the keyboard.
            await asyncio.sleep(5)
            if not await self._harness_focused():
                _, seen = await self.run(
                    SESSION_ENV + "timeout 5 hyprctl -j activewindow | jq -c '[.class,.title]'; "
                    "timeout 5 hyprctl -j layers | jq -r '.[].levels[][]?.namespace' | tr '\n' ' '; "
                    "timeout 5 hyprctl -j clients | jq -c '[.[]|.class]'", timeout=30)
                raise VMError(f"{self.name}: the harness terminal is not focused; nothing was "
                              f"typed. On screen: {' '.join(seen.split())[:200]}")
        # One line: Return submits, so a newline inside the prompt would send half of it.
        # The text goes to the VM as a FILE and reaches wtype as one argument. `wtype -`
        # (stdin) is not usable: wtype 0.4 builds its keymap from the first chunk it
        # reads, so every character that first appears later is silently dropped. A
        # 260-character prompt arrived as "esole it. he lie configuration" for "Resolve
        # it. The live configuration", at 12 ms and at 30 ms per key alike.
        typed_path = posixpath.join(work, "typed.txt")
        await self.put(typed_path, " ".join(prompt.split()))
        rc, out = await self.run(
            SESSION_ENV + f'wtype -d 12 -- "$(cat {shlex.quote(typed_path)})"', timeout=120)
        if rc != 0:
            raise VMError(f"{self.name}: wtype failed: {out.strip()[:200]}")
        if not await self._harness_focused():
            raise VMError(f"{self.name}: focus left the harness terminal before Return")
        if gate:
            # Side by side: the prompt is typed and waits. Return goes out on every VM
            # at once when the last one has typed its own.
            armed = await self._arm_return()
            try:
                await gate.arrive(self.name)
            except BaseException:
                armed.kill()
                raise
            await self._fire_return(armed)
        else:
            await self.run(SESSION_ENV + "wtype -k Return", timeout=20)

        watch_path = posixpath.join(work, "watch.sh")
        await self.put(watch_path, WATCH_SCRIPT, mode="755")
        self.stalled = None
        started = asyncio.get_event_loop().time()
        deadline = started + timeout
        next_look = started + WATCH_EVERY
        timed_out = True
        polls = frame = 0
        before = None
        while asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(poll)
            code, _ = await self.run(done_probe, timeout=60)
            if code == 0:
                timed_out = False
                break
            polls += 1
            # About every half minute, make sure there is still a desktop. An agent that
            # freezes Hyprland would otherwise hold its VM until the time limit.
            if polls % 8 == 0 and not await self.compositor_ok():
                raise VMError(f"{self.name}: Hyprland stopped answering during the case")
            now = asyncio.get_event_loop().time()
            if now >= next_look:
                next_look = now + WATCH_EVERY
                frame += 1
                _, out = await self.run(
                    SESSION_ENV + f"bash {shlex.quote(watch_path)} {shlex.quote(work)} {frame:03d}",
                    timeout=60)
                seen = parse_watch(out)
                reason = stall_reason(seen, before)
                before = seen
                if not reason and loop_probe:
                    _, out = await self.run(loop_probe, timeout=60)
                    reason = loop_reason(out)
                if reason:
                    # Ended here, the machine is in the state the time limit would have
                    # found it in, because the command was never going to return.
                    self.stalled = {"after_s": round(now - started), "reason": reason}
                    break
        await self.run(SESSION_ENV + f"timeout 15 grim {shlex.quote(posixpath.join(work, 'final.png'))}",
                       timeout=30)
        if timed_out:
            await self.halt_harness()
        return timed_out

    async def halt_harness(self):
        """Stop a harness that ran out of time, and leave its window on screen.

        The window stays open between turns so a watcher sees the last case. A harness
        that hit the time limit has not finished its turn, though: in run 89 a pi
        session on test2 kept calling tools for minutes after its case was recorded as
        a timeout, and shared the model's one slot with the next case on test1. Escape
        aborts the turn in pi and in opencode, which also closes the request to the
        model. SIGSTOP on everything in the terminal's session is the backstop, so
        nothing in it can start another request.
        """
        await self.run(
            SESSION_ENV + f"hyprctl dispatch 'hl.dsp.focus({{ window = \"class:^{HARNESS_APP_ID}$\" }})' "
            ">/dev/null 2>&1; sleep 0.3; wtype -k Escape; sleep 2; "
            f"fp=$(timeout 5 hyprctl -j clients | jq -r '.[]|select(.class==\"{HARNESS_APP_ID}\")|.pid' | head -1); "
            "[ -n \"$fp\" ] && for s in $(pgrep -P \"$fp\"); do pkill -STOP -s \"$s\"; done; true",
            timeout=40)

    # ------------------------------------------------------------- isolation

    def _baseline_tar(self):
        # Under the home directory, not REMOTE_ROOT: /tmp is tmpfs, and recover() has to
        # restore from this file after it reboots the VM.
        return f"/home/{self.user}/.cache/skillbench/baseline.tar"

    async def compositor_ok(self):
        """True when Hyprland answers. A frozen compositor still accepts ssh."""
        # `monitors`, not `version`: a frozen Hyprland still answers `version`, and in
        # run 63 that let a frozen test2 pass this check.
        rc, out = await self.run(
            SESSION_ENV + "timeout 8 hyprctl -j monitors >/dev/null 2>&1", timeout=25)
        return rc == 0

    async def recover(self, paths):
        """Bring back a VM whose compositor has frozen: restore its files, reboot, wait.

        An agent can write a config that freezes Hyprland on reload. In typed run 61 a
        monitors.lua that called hl.get_monitors() while loading did it, and the VM then
        failed every later case. File operations still work over ssh, so the restore
        paths go back to the baseline FIRST. Rebooting into the agent's config would
        freeze the next session at login.
        """
        await self.restore(paths)
        await self.run("sudo systemctl reboot", timeout=20)
        await asyncio.sleep(20)
        for _ in range(40):
            if await self.ready() and await self.compositor_ok():
                await asyncio.sleep(8)          # the shell and bar come up after the compositor
                return
            await asyncio.sleep(4)
        raise VMError(f"{self.name}: the compositor did not come back after a reboot")

    async def snapshot(self, paths):
        """Tar the declared paths once, as the state every case starts from."""
        if not paths:
            return
        listed = " ".join(shlex.quote(p) for p in paths)
        await self.check(
            f"mkdir -p {shlex.quote(REMOTE_ROOT)} "
            f"{shlex.quote(posixpath.dirname(self._baseline_tar()))} && cd $HOME && "
            # --ignore-failed-read: a bench may legitimately declare a path that does
            # not exist yet, and "the agent must create it" is a real assertion.
            f"tar --ignore-failed-read -cf {shlex.quote(self._baseline_tar())} {listed} 2>/dev/null || true",
            timeout=180)

    async def restore(self, paths):
        """Put the declared paths back exactly as snapshot() found them."""
        if not paths:
            return
        removals = " ".join(shlex.quote(p) for p in paths)
        # The baseline must be there BEFORE anything is removed. It lives under /tmp,
        # which is tmpfs, so a VM that rebooted mid-run has none. The old form removed
        # the paths and then ignored tar's failure, which would have deleted
        # ~/.config/hypr and the rest on every later case and restored nothing.
        tar = shlex.quote(self._baseline_tar())
        await self.check(
            f"test -s {tar} || {{ echo 'no baseline at {self._baseline_tar()}: was the VM rebooted?'; exit 3; }}; "
            # rm can lose a race with the Omarchy shell, which writes its state directory
            # while it runs: "rm: cannot remove '.local/state/omarchy': Directory not
            # empty" failed a case in run 61. The old form hid that error.
            f"cd $HOME && for i in 1 2 3; do rm -rf {removals} 2>/dev/null && break; sleep 1; done; "
            f"rm -rf {removals} && tar -xf {tar} -C $HOME",
            timeout=180)
        # Removing ~/.config/hypr, even for the instant before tar puts it back, makes
        # Hyprland reload a config that is not there. It then sits in "emergency mode"
        # with no binds registered and a red banner across the screen until something
        # reloads it again. Nobody saw this while cases ran headless. The agent's
        # machine was in that state for every case that restored .config/hypr.
        await self.run(SESSION_ENV + "timeout 10 hyprctl reload >/dev/null 2>&1; true", timeout=30)

    # ------------------------------------------------------------- skills

    async def deliver_skill(self, variant, files):
        """Materialise a skill bundle on the VM. -> remote directory, or None for 'none'.

        files is [(filename, text_or_bytes), ...] with frontmatter INTACT -- pi reads it.
        Executable scripts (leading '#!') receive mode 755. A bundle digest avoids
        re-sending large binary assets (such as upstream.db) on every case.
        """
        if not files:
            return None
        root = posixpath.join(REMOTE_ROOT, "skills", variant.replace(":", "_").replace("+", "_"))
        h = hashlib.sha256()
        for name, content in files:
            raw = content if isinstance(content, (bytes, bytearray)) else content.encode("utf-8")
            h.update(name.encode("utf-8") + b"\0" + raw + b"\0")
        digest = h.hexdigest()[:16]
        stamp = posixpath.join(root, ".bundle_sha")
        rc, existing = await self.run(f"cat {shlex.quote(stamp)} 2>/dev/null", timeout=20)
        if rc == 0 and existing.strip() == digest:
            return root
        await self.run(f"rm -rf {shlex.quote(root)}", timeout=30)
        for name, content in files:
            is_exec = (
                content.startswith(b"#!")
                if isinstance(content, (bytes, bytearray))
                else content.startswith("#!")
            )
            await self.put(posixpath.join(root, name), content, mode="755" if is_exec else None)
        await self.put(stamp, digest + "\n")
        return root


class Pool:
    """The set of VMs the agentic lane may use, handed out one case at a time."""

    def __init__(self, targets=None):
        raw = os.environ.get("SB_VMS", "")
        self.vms = [VM(n, h, agent=a, variant=v)
                    for n, h, a, v in _parse_targets(targets if targets is not None else raw)]
        self._free = None
        # VMs a case left unreachable. Held out of rotation rather than handed to the next
        # case, and reported so a run that lost machines says so instead of looking like a
        # model result. See drain().
        self.drained = []

    def __len__(self):
        return len(self.vms)

    @property
    def names(self):
        return [v.name for v in self.vms]

    def _queue(self):
        # Built lazily: a Queue binds to the running loop, and the Pool is constructed
        # at import time, before uvicorn's loop exists.
        if self._free is None:
            self._free = asyncio.Queue()
            for vm in self.vms:
                self._free.put_nowait(vm)
        return self._free

    async def acquire(self):
        if not self.vms:
            if self.drained:
                # Every machine died. Without this the queue is empty forever and the run
                # hangs, which is worse than stopping: it looks like slowness, not failure.
                raise VMError(
                    "every VM was drained after a case left it unreachable: "
                    + ", ".join(f"{v.name} ({v.host})" for v in self.drained)
                    + ". Reset them from a golden image and re-run.")
            raise VMError("no VMs configured; set SB_VMS (name=host,...)")
        return await self._queue().get()

    def release(self, vm):
        self._queue().put_nowait(vm)

    def drain(self, vm):
        """Remove a VM from rotation because a case left it unreachable.

        Run 29 is why this exists. An agent left test1 without a session or an IP, the
        `finally` handed it straight back to the pool, and the next ELEVEN cases failed on
        it with `No route to host`. Because the runner finishes one variant before the next,
        every one of those was `skill:omarchy`, so an infrastructure failure arrived looking
        exactly like a 5.5 point regression caused by the skill. Losing a machine must cost
        the cases that cannot run, never the ones that already did.
        """
        if vm in self.vms:
            self.vms.remove(vm)
        if vm not in self.drained:
            self.drained.append(vm)

    async def status(self):
        """-> [{name, host, ready, tmux}] for /readyz and the UI."""
        async def one(vm):
            ok = await vm.ready()
            tmux = False
            if ok:
                rc, _ = await vm.run(
                    f"tmux has-session -t {shlex.quote(TMUX_SESSION)}", timeout=20)
                tmux = rc == 0
            return {"name": vm.name, "host": vm.host, "ready": ok, "tmux": tmux}
        return list(await asyncio.gather(*(one(v) for v in self.vms)))


POOL = Pool()
