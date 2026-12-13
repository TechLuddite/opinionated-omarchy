"""Matrix runner: {task x model x variant x repeat}, in one of two lanes.

THE CHAT LANE prompts Ollama and grades the reply. It is the original bench and the one
the nexus1 baseline is comparable with.

THE AGENTIC LANE runs a real agent harness (`pi`) on a real Omarchy VM, lets it act on
the machine, and grades the machine afterwards. It answers the question the chat lane
structurally cannot: not "did the model name hyprctl" but "is the display configured".

Three things differ in the agentic lane and all three are deliberate:

  * CONCURRENCY IS THE VM POOL, not SB_CONCURRENCY. Two cases cannot share a machine
    when each one is allowed to edit that machine's files.
  * A CASE IS ISOLATED BY RESTORING DECLARED PATHS, not by rolling back the disk. See
    vm.py for why the container must not drive libvirt. The bench declares what to
    restore; anything it does not declare persists, and that is a real limit.
  * SKILLS ARE FILES, not a system prompt. pi loads a directory the way the real
    harness does, so a topic guide can matter here in a way it cannot in a prompt.

MODEL AFFINITY is not an optimisation here, it is required. Ollama on this box runs
with OLLAMA_MAX_LOADED_MODELS=1, so interleaving models would evict and reload weights
between every single case. The runner therefore finishes the whole suite on one model
before touching the next, and SB_CONCURRENCY is parallelism WITHIN the current model
(same weights already resident, so it is free).

There is no budget guard and no cost column. Everything runs against local Ollama, so
every case costs nothing; what the skill actually costs shows up as prompt tokens,
which is the number worth watching.
"""
import asyncio
import json
import os
import shlex
import time
from datetime import datetime

import httpx

from . import checks, db, spec, vm, vmchecks

OLLAMA_BASE = os.environ.get("OLLAMA_BASE", "http://host.docker.internal:11434")
# Where the CHAT lane posts. Defaults to Ollama so nothing changes for a local run; point
# it at an OpenAI-compatible gateway (https://opencode.ai/zen for Zen) to bench cloud
# models. The agentic lane is separate: it drives `pi` on a VM and is not affected.
# `or` rather than a get() default: compose interpolates an unset variable to the EMPTY
# STRING, and os.environ.get returns that empty string rather than falling back, which
# would post to a URL with no host.
CHAT_BASE = os.environ.get("SB_CHAT_BASE") or OLLAMA_BASE
# Bearer token for CHAT_BASE, when it needs one. Read from the environment only, never
# from a spec or an argument, so it cannot reach a bench file, the results database or
# the process table.
CHAT_API_KEY = os.environ.get("SB_CHAT_API_KEY", "")
CONCURRENCY = int(os.environ.get("SB_CONCURRENCY", "2"))
TIMEOUT = float(os.environ.get("SB_TIMEOUT", "300"))

# An agentic case is a whole agent session on a 4-vCPU VM talking to a local model. It
# is minutes, not seconds, and a hung one must not hold a VM for the rest of the run.
AGENT_TIMEOUT = float(os.environ.get("SB_AGENT_TIMEOUT", "600"))
# Where the typed lane keeps the screenshot it takes at the end of every case.
SHOTS_DIR = os.environ.get("SB_SHOTS", "/data/shots")
# The Ollama host as the VM sees it: the libvirt bridge, not host.docker.internal.
VM_OLLAMA_HOST = os.environ.get("SB_VM_OLLAMA_HOST", "192.168.122.1")

_running = {}   # run_id -> asyncio.Task
_stopping = set()


class RunError(RuntimeError):
    pass


async def list_models():
    """Chat-capable models on whatever the chat lane is pointed at.

    Two catalogues, because the two servers do not share one. Ollama answers /api/tags
    with tagged local names; a gateway answers the OpenAI-standard /v1/models. Embedding
    models are filtered out of the Ollama list: they are served by the same daemon and
    appear in /api/tags, but they cannot answer a bench task.

    A gateway catalogue is NOT an entitlement. Zen lists ids that return 500 on use and
    omits ids from OpenCode's own plan page, so use probe_zen.py to find what is actually
    reachable rather than trusting this list. See ZEN.md.
    """
    headers = {"Authorization": f"Bearer {CHAT_API_KEY}"} if CHAT_API_KEY else {}
    async with httpx.AsyncClient(timeout=15, headers=headers) as cl:
        if CHAT_BASE != OLLAMA_BASE:
            r = await cl.get(f"{CHAT_BASE}/v1/models")
            r.raise_for_status()
            return sorted(m["id"] for m in r.json().get("data", []))
        r = await cl.get(f"{OLLAMA_BASE}/api/tags")
        r.raise_for_status()
        names = (m["name"].replace(":latest", "") for m in r.json().get("models", []))
        return sorted(n for n in names if "embed" not in n.lower())


async def _resolve(model):
    """Ollama needs the tag; the UI shows the bare name, as the baseline data does.

    Ollama ONLY. A gateway model id is a plain string with no tag (`glm-5.2`,
    `deepseek-v4-flash`), and appending `:latest` to one produces a model that does not
    exist. The agentic lane still resolves against Ollama because `pi` runs on a VM
    talking to the local server, so this is keyed on the chat base rather than on a
    global switch.
    """
    if CHAT_BASE != OLLAMA_BASE:
        return model
    return model if ":" in model else f"{model}:latest"


async def _num_ctx(model):
    """The context window an Ollama tag was built with, or None if it sets none.

    The server default (OLLAMA_CONTEXT_LENGTH) applies when a tag carries no num_ctx, and
    that is not visible from here, so None leaves opencode on its own default.
    """
    try:
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.post(f"{OLLAMA_BASE}/api/show", json={"model": model})
            r.raise_for_status()
            for line in (r.json().get("parameters") or "").splitlines():
                key, _, value = line.partition(" ")
                if key == "num_ctx":
                    return int(value.strip())
    except (httpx.HTTPError, ValueError):
        pass
    return None


def _answer_of(data):
    """The model's answer, and where it was found.

    Reasoning models put their output in `message.reasoning` and leave `content` null or
    empty. Reading content alone records those as "said nothing" with status ok, which is
    a silent zero rather than a measurement, and it is not rare: of 18 reachable Zen
    models, 12 returned null or empty content on a short prompt. Confirmed on kimi-k3 and
    the whole MiniMax family.

    The source is recorded rather than hidden, because grading a reasoning trace is not
    the same as grading an answer. A trace may consider and reject the trap before
    settling on the right command, so a forbidden-string check can fire on a model that
    got it right. Anything comparing the two must be able to see which is which.
    """
    msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
    content = msg.get("content") or ""
    if content.strip():
        return content, "content"
    reasoning = msg.get("reasoning") or ""
    if reasoning.strip():
        return reasoning, "reasoning"
    return "", "empty"


def _status_of(exc):
    """A provider 5xx is a configuration problem, not a model result.

    Zen returns a bare 500 "Internal server error" for any model the account cannot
    reach, which is indistinguishable from a real outage: 38 of 59 models returned it
    during probing. Recording that as a normal case error would let an unconfigured
    model look exactly like one that failed the task. Filter `unavailable` out before
    scoring rather than reading it as a result.
    """
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500:
        return "unavailable"
    return "error"


async def _one_case(cl, run_id, task, model, variant, repeat_idx, sys_prompt, params):
    messages = []
    if sys_prompt:
        messages.append({"role": "system", "content": sys_prompt})
    messages.append({"role": "user", "content": task["prompt"]})
    # Generation parameters go TOP LEVEL. They used to sit in an Ollama-native `options`
    # object, which the OpenAI-compatible /v1 endpoint ignores. Measured on both servers:
    # `options.num_predict = 8` returned 80 completion tokens from Ollama and 172 from
    # Zen. So no chat-lane run has ever applied the temperature its spec asked for,
    # including the +29.3 pt baseline; every one used the server default. Both arms of a
    # paired run were equally affected, so past comparisons stand, but a run made after
    # this change is not comparable to one made before it.
    body = {"model": await _resolve(model), "messages": messages, "stream": False,
            "temperature": params.get("temperature", 0.2)}
    # max_tokens is sent ONLY when a spec asks for one. The old nominal 512 was never in
    # force, so emitting it here would impose a brand new cap while looking like a
    # portability fix. The right value is an open question rather than an oversight:
    # several models spend 500+ tokens reasoning before producing any content, and under
    # a request-metered plan a truncated answer costs a whole request and returns nothing.
    if params.get("max_tokens"):
        body["max_tokens"] = params["max_tokens"]

    t0 = time.monotonic()
    try:
        r = await cl.post(f"{CHAT_BASE}/v1/chat/completions", json=body)
        r.raise_for_status()
        data = r.json()
        out, source = _answer_of(data)
        usage = data.get("usage") or {}
        case_id = db.record_case(
            run_id, task["id"], model, variant, repeat_idx, "ok", body, output=out,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            latency_s=round(time.monotonic() - t0, 3), output_source=source)
        if case_id:
            db.record_grades(case_id, checks.run_checks(out, task))
    except Exception as e:                              # a dead model is data, not a crash
        db.record_case(run_id, task["id"], model, variant, repeat_idx, _status_of(e), body,
                       error=f"{type(e).__name__}: {e}"[:500],
                       latency_s=round(time.monotonic() - t0, 3))


# ------------------------------------------------------------------ agentic lane

def _opencode_command(model, skill_dir, prompt_path, variant, num_ctx=None):
    """The opencode invocation for one case.

    SKILLS ARE CONTROLLED IN THE REAL HOME, not by relocating HOME. opencode discovers
    from `$HOME/.agents/skills`, and Omarchy symlinks `omarchy` and `diagnose-crash` there
    on every install, so a bare arm would silently carry the skill it is the control for.

    The obvious fix, pointing HOME at a scratch directory, was tried and is WRONG: these
    tasks edit `~/.config/hypr/...`, so an empty HOME means the agent finds no config,
    writes its edits somewhere the post assertions do not look, and both arms score the
    do-nothing floor for reasons that have nothing to do with the skill. Run 39 did exactly
    that, and it read as "the model cannot do the task".

    So the real HOME is kept and only `~/.agents/skills` is rewritten, fresh every case. A
    case owns its VM, so there is no race, and rewriting rather than restoring means the
    state is deterministic regardless of what the previous case left behind.
    """
    # opencode auto-rejects any tool call touching a path OUTSIDE its working directory:
    # `permission requested: external_directory (...); auto-rejecting`, because `run` is
    # non-interactive and the default is `external_directory: {"*": "ask"}`. --dir "$HOME"
    # is not enough on its own; these tasks read /usr/share/omarchy and write under /tmp.
    #
    # This is NOT a nicety. It silently terminated the agent loop in runs 43, 45 and 46:
    # 32/40 cases on rebind-packaged-default and 20/20 on theme-overlay-not-packaged hit a
    # rejection, and every conclusion drawn from those runs was an artefact of it. The
    # rejection surfaces as reason "tool-calls" with no error on the case, which is
    # indistinguishable from a model that simply stopped.
    #
    # autoupdate stays false so opencode cannot change version mid-run.
    cfg = {"autoupdate": False, "permission": {"external_directory": {"*": "allow"}}}
    if model.startswith("ollama/"):
        # A local model needs a provider opencode does not ship: the host's Ollama across
        # the VM bridge, OpenAI-compatible. limit.context is opencode's view of the window
        # and must match the num_ctx the Ollama tag was built with, or opencode compacts
        # too late and the server silently truncates the prompt instead.
        name = model.split("/", 1)[1]
        entry = {"name": name}
        if num_ctx:
            entry["limit"] = {"context": num_ctx, "output": 8192}
        cfg["provider"] = {"ollama": {
            "npm": "@ai-sdk/openai-compatible", "name": "Ollama",
            "options": {"baseURL": f"http://{VM_OLLAMA_HOST}:11434/v1"},
            "models": {name: entry}}}
    cfg = json.dumps(cfg, separators=(",", ":"))
    # SIGUSR2 is ignored because Omarchy sends it to opencode on purpose:
    # omarchy-theme-set calls omarchy-restart-opencode, which runs `killall -SIGUSR2
    # opencode` so an interactive session reloads its theme. `opencode run` installs no
    # handler, so the signal KILLS the agent under test the moment it applies a theme
    # (exit 140, run 47). An ignored signal survives exec, and that is enough.
    parts = [
        "trap '' USR2",
        "mkdir -p ~/.config/opencode",
        f"printf %s {shlex.quote(cfg)} > ~/.config/opencode/opencode.json",
        "rm -rf ~/.agents/skills",
        "mkdir -p ~/.agents/skills",
    ]
    if skill_dir:
        # Named for the skill rather than the variant, because the name is what the model
        # sees and refers to. A multi-skill variant lands as one bundle under one name,
        # which is a known limitation of deliver_skill flattening them.
        name = variant.split(":", 1)[-1].split("+", 1)[0].replace("-full", "") or "skill"
        parts.append(f"ln -sfn {shlex.quote(skill_dir)} "
                     f"~/.agents/skills/{shlex.quote(name)}")
    # --format json is what pi never gave us: turns, tokens, tool calls and cost per case.
    # The agentic lane recorded a 16-character transcript and no token accounting from run
    # 18 until now; see JOURNAL.md.
    # $HOME as the working directory is REQUIRED, not tidiness. opencode asks permission
    # for any write OUTSIDE its working directory, and `run` is non-interactive so there is
    # nobody to approve: the tool call comes back "The user rejected permission to use this
    # specific tool call" and the agent carries on as if it had simply chosen not to edit.
    # Every case in runs 39-41 floored that way, on two different models, while READING
    # the right files. These tasks edit ~/.config/..., so $HOME is the working directory
    # that makes them possible.
    #
    # opencode 2.0 (arrived with Omarchy 4.0.5) REMOVED `--dir`: `run` exits 1 with
    # "Unrecognized flag: --dir", which floored every case of run 50 in under 3 seconds.
    # The working directory is now the process's own, hence the `cd`. --standalone runs a
    # private server per case instead of attaching to 2.0's shared background service,
    # which would outlive the case and could carry one arm's config or skills into the
    # next.
    parts.append(f"cd \"$HOME\" && opencode run --standalone --format json "
                 f"-m {shlex.quote(model)} -- \"$(cat {shlex.quote(prompt_path)})\"")
    return " && ".join(parts)


def _pi_command(model, skill_dir, prompt_path, params):
    """The pi invocation for one case.

    --print          non-interactive: run the prompt and exit.
    --no-session     no session file, so a case cannot inherit an earlier one's memory.
    --skill <dir>    the real bundle-loading path, frontmatter and all.
    @<file>          the prompt is passed as a FILE, never on the command line: bench
                     prompts contain quotes, newlines and $, and argv is where a spec
                     silently becomes a different spec.
    """
    argv = ["pi", "--print", "--no-session", "--provider", "ollama",
            "--model", shlex.quote(model),
            "--thinking", shlex.quote(str(params.get("thinking", "off")))]
    if skill_dir:
        argv += ["--skill", shlex.quote(skill_dir)]
    else:
        # Without this pi would discover any skill already installed on the VM, and the
        # 'none' variant would silently stop being a control.
        argv += ["--no-skills"]
    argv += ["--", f"@{shlex.quote(prompt_path)}"]
    return " ".join(argv)


async def _one_agentic_case(pool, run_id, bench, task, model, variant, repeat_idx,
                            skill_files, params):
    """Reset a VM, run an agent on it, then grade the transcript AND the machine."""
    window = f"{task['id']}-{repeat_idx}"
    restore_paths = ((bench.get("defaults") or {}).get("vm") or {}).get("restore") or []
    request = {"lane": "agentic", "model": model, "variant": variant,
               "task": task["id"], "prompt": task["prompt"]}
    # Start the clock AFTER the VM is in hand. Concurrency here is the VM pool, so a case
    # launched 12th waits for a machine, and timing from before `acquire()` folds that queue
    # into `latency_s` -- which then reads as "this variant was slower" purely because it ran
    # second. Runs up to and including 24 carry the old semantics; do not compare their
    # agentic latencies against later ones, or use them as a cost figure at all.
    queued_at = time.monotonic()
    machine = await pool.acquire()
    t0 = time.monotonic()
    try:
        request["vm"] = machine.name
        request["queue_wait_s"] = round(t0 - queued_at, 3)

        # 1. Put the machine back to the state every case starts from, then apply this
        #    task's seed -- the breakage the agent is being asked to fix.
        await machine.restore(restore_paths)
        seed = task.get("seed")
        if seed:
            await machine.put(f"{vm.REMOTE_ROOT}/{window}/seed.sh",
                              "#!/usr/bin/env bash\nset -euo pipefail\n" + seed, mode="755")
            rc, out = await machine.run(f"bash {vm.REMOTE_ROOT}/{window}/seed.sh", timeout=180)
            if rc != 0:
                # A seed that did not apply means the case never posed its question. That
                # is an error, not a zero score: scoring it would poison the average with
                # a case the agent never actually faced.
                raise vm.VMError(f"seed failed (exit {rc}): {out.strip()[:300]}")

        # 2. Deliver the skill bundle and the prompt, then run the agent in a tmux
        #    window so the VM's console mirrors it live.
        skill_dir = await machine.deliver_skill(variant, skill_files)
        prompt_path = f"{vm.REMOTE_ROOT}/{window}/prompt.txt"
        await machine.put(prompt_path, task["prompt"])
        # The UI carries bare names ('qwen2.5') because the baseline data does; pi needs
        # the tag its models.json declares, and `--model` is a fuzzy pattern there, so a
        # bare name could match a different model entirely ('qwen2.5' -> qwen2.5-coder).
        agent = (params or {}).get("agent", "pi")
        if agent == "opencode":
            # NOT _resolve()d: that appends Ollama's `:latest`, while an opencode id is
            # `provider/name` with no tag. `opencode-go/...` is subscription-covered and
            # `opencode/...` bills pay-as-you-go. See skillbench/ZEN.md.
            num_ctx = (await _num_ctx(model.split("/", 1)[1])
                       if model.startswith("ollama/") else None)
            command = _opencode_command(model, skill_dir, prompt_path, variant, num_ctx)
        else:
            command = _pi_command(await _resolve(model), skill_dir, prompt_path, params)
        rc, output, timed_out = await machine.run_in_tmux(
            window, command, timeout=params.get("agent_timeout") or AGENT_TIMEOUT)

        # 3. Grade the machine even when the agent errored or timed out. A run that
        #    fixed the display and then crashed still fixed the display, and recording
        #    that is more honest than throwing the case away.
        post = await vmchecks.run_post(machine, task)

        status = "ok" if rc == 0 and not timed_out else "error"
        error = None
        if timed_out:
            error = f"agent exceeded {params.get('agent_timeout') or AGENT_TIMEOUT:.0f}s"
        elif rc != 0:
            error = f"{agent} exited {rc}"

        case_id = db.record_case(
            run_id, task["id"], model, variant, repeat_idx, status, request,
            output=output, error=error, latency_s=round(time.monotonic() - t0, 3))
        if case_id:
            grades = checks.run_checks(output or "", task)
            db.record_grades(case_id, grades, post_grades=post)
    except Exception as e:
        db.record_case(run_id, task["id"], model, variant, repeat_idx, "error", request,
                       error=f"{type(e).__name__}: {e}"[:500],
                       latency_s=round(time.monotonic() - t0, 3))
    finally:
        # Only hand back a machine that is still answering. A case can leave its VM
        # unreachable -- rebooted, networking broken, session gone -- and releasing it blind
        # feeds every subsequent case to a dead host.
        if await machine.ready():
            pool.release(machine)
        else:
            # Do NOT record a case here: this runs on the success path too, and the case
            # that just scored already has its row. The loss is reported on the RUN, below,
            # because a run that quietly finished on half its machines is the thing that
            # produced a fake 5.5 point regression in run 29.
            pool.drain(machine)


# ------------------------------------------------------------------ typed lane
#
# params.input == "typed" runs a bench the way a person would: each VM is pinned to one
# harness and one skill variant (SB_VMS, `name=host:agent:variant`), the prompt is typed
# into that harness's interactive TUI on the VM's desktop, and the VMs take turns. It
# applies to every bench, chat and agentic alike, because a bench is a list of prompts
# plus checks and nothing about typing a prompt depends on the lane.
#
# THE LOOP ORDER IS THE POINT. Model outermost, then task, then repeat, then VM. Ollama
# holds one model (OLLAMA_MAX_LOADED_MODELS=1) and serves one request at a time, so one
# case runs at a time and a model is loaded once for the whole suite. Running the VMs
# concurrently was tried by hand on 2026-11-30: the four agents interleaved on the one
# model, each lost its prompt cache to the others, and a case took nearly nine minutes.
#
# THE MODEL COLUMN CARRIES THE HARNESS. A case is recorded as `<tag>@<agent>`, so the
# existing cell key (task, model, variant, repeat) stays unique and every consumer that
# groups by model and compares variants, the UI, the export and lift_test.py, reports
# lift per model per harness with no change.

def _parse_openai_models(raw):
    """'inkling-2-mini-64k=8081:65536' -> {'inkling-2-mini-64k': (8081, 65536)}"""
    out = {}
    for chunk in (raw or "").split(","):
        name, _, rest = chunk.strip().partition("=")
        port, _, ctx = rest.partition(":")
        if name and port.isdigit():
            out[name] = (int(port), int(ctx) if ctx.isdigit() else None)
    return out


# Models served by an OpenAI-compatible server on the host that is NOT Ollama, as
# name=port:context. Inkling 2 Mini is the first: Ollama's runner for it failed on this
# machine, so it runs under llama.cpp's llama-server on its own port. The 3090 holds one
# model, so whoever launches a run must stop one server before starting the other. The
# container cannot do that, which is why it is the launcher's job and not the runner's.
OPENAI_MODELS = _parse_openai_models(os.environ.get("SB_OPENAI_MODELS", ""))


def _endpoint(model, host, port_override=None):
    """-> (provider_name, base_url, context) for the server that holds this model."""
    host = host or VM_OLLAMA_HOST
    if model in OPENAI_MODELS:
        port, ctx = OPENAI_MODELS[model]
        if port_override is not None:
            port = port_override
        return "hostllm", f"http://{host}:{port}/v1", ctx
    return "ollama", f"http://{host}:11434/v1", None


# Where Omarchy keeps the skills it ships, and a one-line fingerprint of them.
STOCK_SKILLS = "/usr/share/omarchy/default/agents/skills"
STOCK_FINGERPRINT = (
    f"cd {STOCK_SKILLS} && echo \"$(pacman -Q omarchy | cut -d' ' -f2) "
    "$(ls | tr '\\n' ',') $(find . -type f | sort | xargs sha256sum | sha256sum | cut -c1-16)\"")


# Delivered to the VM before each typed pi case and loaded with --extension.
PI_STATS_NAME = "bench-stats.ts"
PI_STATS_SOURCE = os.path.join(os.path.dirname(__file__), "pi_bench_stats.ts")


# An arm that is not `stock` must not be able to read the skills the release installed.
# `--no-skills` only stops the harness loading them: in run 105 the no-skills arm found
# the app skill on disk with `cat` and followed it. An empty tmpfs over the directory
# makes it read as a release that ships no skills. It is a mount, so a reboot clears it,
# and the case removes it again when it ends. An agent with sudo can still unmount it,
# and a case that does shows that in its transcript.
HIDE_STOCK = (f"mountpoint -q {STOCK_SKILLS} || "
              f"sudo mount -t tmpfs -o size=64k,mode=755 bench-hidden {STOCK_SKILLS}")
SHOW_STOCK = f"if mountpoint -q {STOCK_SKILLS}; then sudo umount -l {STOCK_SKILLS}; fi"


def _typed_pi(model, skill_dir, work, ollama_host=None, stock=False, port_override=None):
    """-> (prepare, launch, done_probe, transcript_cmd) for an interactive pi."""
    tag = shlex.quote(model)
    models_json = "~/.pi/agent/models.json"
    # pi only offers a model its models.json declares. Idempotent, so a VM provisioned
    # before a tag existed still gets it.
    prov, url, _ = _endpoint(model, ollama_host, port_override=port_override)
    base = shlex.quote(url)
    # The provider entry is created when it is missing, with the same compat flags the
    # provisioned Ollama entry carries. llama-server rejects the same things Ollama does.
    prepare = (
        f"jq --arg m {tag} --arg b {base} --arg p {prov} '"
        '.providers[$p] = ((.providers[$p] // {api: "openai-completions", apiKey: "none", '
        'compat: {supportsDeveloperRole: false, supportsReasoningEffort: false}, models: []}) '
        '| .baseUrl = $b | if any(.models[]; .id == $m) then . else .models += [{id: $m}] end)'
        f"' {models_json} > {models_json}.tmp "
        f"&& mv {models_json}.tmp {models_json} && rm -rf {shlex.quote(work)}/session")
    # --no-skills on BOTH arms: Omarchy links its own skills into ~/.pi/agent/skills, so
    # discovery would hand the bare arm the skill and hand the skill arm two copies. The
    # skill arm then loads exactly the pinned bundle with --skill.
    # --offline stops pi's startup network work, which includes updating itself. The
    # VMs' pi went from 1.5.1 to 1.7.0 during the first day of typed runs.
    argv = ["pi", "--offline", "--provider", prov, "--model", tag, "--thinking", "off",
            "--session-dir", shlex.quote(f"{work}/session"),
            # The footer extension: elapsed time, turns, tool calls and errors in pi's
            # bottom row. It reads events and draws, and adds nothing to the context.
            "--extension", shlex.quote(f"{work}/{PI_STATS_NAME}")]
    if stock:
        pass            # discovery on: pi loads what Omarchy linked into ~/.pi/agent/skills
    else:
        argv += ["--no-skills"]
        if skill_dir:
            argv += ["--skill", shlex.quote(skill_dir)]
    launch = 'cd "$HOME" && ' + " ".join(argv)
    session = f"$(find {shlex.quote(work)}/session -name '*.jsonl' 2>/dev/null | head -1)"
    done = (f'f="{session}"; [ -n "$f" ] && tail -n 1 "$f" | jq -e \'.type == "message" '
            f'and .message.role == "assistant" and .message.stopReason != "toolUse"\' >/dev/null')
    return prepare, launch, done, f'cat "{session}"'


def _pi_loop_probe(work):
    """-> a command printing two lines about the tool calls ending pi's record.

    "<count> <call>" for the run of identical calls at the end, then
    "window <calls> <distinct>" for the last LOOP_WINDOW calls, then those calls
    themselves, one "call <json>" line each. See vm.loop_reason.
    """
    window = vm.LOOP_WINDOW
    session = f"$(find {shlex.quote(work)}/session -name '*.jsonl' 2>/dev/null | head -1)"
    calls = ('jq -c \'select(.type == "message" and .message.role == "assistant") '
             '| .message.content[]? | select(.type == "toolCall") | [.name, .arguments]\' "$f"')
    return (f'f="{session}"; [ -n "$f" ] && {{ {calls} | tail -n {max(60, window)} | tac '
            "| awk 'NR == 1 {last = $0} $0 != last {broke = 1} !broke {n++} "
            f"NR <= {window} {{w++; if (!($0 in seen)) {{seen[$0] = 1; d++}}}} "
            "END {print n + 0, last; print \"window\", w + 0, d + 0}'; "
            f"{calls} | tail -n {window} | sed 's/^/call /'; }}")


def _typed_opencode(model, skill_dir, work, variant, num_ctx, ollama_host=None, stock=False, port_override=None):
    """-> (prepare, launch, done_probe, transcript_cmd) for an interactive opencode."""
    entry = {"name": model}
    if num_ctx:
        entry["limit"] = {"context": num_ctx, "output": 8192}
    prov, url, _ = _endpoint(model, ollama_host, port_override=port_override)
    cfg = json.dumps({
        "autoupdate": False, "model": f"{prov}/{model}",
        "permission": {"external_directory": {"*": "allow"}},
        "provider": {prov: {
            "npm": "@ai-sdk/openai-compatible", "name": prov,
            "options": {"baseURL": url},
            "models": {model: entry}}}}, separators=(",", ":"))
    newest = ("opencode session list --standalone --format json -n 1 2>/dev/null"
              " | jq -r '.[0].id // empty'")
    parts = [
        "mkdir -p ~/.config/opencode",
        f"printf %s {shlex.quote(cfg)} > ~/.config/opencode/opencode.json",
        # Both directories, where the headless command clears only the first: on
        # Omarchy 4.5 the installed skills are also linked into ~/.claude/skills.
        "rm -rf ~/.agents/skills ~/.claude/skills",
        "mkdir -p ~/.agents/skills ~/.claude/skills",
    ]
    if stock:
        # Put back the links Omarchy's own install makes, for every skill it ships.
        parts.append(f"for d in {STOCK_SKILLS}/*/; do n=$(basename \"$d\"); "
                     "ln -sfn \"${d%/}\" ~/.agents/skills/$n; "
                     "ln -sfn \"${d%/}\" ~/.claude/skills/$n; done")
    elif skill_dir:
        name = variant.split(":", 1)[-1].split("+", 1)[0].replace("-full", "") or "skill"
        parts.append(f"ln -sfn {shlex.quote(skill_dir)} ~/.agents/skills/{shlex.quote(name)}")
    # opencode's session store is removed, so the TUI opens with no earlier case as a
    # tab. `opencode session delete` in a loop was tried first and left sessions behind.
    # Nothing else of ours lives in that database: the provider is in opencode.json.
    parts.append("rm -f ~/.local/share/opencode/opencode.db*")
    # The session this case creates is found by being newer than the newest one before it.
    parts.append(f'cd "$HOME" && {newest} > {shlex.quote(work)}/before')
    prepare = " && ".join(parts)
    # USR2 is ignored for the reason _opencode_command gives.
    launch = "trap '' USR2\ncd \"$HOME\" && opencode --standalone"
    ident = (f'cd "$HOME"; id="$({newest})"; [ -n "$id" ] && '
             f'[ "$id" != "$(cat {shlex.quote(work)}/before)" ]')
    done = (f"{ident} && opencode session export \"$id\" --standalone 2>/dev/null"
            " | jq -e '.messages[-1].type == \"idle\"' >/dev/null")
    transcript = f'{ident} && opencode session export "$id" --standalone 2>/dev/null'
    return prepare, launch, done, transcript


def _texts(node):
    """Every string stored under a `text` key, in document order."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "text" and isinstance(v, str):
                yield v
            else:
                yield from _texts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _texts(v)


def _parse_typed_transcript(agent, raw):
    """-> (assistant_text, prompt_tokens, completion_tokens, user_text, failure) from a session record.

    `failure` is the harness's own error for a turn that ended in one, or None. pi records
    a model server it could not reach as an assistant message with stopReason "error",
    which is a finished turn to the done probe. Run 78 recorded three such cases as "ok"
    with empty output while the model server was down.

    The text is what the agent SAID, joined across turns, so the chat lane's prose checks
    grade the same thing they grade from a headless run. Tool calls and tool output are
    left out on purpose. Token counts are None when the record has none.
    """
    said, asked, tin, tout, failure = [], [], 0, 0, None
    try:
        if agent == "opencode":
            doc = json.loads(raw)
            for m in doc.get("messages") or []:
                if m.get("type") == "assistant":
                    # Only `text` parts. An assistant message also carries `reasoning`
                    # and `tool` parts, and tool parts hold command output under their
                    # own `text` keys: run 58 recorded 125,813 characters of "speech"
                    # for a case whose spoken text was under 5,000.
                    said.extend(part["text"] for part in m.get("content") or []
                                if isinstance(part, dict) and part.get("type") == "text"
                                and (part.get("text") or "").strip())
                elif m.get("type") == "user":
                    asked.extend(_texts(m))
            tok = (doc.get("info") or {}).get("tokens") or {}
            tin = (tok.get("input") or 0) + ((tok.get("cache") or {}).get("read") or 0)
            tout = tok.get("output") or 0
        else:
            for line in raw.splitlines():
                if not line.strip():
                    continue
                msg = (json.loads(line).get("message") or {})
                if msg.get("role") == "user":
                    c = msg.get("content")
                    asked.extend([c] if isinstance(c, str) else _texts(c))
                if msg.get("role") != "assistant":
                    continue
                # Only the LAST assistant message decides. pi retries a failed request and
                # records each failure as its own message, so an error it recovered from
                # is followed by more turns. Runs 92 to 94 recorded three finished cases
                # as errors because one request in the middle had failed.
                failure = None
                if msg.get("stopReason") == "error":
                    failure = str(msg.get("errorMessage") or msg.get("error") or "the harness reported an error")[:200]
                for part in msg.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "text" and part.get("text", "").strip():
                        said.append(part["text"])
                u = msg.get("usage") or {}
                tin += (u.get("input") or 0) + (u.get("cacheRead") or 0)
                tout += u.get("output") or 0
    except (ValueError, AttributeError):
        return raw, None, None, None, None    # unparseable: keep the raw record as the output
    return "\n\n".join(said), tin or None, tout or None, " ".join(asked), failure


def _stamp(text):
    """An ISO timestamp from a session record as seconds, or None."""
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _typed_stats(agent, raw):
    """What a pi session record measured about one case, as flat numbers, or {}.

    Until 2026-12-06 a typed case kept two numbers from this record, and the first of them,
    prompt_tokens, adds fresh input to cache reads over every request, so it could not say
    how much the model actually read anew. These are the parts:

      requests        model requests the harness made, one per assistant message
      tool_calls      tool calls the model issued, and tool_errors the ones that failed
      tools           calls per tool name
      input_fresh     input tokens the server had to read, summed over requests
      input_cached    input tokens served from the prompt cache, summed over requests
      output          output tokens, reasoning included, and `reasoning` that part alone
      context_peak    the largest total of one request, which is how full the window got
      model_s         time inside model requests, by the harness's own durationMs
      tool_s          time inside tool calls, by the same field
      turn_s          from the user's message to the last record: the agent's turn alone,
                      where latency_s on the case also holds the reset, the seed, the typing
                      and the grading

    A case the runner ended has the numbers up to that moment. opencode's record has a
    different shape and is not read here, so an opencode case gets {}.
    """
    if agent != "pi":
        return {}
    n = {"requests": 0, "tool_calls": 0, "tool_errors": 0, "input_fresh": 0, "input_cached": 0,
         "output": 0, "reasoning": 0, "context_peak": 0}
    tools, model_ms, tool_ms, start, last, seen = {}, 0, 0, None, None, False
    for line in raw.splitlines():
        try:
            rec = json.loads(line)
            msg = rec.get("message") or {}
            role = msg.get("role")
        except (ValueError, AttributeError):
            continue
        when = _stamp(rec.get("timestamp"))
        if when is not None:
            last = when
            if role == "user" and start is None:
                start = when
        if role == "assistant":
            seen = True
            n["requests"] += 1
            u = msg.get("usage") or {}
            n["input_fresh"] += u.get("input") or 0
            n["input_cached"] += u.get("cacheRead") or 0
            n["output"] += u.get("output") or 0
            n["reasoning"] += u.get("reasoning") or 0
            n["context_peak"] = max(n["context_peak"], u.get("totalTokens") or 0)
            model_ms += msg.get("durationMs") or 0
            for part in msg.get("content") or []:
                if isinstance(part, dict) and part.get("type") == "toolCall":
                    n["tool_calls"] += 1
        elif role == "toolResult":
            name = str(msg.get("toolName") or "?")
            tools[name] = tools.get(name, 0) + 1
            n["tool_errors"] += 1 if msg.get("isError") else 0
            tool_ms += msg.get("durationMs") or 0
    if not seen:
        return {}
    n.update(tools=tools, model_s=round(model_ms / 1000, 3), tool_s=round(tool_ms / 1000, 3))
    if start is not None and last is not None:
        n["turn_s"] = round(last - start, 3)
    return n


async def _one_typed_case(machine, run_id, bench, task, model, repeat_idx, skill_files, params,
                          variant=None, gate=None):
    """One case on one VM: reset, seed, type the prompt into the harness, grade."""
    agent, variant = machine.agent, variant or machine.variant
    label = f"{model}@{agent}"
    window = f"{task['id']}-{repeat_idx}"
    work = f"{vm.REMOTE_ROOT}/{window}"
    restore_paths = ((bench.get("defaults") or {}).get("vm") or {}).get("restore") or []
    request = {"lane": bench.get("lane") or "chat", "input": "typed", "agent": agent,
               "model": model, "variant": variant, "task": task["id"],
               "prompt": task["prompt"], "vm": machine.name}
    t0 = time.monotonic()
    try:
        if not await machine.compositor_ok():
            # The previous case on this VM froze Hyprland. Recover it here, so one bad
            # config costs one case and not the rest of the run.
            await machine.recover(restore_paths)
            request["recovered"] = True
        if restore_paths:
            await machine.restore(restore_paths)
        seed = task.get("seed")
        if seed:
            await machine.put(f"{work}/seed.sh",
                              "#!/usr/bin/env bash\nset -euo pipefail\n" + seed, mode="755")
            rc, out = await machine.run(f"bash {work}/seed.sh", timeout=180)
            if rc != 0:
                raise vm.VMError(f"seed failed (exit {rc}): {out.strip()[:300]}")

        skill_dir = await machine.deliver_skill(variant, skill_files)
        stock = variant == spec.STOCK
        await machine.check(SHOW_STOCK, timeout=30)
        if stock:
            _, fp = await machine.run(STOCK_FINGERPRINT, timeout=60)
            request["stock_skills"] = fp.strip()[:200]
        else:
            await machine.check(HIDE_STOCK, timeout=30)
            request["stock_skills_hidden"] = True
        await machine.run(f"mkdir -p {shlex.quote(work)}", timeout=30)
        if agent == "opencode":
            ctx = _endpoint(model, None, port_override=getattr(machine, "openai_port", None))[2] or await _num_ctx(model)
            prepare, launch, done, transcript = _typed_opencode(
                model, skill_dir, work, variant, ctx, machine.ollama_host, stock,
                port_override=getattr(machine, "openai_port", None))
        elif agent == "pi":
            prepare, launch, done, transcript = _typed_pi(
                model, skill_dir, work, machine.ollama_host, stock,
                port_override=getattr(machine, "openai_port", None))
            with open(PI_STATS_SOURCE, encoding="utf-8") as fh:
                await machine.put(f"{work}/{PI_STATS_NAME}", fh.read())
            request["pi_extension"] = "bench-stats"
        else:
            raise vm.VMError(f"{machine.name}: no typed driver for agent {agent!r}")
        await machine.check(prepare, timeout=90)
        # mise can move a harness to a new release between cases, so each case says
        # which one it ran.
        _, ver = await machine.run(f"{agent} --version 2>&1 | head -1", timeout=30)
        request["agent_version"] = ver.strip()[:60]

        limit = params.get("agent_timeout") or AGENT_TIMEOUT
        loop = _pi_loop_probe(work) if agent == "pi" else None
        timed_out = await machine.run_typed(window, launch, task["prompt"], done, timeout=limit,
                                            loop_probe=loop, **({"gate": gate} if gate else {}))
        _, raw = await machine.run(transcript, timeout=90)
        shot = os.path.join(SHOTS_DIR, f"run{run_id}",
                            f"{machine.name}-{window}.png")
        if await machine.fetch(f"{work}/final.png", shot):
            request["screenshot"] = shot
        # The minute-by-minute frames, kept as one archive beside the final screenshot.
        frames = shot[:-4] + "-watch.tar"
        await machine.run(f"tar -C {shlex.quote(work)} -cf {shlex.quote(work)}/watch.tar watch "
                          "2>/dev/null", timeout=60)
        if await machine.fetch(f"{work}/watch.tar", frames):
            request["watch_frames"] = frames
        stalled = getattr(machine, "stalled", None)
        if stalled:
            request["stalled"] = stalled
        # "restarted" or "dead" when the desktop shell was not answering as this case began.
        shell_state = getattr(machine, "shell_state", "up")
        if shell_state != "up":
            request["desktop_shell"] = shell_state
        # The window stays open. run_typed() closes it when this VM's next case starts,
        # so between turns each VM shows its last case and not an empty desktop.

        output, tin, tout, asked, failure = _parse_typed_transcript(agent, raw or "")
        stats = _typed_stats(agent, raw or "")
        if stats:
            request["stats"] = stats
        # Unmount the tmpfs over /usr/share/omarchy/default/agents/skills before post assertions,
        # because omarchy-settings owns those files and `pacman -Qkk omarchy-settings` would fail on our own hide mount.
        await machine.run(SHOW_STOCK, timeout=30)
        post = await vmchecks.run_post(machine, task) if task.get("post") else []
        # The harness's own record of the user's message is the proof of what was typed.
        # A prompt that arrived altered is a different question, so the case is an
        # error and not a score.
        error = f"agent exceeded {limit:.0f}s" if timed_out else None
        if stalled:
            error = f"agent stalled, ended after {stalled['after_s']}s: {stalled['reason']}"[:500]
        if failure:
            error = f"{agent} ended the turn with an error: {failure}"
        if asked is not None and " ".join(asked.split()) != " ".join(task["prompt"].split()):
            error = ("the typed prompt did not arrive intact; the harness recorded: "
                     + " ".join(asked.split())[:200])
        case_id = db.record_case(
            run_id, task["id"], label, variant, repeat_idx,
            "error" if error else "ok", request, output=output,
            error=error,
            prompt_tokens=tin, completion_tokens=tout,
            latency_s=round(time.monotonic() - t0, 3), output_source="typed")
        if case_id:
            db.record_grades(case_id, checks.run_checks(output or "", task), post_grades=post)
    except Exception as e:
        db.record_case(run_id, task["id"], label, variant, repeat_idx, "error", request,
                       error=f"{type(e).__name__}: {e}"[:500],
                       latency_s=round(time.monotonic() - t0, 3))
    finally:
        if gate:
            gate.leave(machine.name)    # no effect once it has arrived; frees the others if it never did
        try:
            await machine.run(SHOW_STOCK, timeout=30)
        except Exception:
            pass  # the next case's own SHOW_STOCK is checked and reports it


def _typed_pool():
    """The VMs that carry an arm, or a RunError naming what is missing."""
    armed = [m for m in vm.POOL.vms if m.agent and m.variant]
    if not armed:
        raise RunError("a typed run needs VMs with arms; write SB_VMS entries as"
                       " name=host:agent:variant, for example test1=192.168.122.177:pi:none")
    return armed


# Tasks a typed run leaves out, by id. A typed run is watched, and a task whose purpose
# is to lock or blank the screen works against that: it leaves a VM dark while it waits
# its turn. The task stays in its bench for headless runs, so its spec and sha are
# unchanged. Skipped tasks are simply absent from the run's cases.
TYPED_SKIP_TASKS = {t.strip() for t in os.environ.get("SB_TYPED_SKIP_TASKS", "").split(",") if t.strip()}


async def _execute_typed(run_id, bench, models, repeats, params, resume):
    machines = _typed_pool()
    done = db.existing_cells(run_id) if resume else set()
    restore_paths = ((bench.get("defaults") or {}).get("vm") or {}).get("restore") or []
    for machine in machines:
        if not await machine.ready():
            raise RunError(f"VM {machine.name} ({machine.host}) is not reachable over ssh")
        if restore_paths:
            await machine.snapshot(restore_paths)
    files = {v: spec.skill_files_for(v)[0] for m in machines for v in m.variants}

    # params.together runs the models side by side. It needs every model on its own
    # server and its own VM, which is what a second GPU gives. For each task and repeat,
    # every VM types its first variant's prompt and holds it, Return is pressed on all of
    # them at once (vm.StartGate), and the next variant starts only when every VM has
    # finished the one before, so a faster model waits.
    if (params or {}).get("together"):
        paired = [m for m in machines if m.model in models]
        loose = [m.name for m in machines if not m.model]
        # Two VMs may share a model name ONLY when each has its own model server endpoint
        # (e.g. local port 8081 vs cloud port 8082) AND disjoint variants so cells do not collide.
        endpoints = []
        seen_cells = set()
        cell_collision = False
        for m in paired:
            _, url, _ = _endpoint(m.model, getattr(m, "ollama_host", None),
                                  port_override=getattr(m, "openai_port", None))
            endpoints.append((m.model, url))
            for v in m.variants:
                key = (m.model, m.agent, v)
                if key in seen_cells:
                    cell_collision = True
                seen_cells.add(key)
        same_server = len(set(endpoints)) != len(endpoints)
        if loose or len(paired) < 2 or same_server or cell_collision:
            raise RunError("params.together needs two or more VMs pinned in SB_VM_MODELS"
                           " with distinct model servers and non-overlapping (model, variant) arms")
        for t_idx, task in enumerate(bench["tasks"]):
            if task["id"] in TYPED_SKIP_TASKS:
                continue
            for idx in range(repeats):
                for step in range(max(len(m.variants) for m in paired)):
                    if run_id in _stopping:
                        return
                    due = []
                    for machine in paired:
                        order = machine.variants[::-1] if (t_idx + idx) % 2 else machine.variants
                        if step >= len(order):
                            continue
                        variant = order[step]
                        if (task["id"], f"{machine.model}@{machine.agent}", variant, idx) in done:
                            continue
                        due.append((machine, variant))
                    # Every VM types its prompt and holds it. Return is pressed on all of
                    # them at once, so the models start the turn at the same moment.
                    gate = vm.StartGate(len(due))
                    await asyncio.gather(*(
                        _one_typed_case(machine, run_id, bench, task, machine.model, idx,
                                        files[variant], params, variant=variant, gate=gate)
                        for machine, variant in due))
        models = []                                     # the turn-taking loop below has nothing left

    for model in models:
        for t_idx, task in enumerate(bench["tasks"]):
            if task["id"] in TYPED_SKIP_TASKS:
                continue
            for idx in range(repeats):
                for machine in machines:                # the VMs take turns
                    if run_id in _stopping:
                        return
                    if machine.model and machine.model != model:
                        continue                        # this VM is pinned to another model
                    # A VM that carries several variants runs them back to back, and which
                    # one goes first alternates by task and repeat. A fixed order would put
                    # one variant on the warmer prompt cache every time.
                    order = machine.variants[::-1] if (t_idx + idx) % 2 else machine.variants
                    for variant in order:
                        if run_id in _stopping:
                            return
                        if (task["id"], f"{model}@{machine.agent}", variant, idx) in done:
                            continue
                        await _one_typed_case(machine, run_id, bench, task, model, idx,
                                              files[variant], params, variant=variant)

    # Put every VM back to the baseline when the run ends. The next run takes its own
    # baseline from the machines as it finds them, so whatever the last case of this run
    # left in the restore paths would otherwise become that run's starting state. Run 60
    # ended with an agent's invalid monitors.lua still on test1. Files only: the last
    # harness window stays open for whoever is watching.
    if restore_paths:
        for machine in machines:
            await machine.restore(restore_paths)


async def _execute_agentic(run_id, bench, models, variants, repeats, params, resume):
    pool = vm.POOL
    if not len(pool):
        raise RunError("no VMs configured; set SB_VMS (name=host,...) in compose.yaml")

    done = db.existing_cells(run_id) if resume else set()
    restore_paths = ((bench.get("defaults") or {}).get("vm") or {}).get("restore") or []

    # The baseline is taken ONCE, from the machines as they are now. Every case in this
    # run is restored to it, so cases cannot contaminate each other through the declared
    # paths -- and a run is reproducible against a VM someone has since poked at.
    for machine in pool.vms:
        if not await machine.ready():
            raise RunError(f"VM {machine.name} ({machine.host}) is not reachable over ssh")
        await machine.snapshot(restore_paths)

    files_by_variant = {v: spec.skill_files_for(v)[0] for v in variants}

    for model in models:                                # the same affinity barrier
        if run_id in _stopping:
            break
        cells = [(t, v, i) for v in variants for t in bench["tasks"]
                 for i in range(repeats)
                 if (t["id"], model, v, i) not in done]

        async def guarded(task, variant, idx):
            if run_id in _stopping:
                return
            await _one_agentic_case(pool, run_id, bench, task, model, variant, idx,
                                    files_by_variant[variant], params)

        # No semaphore: the VM pool IS the concurrency limit, because a case owns a
        # whole machine for its duration.
        await asyncio.gather(*(guarded(t, v, i) for t, v, i in cells))


async def _execute(run_id, bench, models, variants, repeats, params, resume):
    try:
        if (params or {}).get("input") == "typed":
            await _execute_typed(run_id, bench, models, repeats, params, resume)
            db.finish_run(run_id, "aborted" if run_id in _stopping else "done",
                          "stopped by operator - partial matrix kept"
                          if run_id in _stopping else None)
            return
        if bench.get("lane") == "agentic":
            await _execute_agentic(run_id, bench, models, variants, repeats, params, resume)
            note = ("stopped by operator - partial matrix kept"
                    if run_id in _stopping else None)
            drained = getattr(vm.POOL, "drained", [])
            if drained:
                # A run finished on fewer machines than it started with. Say so on the run
                # itself: the cases lost are not distributed evenly across variants, because
                # variants run in order, so the arithmetic is biased and not merely thinner.
                lost = ", ".join(f"{v.name} ({v.host})" for v in drained)
                note = ((note + " | ") if note else "") + (
                    f"DEGRADED: {len(drained)} VM(s) drained mid-run after a case left them "
                    f"unreachable ({lost}). Cases lost are variant-correlated; treat any "
                    f"comparison from this run as unsafe.")
            db.finish_run(run_id, "aborted" if run_id in _stopping else "done", note)
            return
        await _execute_chat(run_id, bench, models, variants, repeats, params, resume)
        db.finish_run(run_id, "aborted" if run_id in _stopping else "done",
                      "stopped by operator - partial matrix kept" if run_id in _stopping else None)
    except Exception as e:
        db.finish_run(run_id, "error", f"{type(e).__name__}: {e}"[:500])
    finally:
        _running.pop(run_id, None)
        _stopping.discard(run_id)


async def _execute_chat(run_id, bench, models, variants, repeats, params, resume):
    done = db.existing_cells(run_id) if resume else set()
    headers = {"Authorization": f"Bearer {CHAT_API_KEY}"} if CHAT_API_KEY else {}
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=headers) as cl:
        for model in models:                            # <- the affinity barrier
            if run_id in _stopping:
                break
            cells = [(t, v, i) for v in variants for t in bench["tasks"]
                     for i in range(repeats)
                     if (t["id"], model, v, i) not in done]
            sem = asyncio.Semaphore(CONCURRENCY)

            async def guarded(task, variant, idx):
                if run_id in _stopping:
                    return
                async with sem:
                    sys_prompt, _ = spec.system_prompt_for(variant)
                    await _one_case(cl, run_id, task, model, variant, idx,
                                    sys_prompt, params)

            await asyncio.gather(*(guarded(t, v, i) for t, v, i in cells))


def launch(bench_name, models, variants, repeats, params=None):
    bench = spec.load_bench(bench_name)
    if not models:
        raise RunError("pick at least one model")
    typed = (params or {}).get("input") == "typed" or (
        (bench.get("defaults") or {}).get("params", {}).get("input") == "typed"
        and (params or {}).get("input") is None)
    if typed:
        # The arms come from the VMs, not from the caller: a variant no VM carries
        # would be a column of the matrix that can never be filled.
        variants = sorted({v for m in _typed_pool() for v in m.variants})

    if len(variants) < 1:
        raise RunError("pick at least one variant")
    if len(set(variants)) != len(variants):
        raise RunError("variants must differ")

    skill_revs = {}
    for v in variants:
        _, revs = spec.system_prompt_for(v)             # validates, and pins content
        skill_revs.update(revs)

    # Fail at launch, not four cases in. An agentic run with no reachable VM would
    # otherwise record a wall of identical errors and look like a model problem.
    if bench.get("lane") == "agentic" and not typed:
        if not len(vm.POOL):
            raise RunError("this bench is agentic but no VMs are configured;"
                           " set SB_VMS (name=host,...) in compose.yaml")

    params = {**(bench.get("defaults") or {}).get("params", {}), **(params or {})}
    repeats = repeats or (bench.get("defaults") or {}).get("repeats", 1)
    run_id = db.create_run(bench, bench, models, variants, repeats, params, skill_revs)
    _running[run_id] = asyncio.create_task(
        _execute(run_id, bench, models, variants, repeats, params, resume=False))
    return run_id


def resume(run_id):
    c = db.conn()
    row = c.execute("SELECT * FROM bench_run WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise RunError(f"no run {run_id}")
    if run_id in _running:
        raise RunError(f"run {run_id} is already running")

    bench = json.loads(row["spec"])
    live = spec.load_bench(bench["name"])
    if live["spec_sha"] != row["spec_sha"]:
        raise RunError("the bench has been edited since this run started - launch a new run")
    for name, sha in json.loads(row["skill_revs"]).items():
        if spec.load_skill(name)[1] != sha:
            raise RunError(f"skill {name!r} has been edited since this run - launch a new run")

    c.execute("UPDATE bench_run SET status='running', error=NULL, finished_at=NULL WHERE id=?",
              (run_id,))
    c.commit()
    _running[run_id] = asyncio.create_task(
        _execute(run_id, bench, json.loads(row["models"]), json.loads(row["variants"]),
                 row["repeats"], json.loads(row["params"]), resume=True))
    return run_id


def stop(run_id):
    if run_id not in _running:
        raise RunError(f"run {run_id} is not running")
    _stopping.add(run_id)


def regrade(run_id):
    """Re-run every check from stored output. Zero model calls."""
    c = db.conn()
    row = c.execute("SELECT spec FROM bench_run WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise RunError(f"no run {run_id}")
    tasks = {t["id"]: t for t in json.loads(row["spec"])["tasks"]}
    live = {t["id"]: t for t in spec.load_bench(json.loads(row["spec"])["name"])["tasks"]}
    tasks.update(live)                                  # regrade against the CURRENT checks
    n = 0
    for case in c.execute("SELECT id, task_id, output FROM case_result"
                          " WHERE run_id=? AND status='ok'", (run_id,)).fetchall():
        task = tasks.get(case["task_id"])
        if not task:
            continue
        # Post assertions were evaluated against a VM that has since moved on, so they
        # cannot be recomputed from stored output the way checks can. Carry them across
        # verbatim -- record_grades clears the case's rows, so not doing this would make
        # regrade silently delete every state assertion in the run.
        kept = [{"criterion": g["criterion"], "score": g["score"],
                 "passed": bool(g["passed"]), "note": g["note"]}
                for g in c.execute("SELECT criterion, score, passed, note FROM grade"
                                   " WHERE case_id=? AND grader='post' ORDER BY id",
                                   (case["id"],))]
        db.record_grades(case["id"], checks.run_checks(case["output"] or "", task),
                         post_grades=kept)
        n += 1
    return n


def is_running(run_id):
    return run_id in _running
