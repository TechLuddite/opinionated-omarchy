# CLAUDE.md

Orientation for an agent picking this project up. For current status and what's
outstanding, read [JOURNAL.md](JOURNAL.md).

**This file is due to move.** As of 2026-10-18 the operator's public projects are moving
project documentation out of agent context files and into a standard docs folder. Until that
happens, keep this file current as usual. Do not start the move unprompted, and note that the
repo-root `docs/` is the generated public site, so the destination is not that folder.

## What this project is

A working directory for **Omarchy Linux** agent skills and supporting research. Omarchy
is DHH's opinionated Arch + Hyprland distro. Two things live here:

1. **Upstream skills**, downloaded from `basecamp/omarchy`: [omarchy/](omarchy/) (system
   customization: Hyprland, theming, keybindings) and [diagnose-crash/](diagnose-crash/)
   (crash diagnosis from systemd-coredump). Both are redistributed **unmodified** under
   upstream's MIT licence, whose notice is reproduced inside each directory; see
   [NOTICE](NOTICE). Keep `omarchy/SKILL.md` byte-identical: the +29.3 pt baseline was
   measured against that exact content.
2. **A troubleshooting corpus** in [research/](research/): 790 real Omarchy/Arch
   desktop+laptop problems across 13 categories, with verified, copy-pasteable fixes,
   searchable by symptom. The 13th, `security`, landed on 2026-09-18 and is the only one
   whose records are disclosures as well as fixes; see "Conventions" and
   `research/tools/security-harvest-brief.md` before adding to it.

This **is** a **public** git repository: `TechLuddite/opinionated-omarchy`, published at
<https://techluddite.github.io/opinionated-omarchy/>. The site is built from the corpus by
`research/tools/build_site.py` and deployed by `.github/workflows/pages.yml`. That workflow
triggers on `problems.jsonl`, `categories.json`, `build_site.py`, `research/assets/fonts/**`,
the workflow itself, and **the eight documents the site renders**: `opinionated-omarchy/README.md`,
`research/README.md`, `skillbench/README.md`, `skillbench/MODELS.md`, `skillbench/RESULTS.md`,
`skillbench/ZEN.md`, `JOURNAL.md` and `writeups/**`. Those eight matter because the site publishes
them as pages, so editing one changes a published page and must republish. The generated `docs/` is **gitignored** by the anchored pattern `/docs/`, so the ~4.3 MB never enters
history. The default branch is `main` (renamed from `claude/greenfield-repo-setup-l5fzae`
on 2026-09-03; GitHub redirects the old name, but update any local clone with
`git branch -m` and `git branch --set-upstream-to=origin/main`). Work happens on
`claude/greenfield-repo-setup-l5fzae`. Everything below about what is tracked and what is
generated is enforced by [.gitignore](.gitignore) and [.gitattributes](.gitattributes).

## Layout

```
README.md                the public landing page on GitHub; the vaporware joke is deliberate
assets/readme/           the screenshot the README embeds; retake it when the site changes
omarchy/                 upstream skill: system customization  (7 files)
diagnose-crash/          upstream skill: crash diagnosis       (2 files)
opinionated-omarchy/     the `this-device-and-os` skill, builder (`build_upstream.py`), and tests
  README.md              public skill guide (rendered onto the site as `skill.html`)
  CLAUDE.md              architecture invariants, provenance rules, and benchmark bar
  this-device-and-os/    router `SKILL.md`, zero-dependency `scripts/tdos`, derived `data/upstream.db`
research/                the troubleshooting corpus + its tooling
  README.md              design, record schema, trust model — read this first
  data/problems.jsonl    SOURCE OF TRUTH, one JSON record per line
  data/problems.db       DERIVED index; NOT tracked, build it after cloning
  data/categories.json   category key -> display label
  docs/*.md              DERIVED per-category markdown; tracked, see the rule below
  raw/                   unprocessed workflow output, kept for provenance
  assets/fonts/          vendored Omarchy Font (MIT, Mark Cuda) and Departure Mono (OFL,
                         Helena Zhang) for the public site. See Crediting below
  tools/                 build/search/ingest scripts + the three workflow scripts
    corpus.py            the record schema + the only corpus reader/writer
    lint_corpus.py       flags shapes known wrong on Omarchy 4; data/lint-baseline.json
                         holds the known hits and a test fails on new ones
    reaudit-brief.md     the prompt for checking an `ok` record against Omarchy 4
    issue-harvest-brief.md  the prompt for building records from omacom/omarchy issue
                         threads, confirmed fixes only
    security-harvest-brief.md  the prompt for the `security` category: the three
                         disclosure gates, read-never-exercise, and its own severity scale
    issue_candidates.py  lists issues worth harvesting -> raw/issue-candidates.json
    build_site.py        generates the public site into the repo-root docs/, INCLUDING
                         the project docs listed in its DOCS table, which are rendered
                         from markdown rather than linked out to GitHub
    site_figures/        inline-SVG figures a doc requests with a line reading
                         `<!-- figure: <name> -->`. One module per page, svg.py documents
                         the primitives, and every number is computed at build time
  tests/                 stdlib-unittest tests for the writers; ./tests/run.sh
  bench/                 skill-efficacy measurements; NOT corpus, NOT generated
  validation/            induce a problem on a test VM, apply a fix, assert; runs.jsonl
                         is an append-only log and NEVER feeds audit_status
  *.md, *.html, hc.cpp   loose Hyprland wiki pages the user downloaded; NOT corpus
skillbench/              the Skill Bench container — measures whether a skill helps
  app/                   FastAPI app: runner, graders, loader, themed UI
  benches/               23 bench specs (6 Omarchy chat, 9 Omarchy agentic, 6 controls, gauntlet,
                         crash), and preflight-canary, which tests the setup and is never exported
  benches/CLAUDE.md      the bench-spec schema — read before writing or editing a bench
  skills.yaml            skill bundle manifest (`omarchy`, `diagnose-crash`, `this-device-and-os`)
  tools/                 probe_models.py (local feasibility), probe_zen.py (cloud
                         terrain), lift_test.py (significance),
                         check_seeds.py (seed repeatability; run BEFORE any long run)
  MODELS.md              which local models can drive the agentic lane, and why most cannot
  ZEN.md                 the cloud gateway: what the key reaches, and six ways a run
                         silently corrupts if you skip it
  data/                  DERIVED SQLite results DB; NOT tracked
  results/               BANKED export of that DB; IS tracked. The usual derived-means-
                         untracked rule does not apply: this one rebuilds from nothing
tools/                   host-side scripts, not part of the corpus
  make-test-vm.sh        build/rebuild a test VM, installed unattended
  view-test-vms.sh       open a window per test VM: gliff by default, --vnc for the console
  clone-test-vm.sh       make a new VM from another VM's golden image, in seconds
  standard-desktop.sh    the standard look for typed runs: stock desktop, one theme per VM
  provision-bench-vm.sh  make a VM an agentic bench target (autologin, no lock, mirror)
  install-bench-key.sh   generate + install the bench's own ssh key on a VM
  golden-test-vm.sh      save/reset a VM's disk as a golden image (btrfs reflink, ~1s)
  bench-preflight.py     check, fix and watch the typed bench before and during a run.
                         Run `check --fix` and `canary` BEFORE every typed run
  gliff-keepalive.sh     reconnects the viewer windows and keeps the VMs awake
  runpod-pod-setup.sh    what a rented pod runs at start to serve Inkling IQ3_S. The RunPod
                         template holds a copy, so this file is the record and not the source
  tests/                 unit tests for bench-preflight.py
writeups/                post-mortems worth keeping outside the journal
docs/                    DERIVED public site; NOT tracked, built by build_site.py + CI
.github/workflows/       pages.yml - builds and publishes the site
JOURNAL.md               where we stopped, what's left
```

`opinionated-omarchy/` holds **`this-device-and-os`**, the agent skill built on 2026-12-11/12
that makes the 790-record [research corpus](research/), Omarchy 4.6's seven stock skills, and
persistent per-machine overrides searchable through one zero-dependency Python SQLite FTS5 CLI
(`scripts/tdos`). Read [opinionated-omarchy/CLAUDE.md](opinionated-omarchy/CLAUDE.md) for the
provenance rules it must never regress, and [opinionated-omarchy/README.md](opinionated-omarchy/README.md)
for the CLI surface and build commands.

A second placeholder, `omarchy-old/`, was deleted on 2026-08-28: nobody could recall what it
was for, which is reason enough not to keep an empty directory around.

## Environment

**Omarchy 4.0.0.alpha, Hyprland 0.56.2, bash, Python 3.14, UTF-8 throughout.** The
machine this repo is developed on *is* the system the corpus is about: `/usr/share/omarchy`
is present, so the Omarchy 4 layout described under "Domain facts" can be read directly
rather than inferred.

This is a Linux-native repository and nothing in it targets another platform. Two
conventions are enforced throughout, and both are load-bearing:

- **Generated files are written LF, explicitly.** Every `write_text` / `open("w")` in
  `research/tools/` passes `newline="\n"`, and `.gitattributes` normalises on top. Since
  `research/docs/` is tracked *and* fully regenerated on every build, anything that writes
  native line endings turns a rebuild into a ~1.5 MB whitespace-only diff.
- **Every read and write pins `encoding="utf-8"`.** Never rely on the ambient locale; the
  corpus contains typography, box drawing, arrows and a Nerd Font glyph, and a build that
  silently depended on `LANG` would be reproducible only by accident.

Scripts in `research/tools/` carry `#!/usr/bin/env python3` and are executable, so both
`./tools/ask.py …` and `python3 tools/ask.py …` work. Prefer `python3` over `python` in
anything written here: on Arch they are the same binary, but on a bare container often
only `python3` exists.

Python is not version-pinned: 3.11 through 3.14 all run the tooling, and every one of
them bundles a `sqlite3` with FTS5. A standalone `sqlite3` CLI exists on this machine but
nothing requires it; query through Python so the tooling stays self-contained.

### Verifying against a real install

Fixes can now be *checked*, not only cited. That happens in the throwaway VMs described
under "Test VMs" below, never on this workstation, so a fix that breaks boot or eats a
partition costs a rebuild instead of a machine.

Mind the version skew, and mind that **an installed version is not the current one**. On
2026-09-18 the security audit found upstream at **v4.0.4** (2026-09-15) and **v4.0.3**
(2026-09-08) while this workstation sat at **4.0.2-1** with a pacman sync database dated
2026-09-05, so two releases had come and gone unseen and two records asserted behaviour
4.0.3 had already changed. The workstation was updated that evening and read **4.0.4-1** on
2026-09-19, and test1 was brought to 4.0.4-1 the same day. Upstream shipped **v4.0.5** on
2026-10-18 and **both VMs were updated to 4.0.5-1 that day**. The workstation was updated to
4.0.5-1 later the same day, at 13:44 local time by its `pacman.log`, although this file said until
2026-11-05 that it had been left at 4.0.4-1. Upstream then shipped **v4.0.6** on 2026-10-19, a
small release (OpenClaw, the console font in the initramfs, lock-screen recovery, four migrations)
that touches no pacman, Vulkan or gaming file, and neither VM nor the workstation ever ran it.
Upstream shipped **v4.5.0** on 2026-11-05, and **test1 was updated to 4.5.0-3 that day**. The
workstation followed at 06:28 local time by its `pacman.log`, was rebooted onto `7.2.15-1-omarchy`
at 06:34, and still read 4.5.0-3 on 2026-11-08, although the journal and this file said until then
that it had stayed at 4.0.5-1. Only test2 is still at 4.0.5-1. For a 4.5 question, read files and
package metadata on the workstation, and run anything that changes state on test1. Read the installed version
from pacman, never from `/usr/share/omarchy/version`, which says `4.0.0.alpha` everywhere
and is branding. Read the *current* version from upstream, because the sync database is
only as fresh as the last update:

```sh
pacman -Q omarchy                                         # what is installed
ls -l /var/lib/pacman/sync/omarchy.db                      # how stale that opinion is
gh api repos/omacom/omarchy/releases/latest --jq .tag_name  # what actually shipped
```

A record that says "still unfixed" is a claim about the current release, so check all
three before writing one.

It does not change the corpus's trust model. `audit_status` records how a record was
verified **against its sources**, and one VM agreeing is not the same as a source
confirming. A fix can work by accident, or work only on that hardware. If you validate a
record live, say so explicitly in the record rather than silently upgrading its status.

## Test VMs

Two throwaway libvirt VMs. They do two jobs: verifying corpus fixes against a real
Omarchy install without risking the workstation, and serving as the targets the Skill
Bench's **agentic lane** drives. They are **disposable by design**: break one, delete it
and rebuild with `tools/make-test-vm.sh`, then re-provision:

```sh
tools/install-bench-key.sh 1 2     # the bench's own ssh key (never your ~/.ssh key)
                                   # provision also installs NOPASSWD sudo — without it
                                   # the agentic lane cannot seed, perform or assert
                                   # anything needing root, because it drives ssh with
                                   # no tty and nothing can answer a password prompt
tools/provision-bench-vm.sh 1 2    # autologin, never lock/blank/suspend, tmux mirror,
                                   # and pi pointed at the host's Ollama
tools/golden-test-vm.sh save 1     # capture that good state (VM must be shut off)
tools/golden-test-vm.sh save 2     # ONE VM PER INVOCATION — see below
```

**`golden-test-vm.sh` takes a single VM number; the other two take a list.** `save 1 2`
does not error; it saves VM 1 and silently ignores the `2`. Same for `reset`. That is how
both golden images went stale on 2026-09-02: a `reset` restored disks to a state captured
before `install-bench-key.sh` had ever run, so the pool came back with no bench key and no
tmux units and `/readyz` reported `ready:false` on both machines.

**Save the golden AFTER provisioning, not before**, and verify with a reboot, because the units
are user-level and the honest test is that they come back on their own:

```sh
sudo virsh reboot opinionated-omarchy-test1
curl -s http://127.0.0.1:8878/readyz     # both VMs must be ready:true, tmux:true
```

Both are **provisioned to autologin and never lock**, which is not cosmetic; see the
lock trap under "Domain facts".

| | |
| --- | --- |
| Domains | `opinionated-omarchy-test1` to `test4`. test3 and test4 are clones of test1's golden image, made on 2026-11-30 with `tools/clone-test-vm.sh` |
| Version | **All four VMs are at `4.6.0-1`, the stable release, kernel `7.3.6-11-omarchy`, since 2026-12-06**, with pi 1.8.0, `omarchy-local-ai` 0.22.0 and the same seven agent skills. They are still configured for the `rc` channel, which served the same `omarchy 4.6.0-1` as `stable` that day, so the next release candidate will reach them. Each VM was reset to its golden image, updated with `omarchy update -y` (exit 0 on all four, no `gum` prompt), rebooted and saved. test1 and test2 were provisioned again. `tools/provision-bench-vm.sh` finds a VM by its lease on the workstation's bridge and cannot reach test3 and test4, which kept the provisioning their images already had. The images from before this update are kept as `golden-testN-4.6.0rc3-1-k11.qcow2`, on the host that holds each golden image. Before that, all four were on `4.6.0rc3-1` with kernel `7.3.6-11-omarchy` from 2026-12-03, with pi 1.7.0. They moved to `4.6.0rc3-1` on 2026-12-02 with kernel `7.3.6-10`. The channel then changed 12 packages under the same Omarchy version, the kernel and `omarchy-local-ai` 0.20.3 among them, and each VM was reset to its golden image, updated and saved again on 2026-12-03. The images from before that update are kept as `golden-testN-4.6.0rc3-1.qcow2`. opencode is not installed on these images. test1 was reinstalled from the 4.0.1 ISO that day and moved straight to the `rc` channel, and test2, test3 and test4 are copies of its golden image with their domain definitions and addresses kept. They share its machine id on purpose (see `tools/clone-test-vm.sh`). The reinstall, update, provision and save took about 20 minutes, and the copies a few more. Autologin is set with `omarchy-system-login`, because 4.6 replaces SDDM with greetd. The images used for runs 85 to 117 are kept as `golden-testN-4.6.0rc2-1-used.qcow2`, and the 4.5.0-3 ones as `golden-testN-4.5.0-3.qcow2`. test4's golden image is on nexus1 at `/srv/vms/golden-test4.qcow2`, and test3's is on nexus2 at `/srv/vms/golden-test3.qcow2`. The workstation has no current image of test3. The `golden-test4.qcow2` on the workstation is an older one. Until 2026-12-03 the file on nexus1 was a plain copy of test1's image, with test1's hostname and ssh host keys, so a reset from it brought test4 up as test1. `golden-test4-4.6.0rc3-1.qcow2` on nexus1 is that copy. Since 2026-12-03 `tools/golden-test-vm.sh` saves and resets these two on their own hosts, with `cp --reflink=always` over ssh, which works because both `/srv` volumes are XFS with reflink. A save on nexus1 was not tried, and the running disk there is not readable by the ssh user. The workstation itself is still on stable `4.5.0-3`. The `rc` channel moves without notice: it served rc2 on 2026-12-01 and rc3 a day later, so read `pacman -Q omarchy` on a VM before citing a release |
| Spec | 4 GiB RAM, 4 vCPU, 60 GiB btrfs on virtio, UEFI (Limine needs an ESP) |
| Network | test1 and test2: libvirt `default` NAT, `virbr0`, 192.168.122.0/24, DHCP. test3 and test4: a DHCP lease on the operator's LAN, from nexus2 and nexus1 |
| Console | VNC on `127.0.0.1:5901` to `:5904`, one port per VM |
| Disk encryption | **off**, deliberately: LUKS would prompt for a passphrase on every boot and make headless use impossible |

### Credentials

These are **test-VM credentials committed in plain text on purpose.** They guard nothing:
the VNC servers listen on loopback and there is no real data on the VMs. Do not reuse this
password anywhere.

**The VMs are not all NAT-only, although this file said so until 2026-12-06.** test1 and test2
are on the workstation's libvirt NAT network. test4 has been on nexus1's LAN bridge since
2026-11-30 and test3 on nexus2 through macvtap since 2026-12-03, each with a DHCP lease on the
operator's private LAN. Any machine on that LAN can reach their sshd, where password
authentication is still enabled with the password below. Nothing forwards to them from outside
the LAN. Whether to turn password authentication off on those two is the operator's decision and
was open on 2026-12-06. Change the password before giving any of these machines an address that
is reachable from the internet.

```
user / password : techluddite / omarchytest      (sudo via wheel, password required)
root password   : omarchytest
VNC password    : omarchy1                       (VNC truncates to 8 characters)
```

SSH is key-only-ready and works out of the box for `~/.ssh/id_ed25519` on this
workstation; password auth is still enabled as a fallback.

```sh
sudo virsh list --all                     # what exists
sudo virsh net-dhcp-leases default        # current IPs — DHCP, they change
ssh techluddite@<ip>
tools/view-test-vms.sh                    # open a VNC window for each
```

### Golden disk images beat snapshots here

`/var/lib/libvirt/images` is btrfs with no `NOCOW` flag, so `cp --reflink=always` shares
extents instead of copying bytes: capturing or restoring a 6.8 GiB VM disk takes **about a
second and charges no additional space** until one side is written. That is why
`tools/golden-test-vm.sh` exists and why libvirt snapshots (awkward on these UEFI/pflash
domains) were dropped rather than fought.

Measured, with a marker file to prove the reset was real: reset 1 s, boot to ssh 14 s, a
full cycle about 30 s, against *minutes* for a rebuild from the 5.9 GB ISO. The VM must be
**shut off** for both save and reset; a copy from a running domain is only crash-consistent.
`virsh shutdown` (ACPI) is ignored by these VMs; use `ssh <vm> 'sudo systemctl poweroff'`.

Before re-saving a golden after an upgrade, keep the old one as a reflink copy named for its
release, which costs no space and leaves the previous state one `cp` away. The 2026-10-18 update
kept `golden-test1-4.0.4-1.qcow2` and `golden-test2-4.0.1-1.qcow2` that way.

### The host firewall has to allow the VM bridge

Omarchy runs `ufw` with default-deny incoming and an `INPUT` policy of `DROP`. libvirt's
nftables table only manages the `forward` hook, so **nothing opens DHCP on the host** and
guests sit there retrying DHCP forever with no lease and no IP. Three rules fix it, and
they are scoped to `virbr0` so nothing is opened on the real network:

```sh
sudo ufw allow in on virbr0 to any port 67 proto udp   # DHCP
sudo ufw allow in on virbr0 to any port 53             # DNS
sudo ufw route allow in on virbr0 out on <wan-iface>   # NAT egress
```

This bites *after* a successful install rather than during one, which is confusing: the
5.9 GB ISO carries an offline package set, so the install completes perfectly with no
network at all and the machine only looks broken once it boots.

**The same gap catches Docker containers reaching Ollama**, and it is worth recognising as
one family rather than two incidents: libvirt and Docker both manage only forwarding, so
neither opens anything on the host's `INPUT` chain, which is `DROP`. The Skill Bench pins
its compose network to a fixed subnet precisely so the rule can name it. Without that,
Compose allocates a fresh bridge whose name and range move, and an interface-scoped rule
silently stops matching:

```sh
sudo ufw allow from 172.28.7.0/24 to any port 11434 proto tcp \
  comment 'ollama api - omarchy skillbench container'
```

Symptom: `/readyz` reports `{"db":true,"ollama":false}` with an empty error string, a
connect timeout rather than a refusal.

### The VMs have no pacman sync databases

A consequence of that offline install: `pacman -Q` works but `pacman -S` cannot resolve
anything until the databases are fetched. The databases shipped on the ISO are dated
**2026-08-25**, and `pacman -Qu` against them reports nothing to upgrade, which reads as
"already current" rather than "never synced". Run `omarchy update` in the VM first. Do not
reach for `pacman -Sy`; see "Domain facts" below.

**Use `omarchy update -y`, not `omarchy update`.** The bare form calls
`omarchy-update-confirm`, a `gum confirm` with no flag and no timeout, so a headless run
hangs there forever with an empty log while `/tmp/omarchy-update.log` holds a box drawing
asking "Ready to update?". The `-y` flag is the script's own unattended path: it sets
`OMARCHY_UPDATE_UNATTENDED=1` so steps that would need an answer report and move on.
**Two steps ignore it** (found 2026-09-19 on 4.0.4-1), and each hangs a `-y` run on a
`gum confirm` with nothing in the log to say so:

- `omarchy-update-orphan-pkgs` asks "Remove N orphaned package(s)?". Its only guard is
  `[[ ! -t 0 || ! -t 1 ]]`, and `omarchy-update` runs everything under `script -qefc`, which
  supplies a pty, so the guard passes.
- `omarchy-update-restart` asks "Linux kernel has been updated. Reboot?", with no guard at all.
  On 4.6.0rc3-1 it no longer asks under `-y`: on 2026-12-03 all four VMs printed "Run
  omarchy-system reboot when ready" after a kernel update and exited 0 with no `gum` process.

**Decline with `kill -INT`, never a plain `kill`.** Under gum 2.0.2 a SIGTERM makes `gum
confirm` exit 0, which is yes. Measured on 2026-10-18: TERM 0, INT 130, HUP 129, KILL 137.
`omarchy-update-restart` runs `gum confirm "$1" && omarchy-system-reboot`, so a watcher that
sent SIGTERM rebooted both VMs. An earlier revision of this file said killing the process
answers no, which was wrong for this gum. We reported it to gum as charmbracelet/gum #1172 on
2026-10-19, and v4.0.6 still ships the same line, so keep using INT until a gum release fixes it.
After a decline the run carries on, and by then the
packages are already installed. Find the prompt with `ps -o pid,cmd --ppid <pid of the step>`.
Upstream already tracks both hangs as #8780 and #8986, with PRs #8824 and #9511 open.

Two more traps, both found on 2026-09-18:

- **Killing an update orphans a child that keeps the lock.** `omarchy-update-lock` is a
  `flock` on `$XDG_RUNTIME_DIR/omarchy-update.lock`, and an interrupted run left
  `sudo paccache -rk2` reparented to init still holding the descriptor. Every later run
  then prints `An Omarchy update is already running.` and names neither the process nor the
  lock. `fuser` and `lsof` showed nothing as an unprivileged user. What found it was
  walking `/proc/*/fd` as root for the lock path, and `kill -9` on the holder cleared it.
- **`sudo -v` prompts even with `NOPASSWD: ALL` for the user.** The bench drop-in grants
  `techluddite ALL=(ALL) NOPASSWD: ALL`, so `sudo -n true` succeeds, but the user is also
  in `%wheel`, which has password-requiring entries, and validation considers all of them.
  Some step of the update calls `sudo -v`, so the run dies at
  `sudo: a password is required` after the snapshot step. The fix is
  `Defaults:techluddite !authenticate` in `/etc/sudoers.d/99-bench-nopasswd`, which
  `tools/provision-bench-vm.sh` writes as of 2026-09-19, so re-provision a VM built before
  that. Upstream already has it as open issue #10352.

### How they were built

Not by hand. The Omarchy ISO supports unattended install from a drive labelled `cidata`
(the cloud-init NoCloud convention). `/usr/local/bin/omarchy-cidata-load` on the ISO looks
for one and, finding it, skips the `gum` configurator entirely and installs from the files
it carries, the same files the wizard would have written:

```
user_configuration.json     archinstall config + an omarchy_install section
user_credentials.json       username + SHA-512 password hashes
user_full_name.txt          \
user_email_address.txt       > optional, wizard-equivalent
user_encrypt_installation.txt/
authorized_keys             public keys; the installer writes them, runs
                            `systemctl enable sshd.service`, AND opens port 22
                            in the target's ufw — which is default-deny, so
                            without that last step sshd would be unreachable
```

`tools/make-test-vm.sh` generates that drive and defines the domain. Rebuild through it
rather than clicking the installer: the schema is unforgiving: partition sizes are
**bytes**, and the layout must match what the ISO's own configurator emits or archinstall
fails late with an unhelpful error.

Two notes on the domain definition. Boot order is HD-then-CD, so the empty disk falls
through to the installer on first boot and boots the installed system afterwards with no
need to eject anything. And the VMs were converted from SPICE to VNC afterwards. If you
do that yourself, `<channel type='spicevmc'>`, the USB `<redirdev>`s and
`<audio type='spice'>` all have to go at the same time, because libvirt refuses a domain
that keeps any of them without SPICE graphics.

## The Skill Bench

[skillbench/](skillbench/) is a self-contained container that answers one question with a
number: **does the Omarchy skill measurably improve a model, and at what cost in
context?** It has **two lanes**, and a bench declares which with `lane:`.

```sh
cd skillbench && docker compose up -d --build     # http://127.0.0.1:8878
./tests/run.sh                                    # 82 unit tests, run in the container
```

Read [skillbench/README.md](skillbench/README.md) before changing it. The things that are
load-bearing:

- **The chat lane grades what a model *says*.** Tasks ask for commands; checks look for
  the right tool and the trap avoided. A real ceiling, not an oversight.
- **The agentic lane can drive `pi` OR `opencode`.** `params.agent: "opencode"` runs
  `opencode run --format json`, which finally gives turns, tokens and cost per case. Six
  traps, each of which makes every case score the do-nothing floor while the transcript
  shows correct behaviour. The worst is that **opencode auto-rejects any tool call outside
  its working directory and records no error on the case**, so a refused agent is
  indistinguishable from one that gave up; it voided runs 43 to 46 and forced a published
  retraction. Then: `$HOME` must be the working directory. opencode 1.x took `--dir "$HOME"`, and opencode
  2.0, which arrived with Omarchy 4.0.5, removed the flag and exits 1 on it, so the runner now
  does `cd "$HOME" && opencode run --standalone` (run 50 floored on the old form). Also,
  `omarchy-theme-set` runs `killall -SIGUSR2 opencode`, and on opencode 1.x that killed `opencode run`
  with exit 140, so the runner ignores USR2 first (upstream #8002, PRs #8004, #14640 and #15350).
  opencode 2.0.32 from Omarchy's mise install runs as `opencode.exe`, which the `killall` misses
  (tested 2026-10-19). Keep the trap anyway, because Arch's `/usr/bin/opencode` 2.0.32 is still
  named `opencode` and still dies. And `HOME` must NOT be relocated to control skills, or the task loses the config
  it edits; and the skill arm must be built by rewriting `~/.agents/skills`, because Omarchy
  symlinks its own skills there on every install so **a stock machine has no bare
  condition**. See [skillbench/ZEN.md](skillbench/ZEN.md). Models come from `opencode-go/`,
  which is subscription-covered and free at the margin, not `opencode/`, which bills. Local
  models run as `ollama/<tag>`: the runner writes an Ollama provider pointing at the host
  across the bridge and sets `limit.context` from the tag's `num_ctx`.
- **The agentic lane grades what an agent *does*.** It runs `pi` on a real test VM, lets
  it act, then asserts on the machine via each task's `post:` block. Concurrency there is
  the size of the VM pool, not `SB_CONCURRENCY`, because a case owns the machine it runs
  on. The UI keeps the two graders apart as QUALITY (transcript) and STATE (the VM):
  collapsing them would hide a model that describes the right edit and never makes it.
- **It runs on the HOST network** (`network_mode: host`). libvirt rejects every new
  forwarded connection into `192.168.122.0/24`, so a bridged container cannot reach the
  test VMs at all, and nothing in ufw can override it, because in nftables only
  `reject`/`drop` are terminal. This also removed the old pinned-subnet ufw rule for
  Ollama entirely; the app binds `127.0.0.1:8878` itself.
- **Six benches are controls** (`linux-disk-full`, `-runaway-process`,
  `-boot-partition-full`, `-pacman-keyring`, and both `-agentic-triage` and
  `-agentic-deep-triage` for the agentic lane), flagged `control: true`. They are general Linux the skill says nothing about, so the
  skill should barely move them. If a change lifts the controls as much as the Omarchy
  benches, it is measuring answer length rather than skill efficacy. **Do not delete them
  to tidy the suite**: they are the evidence, and every lane needs at least one (a test
  enforces this).
- **Everything is sha-pinned.** Edit a bench and the next run is a new series; edit a skill
  and resume refuses. Regrade re-scores from stored output with zero model calls.
- **Run `skillbench/tools/check_seeds.py` before any long run.** A seed fires before every
  case, so one that works once and fails after loses most of a run and takes hours to say
  so. Two runs were lost that way before the check existed.

### The typed lane: real harnesses, typed input, four VMs on screen

Decided by the operator on 2026-11-30: local testing moves to **real interactive harnesses on
the VMs, with the prompt typed in as keystrokes and the VMs visible on the workstation**.
A run with `params.input: "typed"` does this for any bench, chat or agentic. The headless
paths above still exist and are what every run up to 56 used. Runs 57 and later that carry
`"input": "typed"` in their params are a new series and are not comparable to them.

**Two VMs, side by side, since 2026-12-04**, chosen by the operator: Inkling 2 Mini IQ3_S
against Qwen4. Both VMs run on the Ryzen 7 2700 hosts, so their timings compare with each other,
and test1 and test2 are shut off to free the workstation.

| VM | Host | Harness | Variants | Model, served by llama.cpp | Alias | Unit | Theme |
| --- | --- | --- | --- | --- | --- | --- | --- |
| test3 | nexus2 | pi | `none`, `stock` | Inkling 2 Mini GSQ-RCO-IQ3_S, 131K | `inkling-2-mini-iq3s-131k-low` | `llama-inkling-iq3s-bench` | Kanagawa |
| test4 | nexus1 | pi | `none`, `stock` | Qwen4 35B A3B UD-IQ4_XS, 131K | `qwen4-35b-a3b-iq4xs-131k-low` | `llama-qwen4-bench` | Everforest |

Four things to know about this layout:

- **The screens are tall.** Each VM's libvirt domain carries `<resolution x='1260' y='1340'/>`,
  which is the picture area of one of two viewers side by side on the 2560x1440 monitor.
  `SB_VM_SCREEN` in `skillbench/compose.yaml` names the screen, the runner sizes the harness
  window from it (1180x1234 here) and `bench-preflight.py` checks each VM against it. To go back
  to four VMs, restore the four VM lines kept as comments in `compose.yaml`, set `SB_VM_SCREEN`
  to `1260x640` and set the same resolution in each domain. The 1260x640 definitions of test3 and
  test4 are saved on their hosts as `~/opinionated-omarchy-testN-1260x640.xml`.
- **The models can run at the same time since 2026-12-06, when each has its own card.** See
  "Side by side on two cards" below. On the one local card what follows still holds.
- **The models still take turns.** The two sets of weights do not fit on the card together, so
  one run is one model, as before, and the other VM shows its last case.
- **Qwen4 runs on a newer llama.cpp.** `llama-qwen4-bench.service` uses tag b12994, built in
  `~/Projects/llama.cpp-b12994`, because the flags that keep the model's n-gram table off the
  card arrived after b12864. The weights are `unsloth/Qwen4-35B-A3B-GGUF` `UD-IQ4_XS`, two
  files checked against the repository's sha256. The second file is the 10.73 GiB n-gram table,
  read from SSD on demand with `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU`.
  The KV cache is q8_0, because an F16 cache at 131072 tokens ran the card out of memory. Loaded,
  the card holds 23.5 of 24 GiB. Sampling is the vendor's thinking-mode set (temperature 1.0,
  top-p 0.95, top-k 20), reasoning effort is low as on the Inkling units, and the built-in MTP
  drafter is off and unmeasured. The Inkling unit stays on b12864.
- **Inkling IQ3_S on test3 is a new series.** Runs 164 to 170 ran it on test2, on the
  workstation's CPU, so their timings do not compare with test3's.

**Side by side on two cards, first used for runs 212 to 219 on 2026-12-06.** A typed run with
`"together": true` in its params starts each case on every VM at the same moment. The next case
starts only when every VM has finished, so the faster model waits. It needs two or more VMs, each
pinned in `SB_VM_MODELS` to a different model named in the run, and the runner refuses the run
otherwise. Each VM types its prompt and holds it. `vm.StartGate` then presses Return on all of them
over ssh connections opened ahead of time (`VM._arm_return` and `VM._fire_return` in
`skillbench/app/vm.py`). Runs 212 and 213 used the first version, where each VM pressed Return when
its own set-up finished. The gap between the Returns has not been measured on a real pair. What the
round used, and what an agent repeating it needs:

- **The second card was rented.** Inkling IQ3_S ran on a cloud RTX 3090 from RunPod, under
  llama.cpp b12864 with the flags of `llama-inkling-iq3s-bench.service`, and Qwen4 stayed on the
  local card. Inkling went to the cloud because its 10.64 GiB of weights sit wholly on the card,
  while Qwen4 reads a 10.73 GiB table from the workstation's SSD during a run.
- **Port 8082 is the cloud model.** `SB_OPENAI_MODELS` in `skillbench/compose.yaml` names
  `inkling-2-mini-iq3s-131k-low=8082:131072`. The user unit `runpod-inkling-tunnel.service`
  forwards the workstation's port 8082 over ssh to the pod's llama-server, which listens only on
  the pod's loopback and has no API key. `ufw` allows test3's address to port 8082 and nothing
  else. With the tunnel down, an Inkling run records connection errors. To serve Inkling locally
  again, change the entry back to port 8081.
- **There is no pod. A template rebuilds one.** The pod was deleted on 2026-12-06, because a
  stopped pod's storage fee passes the cost of a rebuild after 16 to 21 hours. The operator's
  RunPod template `llama-3090` carries a start command that writes `tools/runpod-pod-setup.sh` into
  the pod and runs it in the background. The script builds llama.cpp b12864, downloads the model at
  a pinned revision, checks its sha256, stops the image's nginx, which holds port 8081, and starts
  llama-server on the pod's loopback. `/workspace/setup.log` has the progress, and
  `/workspace/READY` or `/workspace/FAILED` marks the end. The template also sets `PUBLIC_KEY` to
  the public half of `~/.ssh/runpod_ed25519`. **The start command has never run on a pod.** It
  passed a syntax check and the template holds the script byte for byte. If it fails, ssh still
  comes up and `/pod-setup.sh` can be run by hand. The template stores a base64 copy, so after
  editing the script, save the template again and compare the two.
- **A new pod has a new address.** `runpod-inkling-tunnel.service` still names the deleted pod's
  address and ssh port. Set both from the new pod before starting the unit.
- **The API key is in `~/.config/runpod/api_key`**, entered by the operator. Never print it, and
  never create, start, resize or delete a pod without the operator approving that action.
- **`bench-preflight.py` does not know any of this.** Its model checks assume port 8081 and one
  model per run, so `round`, `watch` and `canary` were not used. The round ran from a script kept
  outside the repo, and nothing watched the cases. Before the next side by side round, teach the
  tool about two model servers or expect to watch by hand.
- **A long busy command is not a stall.** The stall rules catch a command that holds a window open
  or uses no CPU. In run 215 an agent ran `grep -rln` over `/`, which did neither, and the case ran
  to the 900 second limit while the other VM waited 13 minutes. Whether to add a rule for one
  command that runs past a limit is undecided.
- **Timings are a new series.** Both models generated at once on different machines, on Omarchy
  4.6.0-1 with pi 1.8.0, so time does not compare with runs 174 to 208.
- **Count checks with `passed == 1`.** The API returns `passed` as 0 or 1, and `jq`'s `select(.passed)`
  is true for 0. A status script made that mistake during this round and reported every check as
  passed.
- **From run 220 a typed pi case records more.** `_typed_stats` in `skillbench/app/runner.py`
  keeps requests, tool calls, fresh and cached input tokens, and time in the model and in tools,
  and the export carries them under `stats`. `lift_test.py` compares `none` with any arm, `stock`
  included, and prints a paired line.

**One VM is one model, and it runs both variants.** `SB_VMS` in `skillbench/compose.yaml` pins a
harness and its skill variants to each machine with a `:agent:variant` suffix, and
`none|stock` gives a VM both. `SB_VM_MODELS` pins the model:

| VM | Harness | Variants | Model, served by llama.cpp | Alias | Unit | Theme |
| --- | --- | --- | --- | --- | --- | --- |
| test1 | pi | `none`, `stock` | Inkling 2 Mini UD-Q4_K_XL, 96K | `inkling-2-mini-q4kxl-96k-low` | `llama-inkling-q4kxl-bench` | Catppuccin |
| test2 | pi | `none`, `stock` | Inkling 2 Mini GSQ-RCO-IQ3_S, 131K | `inkling-2-mini-iq3s-131k-low` | `llama-inkling-iq3s-bench` | Rose Pine |
| test3 | pi | `none`, `stock` | Qwen3.8 27B UD-Q4_K_XL, 96K | `qwen3.8-27b-q4kxl-96k` | `llama-qwen38-bench` | Kanagawa |
| test4 | pi | `none`, `stock` | qwen3-coder 30B, 56K | `qwen3-coder-30b-56k-llamacpp` | `llama-qwen3coder-bench` | Everforest |

This was the layout from 2026-12-03 to 2026-12-04, chosen by the operator. The first three models are the only
text recipes in Omarchy's `omarchy-local-ai` catalog whose weights fit this 24 GB card. Each uses
the recipe's file, checked against the catalog's locked sha256, and the recipe's sampling and KV
cache. The recipes' drafter and vision projector are left out, and the windows are the largest that
fit beside the desktop. qwen3-coder is not in the catalog and stays as it was. The weights are in
`/srv/games-bulk/gguf/`. A VM runs each case once per variant, back to back, and which variant goes
first alternates by task and repeat. **One run is one model**: the units conflict with each other,
so start the model's unit, then the run with that one alias in `models`. A run that names a model
whose unit is not loaded records connection errors. test3 and test4 run on Ryzen 7 2700 hosts and
test1 and test2 on the workstation, so timings compare within a VM and not across them.

**When the layout changes, change the stream labels too.** The operator's OBS scenes carry four
text sources, `VM Label test1` to `VM Label test4`, that name each VM's model for a viewer. They are
in the scene file on the operator's laptop (`ssh laptop`, scene `Scene`) and on the workstation
(scene `Screen Cap`). OBS writes its scene file on exit, so close OBS before editing the file and
start it again afterwards.

The layout from 2026-12-01 to 2026-12-03 was stock pi on every VM, two VMs per model, pinned with
`SB_VM_MODELS`. The first layout, used for runs 57 to 64, was pi on test1 and test2 and opencode
on test3 and test4, with `none` and `skill:omarchy`. The `stock` variant delivers no bundle and
leaves the harness's own skill discovery on, so the agent sees whatever skills the image's
Omarchy release installed, seven on 4.6.0-rc2. A run records the release and the skill names.

Harnesses must be MIT licensed and come from `omarchy-default-agent`'s list. The licence
files read as MIT on 2026-11-30 were pi, oh-my-pi, opencode, openclaw, hermes-agent,
kimi-code and kilocode. Crush is FSL-1.1-MIT, and codex, qwen, ori and freebuff are
Apache-2.0, so none of those qualify.

**The VMs take turns.** The loop is model, then task, then repeat, then VM, one case at a
time, so a model loads once for the whole suite. Do not run the VMs concurrently. Ollama
serves one request at a time, so four agents interleave on the one model, each loses its
prompt cache to the others, and a case that takes two minutes took nearly nine.

**The model column carries the harness.** A typed case is recorded as `<tag>@<agent>`, for
example `qwen3.8:27b-64k@pi`. That keeps the cell key unique and makes the UI, the export and
`lift_test.py` report lift per model per harness with no change to any of them.

**How a case runs** (`VM.run_typed` in `skillbench/app/vm.py`): a floating `foot` terminal
with app id `sb-harness`, 1180x534 on a 1260x640 desktop, which leaves 40 px of background on every side, starts the harness's own TUI.
The desktop is 1260x640 because that is the picture area of one gliff window in the two by
two grid on the 2560x1440 monitor, so nothing is letterboxed and a VM pixel is a screen
pixel. **The mode lives in the libvirt domain, not in the guest**: each VM's video device
carries `<resolution x='1260' y='640'/>`, which makes it the mode Hyprland calls
"preferred". Setting it live with `hyprctl eval` was tried first and lasted until the first
`hyprctl reload`, which agents run to apply their own edits. Writing it to `monitors.lua`
would change the file the monitor tasks ask the agent to edit. A clone made with
`tools/clone-test-vm.sh` inherits the setting. A VM built fresh with
`tools/make-test-vm.sh` does not, so add it to the domain before its first typed run.
The prompt is typed with `wtype`, Return submits it, and the harness's session record says
when the turn is over. A `grim` screenshot is kept per case under `skillbench/data/shots/`.
Everything happens inside the guest over ssh, because the container has no libvirt access.
Twelve things here were each found by getting them wrong:

- **Never feed `wtype` from stdin.** `wtype -` on wtype 0.4 drops every character that first
  appears after the first chunk it reads, at any typing speed. A prompt arrived as "esole it.
  he lie configuration" for "Resolve it. The live configuration". Pass the text as one
  argument, read from a file on the VM.
- **Match the window by app id, never by title.** pi retitles its window to `π - <user>`
  and opencode to the session title.
- **Guard focus before the text and again before Return**, and treat a failed guard as an
  error. The runner also compares the prompt against the user message the harness recorded,
  and records an error on any difference.
- **`restore` puts Hyprland into emergency mode.** Removing `~/.config/hypr` for the instant
  before tar restores it makes Hyprland reload a missing config, and it then has no binds
  and shows a red banner until the next reload. `VM.restore` now runs `hyprctl reload`
  afterwards. Headless runs had the same state on every case and nobody could see it.
- **Both pi arms pass `--no-skills`**, and the skill arm adds `--skill <bundle>`. Omarchy
  links its own skills into `~/.pi/agent/skills`, and on 4.5 into `~/.claude/skills` as well
  as `~/.agents/skills`, so the typed opencode arm clears both of those directories.

- **`--no-skills` does not hide the skills on disk.** In run 105 a no-skills session read
  `/usr/share/omarchy/default/agents/skills/omarchy-make-app/SKILL.md` with `cat` and followed
  it. Since 2026-12-02 the runner mounts an empty tmpfs over that directory for every typed case
  on an arm that is not `stock` and removes it when the case ends. Typed runs before 114 did
  not, and are a different series on any task a stock skill covers.
- **Chromium has no WebGL on the VMs without three flags.** `tools/provision-bench-vm.sh`
  writes `--enable-unsafe-swiftshader`, `--ignore-gpu-blocklist` and `--use-angle=swiftshader`
  to `~/.config/chromium-flags.conf`. Without them every three.js game shows a "no 3D" screen
  and the game checks in `omarchy-agentic-stock-skills` fail on the shipped games too.
- **A turn can fail to end in two ways, and both used to cost the full time limit.** An agent
  starts a game, an app or a server in the foreground and waits on a command that never returns,
  or the model repeats one tool call, or rotates through a few. Since 2026-12-03 the runner looks once a minute and ends
  the case on either (`stall_reason` and `loop_reason` in `skillbench/app/vm.py`), recorded as
  `agent stalled, ended after Ns` with the command. The rotation rule (the last 32 tool calls are 6 or
  fewer different calls) was added after run 134, where qwen3-coder cycled four `echo` calls
  for ten minutes, so runs before 135 could spend the full limit on that shape. A third rule
  ends a case when 28 of the last 32 calls only print text, after run 141, where the same model
  announced a finished task with a differently worded `echo` 100 times. The watch script also
  missed a command that had replaced its shell (`xdg-open`, `./lapse`) until run 141. A case that sits idle is not evidence of
  slow inference: read the model server's log for requests before concluding that.
- **The restore step can lose a race, and one loss voids a whole run.** In runs 193 and 203 one
  case of 72 ended on `rm: cannot remove '.local/state/omarchy': Is a directory`, after the three
  retries in `VM.restore`, and `round` ran each 72 case bench again. It is not fixed. The
  2026-12-04/05 journal entry has what is known.
- **One queue at a time.** Two scripts that each start runs put two runs on the same VMs, and
  both type into the same windows. Runs 110 to 113 were lost that way. Check
  `select id from bench_run where status='running'` before starting anything.
- **Clear the desktop before every case** (`VM.clear_desktop`). Agents leave things on
  screen. In run 59 one tested its new keybinding by sending keys itself, which opened
  terminals and left Omarchy's System menu holding focus, and the next two cases on that VM
  could not be typed. The menu is a layer, an Escape key did not close it, and
  `omarchy-shell shell hide omarchy.menu` does.
- **Reset the VMs before a run that is going to be cited.** The baseline every case is
  restored to is a tar taken at run start, so whatever an earlier session left in the
  restore paths becomes the starting state. Run 59's `binding-user-tree` scored 3 of 3 on
  all four arms because the binding was already there from a demo that afternoon.
- **Do not change the screen mode while `omarchy-theme-set` is still switching.** That
  sequence hung Hyprland on test2 on 2026-11-30, likely the same hang that took test2 and
  test4 out during run 59. `hyprctl` stops answering and only a reboot recovers the VM.
  Every `hyprctl eval` that sets a mode runs under `timeout`.

**A harness that runs out of time is halted, not left running.** The window stays open between
turns, and a harness that hit the time limit has not finished its turn. In run 89 a pi session on
test2 kept calling tools for minutes after its case was recorded as a timeout, and it shared the
model server's one slot with the next case on test1, so both were void. `VM.halt_harness` sends
Escape, which aborts the turn in pi and in opencode, and then stops every process in the
terminal's session. Any earlier typed run that contains a timeout may carry the same contention
in the cases after it.

**test4 runs on nexus1 since 2026-11-30.** The workstation has 31 GiB of RAM, and four 4 GiB
VMs beside a loaded 27B model left 1 GiB available with 8 GiB in swap. nexus1 has room for
one VM and no more: it has 15 GiB and also runs the `substrata` VM, and it had 3 GiB
available with test4 up. What differs for a VM there:

- It is on nexus1's LAN bridge `br0`, so its address is a LAN DHCP lease, `172.20.20.85` when
  it was moved. Nothing reserves that address. `~/.local/share/opinionated-omarchy/remote-vms`
  tells the VM scripts where it is, and `SB_VMS` carries the same address.
- It reaches Ollama at the workstation's LAN address, set per VM in `SB_VM_OLLAMA_HOSTS`. The
  workstation's `ufw` allows that one address to port 11434.
- nexus1's QEMU has no virtio display device and no TPM emulator, because the
  `qemu-hw-display-virtio-vga` and `swtpm` packages are not installed there. The domain uses
  the standard `vga` model, which still honours the 1260x640 resolution, and has no TPM.
- Its CPU is a Ryzen 7 2700, so **test4's timings are not comparable** with the other three.
  The machine-state grades are.
- The workstation still has a `opinionated-omarchy-test4` domain, shut off, and its golden
  image. Do not start it while the nexus1 copy is in use: both have the same name and MAC.
  The same holds for `opinionated-omarchy-test3` since 2026-12-03.
  `tools/view-test-vms.sh` skips starting a VM listed in `remote-vms`.

**test3 runs on nexus2 since 2026-12-03.** nexus2 has the same Ryzen 7 2700 as nexus1 and 15 GiB
of RAM, so both qwen3-coder arms now run on matching CPUs and both Inkling arms stay on the
workstation. It differs from the nexus1 setup in one way: nexus2 has no LAN bridge, so the domain's
interface is macvtap (`<interface type='direct'>` on `enp3s0`, mode `bridge`). The VM takes a LAN
DHCP lease, `172.20.20.7` when it was moved, and nothing reserves it. A macvtap guest cannot reach
its own host, which nothing here needs. libvirt, `qemu-base` and `edk2-ovmf` were installed on
nexus2 that day, the pool is `/srv/vms`, and the domain definition is a copy of test4's from
nexus1, so it has the `vga` video model and no TPM. test3 kept its MAC address and host keys. The
workstation's `ufw` allows `172.20.20.7` to ports 8081 and 11434.

**Inkling 2 Mini runs under llama.cpp, not Ollama.** Ollama's runner for
`inkling-2-mini:26b-a5b` failed on this machine on 2026-11-22 for want of the header
`cuda/std/tuple`. The model that works is `/srv/games-bulk/gguf/Inkling-2-Mini-IQ4_NL.gguf`
under the operator's llama.cpp build, as the user unit `llama-inkling.service`. The bench
uses a copy of that unit, `llama-inkling-bench.service`, which differs only in listening on
every interface so the VMs can reach port 8081. `ufw` allows that port from the VM bridge
and from test4's address and nowhere else. `SB_OPENAI_MODELS` names the model, its port and
its context to the runner, which gives pi and opencode a provider called `hostllm` for it.
**qwen3-coder runs under llama.cpp too, since 2026-12-01.** Ollama 0.40.17's own qwen3-coder
tool-call parser closes the stream on some `write` and `edit` calls (ollama/ollama #14834 and
#18563, both open), and pi then loses the turn at the step the benches grade. The user unit
`llama-qwen3coder-bench.service` serves the same GGUF, the blob behind Ollama's
`qwen3-coder:30b-56k` tag, on port 8081 with that tag's context and sampling, under the alias
`qwen3-coder-30b-56k-llamacpp`. It conflicts with the Inkling units, which use the same port.
Runs of this model before run 98 used Ollama and are a different series.
**Both units run llama.cpp b12864 since 2026-12-03**, built in `~/Projects/llama.cpp`, with the
b12651 binaries kept in `build/bin-b12651`. On Inkling the newer build decodes about a third faster
and reads a 38.6K prompt three times faster, and qwen3-coder measured the same on both. The Inkling
bench unit passes `-c 98304 -ub 1024 -fa on` with a q8_0 KV cache under the alias
`inkling-2-mini-96k-low`, which takes 19.8 GiB. Runs under `inkling-2-mini-56k-low` used b12651 and
are a different series. Omarchy's DFlash2 drafter for Inkling was measured and left out: it costs
2.1 GiB and slowed decode after a long prompt. The measurements are in the 2026-12-03 journal entry.
**The 3090 holds one model, and nothing in the bench switches servers.** Before an Inkling
run, unload Ollama's model (`ollama stop <tag>`) and start the unit. Before an Ollama run,
stop the unit. The unit refuses to start while Ollama has a model loaded.

**Inkling's reasoning effort defaults to high, and the bench runs it at low.** Its chat
template sets `reasoning_effort` to 0.9 when the client sends none, and pi sends none,
because its provider entry here declares that the server does not support the field. The
first Inkling run (65, recorded as `inkling-2-mini-64k`) therefore ran at high effort: one
pi case took 945 seconds and 3.0 million input tokens. The bench unit now passes
`--reasoning-effort low` and uses the alias `inkling-2-mini-64k-low`, so the two settings
are separate series. Sampling follows the GGUF's own metadata: temperature 1.0, top-p 1.0,
top-k 50. The vendor's model card gives no lower temperature. It does warn that the model
can loop in its reasoning, recommends limits on output tokens and agent turns, and says the
minimum effort does not fully disable reasoning.

**Keep all four screens on, always.** The operator's rule since 2026-11-30: coming to the
screen and finding a VM dark, locked or disconnected is a failure of the setup. Three things
enforce it. Before every case the driver calls `omarchy-shell idle disable`, the shell's own switch,
because the `stay-awake` state file alone is not enough: after a restore replaces
`~/.local/state/omarchy` the shell stops seeing that file, and `omarchy-shell idle status`
is the only honest answer to whether a VM will lock. It also marks
the screensaver off and wakes the display. `SB_TYPED_SKIP_TASKS` leaves
`idle-lock-not-hypridle` out of typed runs, because its purpose is to lock the screen. And
`tools/gliff-keepalive.sh`, run by the user unit
`opinionated-omarchy-gliff-keepalive.service`, clicks the tab of any gliff window whose VM is
up with no gliff session, which is the state every VM reboot leaves. A new test or seed that
turns on the screensaver, the lock or display power-off does not belong in a typed run.

**Run the idle-lock work last.** `omarchy-agentic-published-wrong` goes last in a suite, and
`idle-lock-not-hypridle` is the last task in it. Its seed restores the stock `shell.json`,
which re-enables Omarchy's idle lock, and a VM then locks while it waits its turn. The
driver unlocks a locked VM before each case by typing the test password, but a locked VM
shows nothing to a watcher, so the order keeps the screens up for everything else.

**Before a typed run, and during one.** `tools/bench-preflight.py` exists because the operator
kept finding faults on screen in the middle of runs. Use it every time:

```sh
tools/bench-preflight.py check --fix --model <alias> --shots <dir>   # then LOOK at <dir>/sheet.jpg
tools/bench-preflight.py canary        # one real typed case per VM of the loaded model, about a minute
tools/bench-preflight.py watch         # one line per event until the run ends
tools/bench-preflight.py status        # one snapshot
tools/bench-preflight.py stop <run>
tools/bench-preflight.py round --state <file>   # a whole round with nobody watching
python3 -m unittest discover -s tools/tests
```

**`round` is how a round is run since 2026-12-03, and it needs nobody watching.** The first
round of the one-model-per-VM layout was started by a shell script that stopped at the first
failed check, and a person had to restart it four times in two hours. `round` does what that
person did. For each model it starts the model's unit, and for each bench it resets the model's
VM to its golden image, runs `check --fix`, runs the canary once per model, starts the run and
watches it. It stops a run when no case has finished for the case limit plus ten minutes, when a
VM ends three cases in a row on a setup error, when a VM or the model server stays down, and it
restarts the container if the runner does not stop. A run counts when it ended as `done` with
every case and no case ended on a typing, seed, VM or connection error. A case the runner ended
on a loop, a stall or the limit is the model's behaviour and counts. A bench that does not count
is reset and run once more, and after that the round goes on to the next bench. It holds the
queue lock, so two rounds cannot type into the same windows. The state file records which run
counts for each model and bench, so starting it again resumes. Run it as a user service so it
outlives the session that started it, and read the summary at the end of its log:

```sh
systemd-run --user --unit=opinionated-omarchy-round --collect \
  -p StandardOutput=append:<log> -p StandardError=append:<log> -p Environment=PATH=$PATH \
  tools/bench-preflight.py round --state <file> [--models a,b] [--benches x,y] [--repeats N]
```

Resetting before every bench costs about two minutes each. It is there because the twelve
stock-skills tasks leave apps, themes and widgets all over a machine: after run 141 test4 had no
desktop shell and an altered packaged directory. `tools/golden-test-vm.sh` resets test3 and test4
on their own hosts, which it reads from `~/.local/share/opinionated-omarchy/remote-hypervisors`,
one `<number> <ssh host> <pool directory>` per line. The runner also restarts a dead desktop
shell before each case and records `desktop_shell` on the case when it had to.

`check` makes about 130 checks on the bench app, the container, the model server, the viewer
windows and each VM, and `--fix` repairs what it can: the mirror terminal, a wrong theme, stray
windows, a locked session, idle timers, a dock or a see-through bar, a stale mount over the stock skills, a missing or
disconnected viewer, viewers on the wrong workspace or out of the standard layout (two by two for
four VMs, side by side for two), and a container
older than `compose.yaml` or the app code. Login notifications are dismissed on every pass, because
the shell has no call that counts them. The grid order is the order of `SB_VMS`: test1 and test2 on
the top row, test3 and test4 below. `canary` runs the `preflight-canary` bench through the real
runner, so it tests the seed, the typing, the model and the grader, and it fails only on a setup
error. A turn the runner had to end is printed as a note. Run `watch` under the Monitor tool and act
on what it prints: it reports a case that ended on a typing, seed or VM error, three errors in a row
on one VM, a second run, a model server that is down or holds the wrong model, a locked or frozen
VM, a disconnected viewer and low memory on the workstation, each once when it starts and once when
it clears. **When the operator points at something on a screen, add a check for it here**, with a
fix if there is one and a case in `tools/tests/`.

Three things the first day of it found, 2026-12-03. `tools/gliff-keepalive.sh` only ever handled
the first viewer window in its list, because the `ssh` inside its `while read` loop consumed the
rest of the list from stdin. Both calls now pass `-n`. A viewer started from an agent's shell dies
with that shell unless it is started in its own session, which `bench-preflight.py` does and
`tools/view-test-vms.sh` does not. And qwen3-coder repeats one tool call after a task whose prompt
ends in "Then stop.", so the canary's prompt does not say that.

**Watching.** `tools/view-test-vms.sh` opens one gliff window per VM. The project's gliff
client is separate from the operator's personal one: each window runs with its own
`XDG_CONFIG_HOME` under `~/.local/share/opinionated-omarchy/gliff-xdg/`, because gliff
reopens a tab for every machine its config lists and would otherwise connect each window to
every VM. It passes `--no-clipboard`, because the agent under test controls the VM. gliff
0.4.x sets no GTK application id, so each launch is its own process. Read the installed
version's source again before relying on that after a gliff update. `--vnc` opens the QEMU
console, which is the only view of a boot or a broken session.

**The display standard**, set by the operator on 2026-11-30. Each VM is a stock Omarchy
desktop with the bar on, nothing tiled across it, and the theme in the table above.
`tools/standard-desktop.sh` applies it. Two workstation layouts are standard:

- **Two VMs** side by side on one workspace, each a tall 1260x1340 screen. This is the one
  in use since 2026-12-04.
- **Four VMs** in a two by two grid on one workspace.
- **Terminal and two VMs**: a terminal at full height on the left and two VMs stacked on
  the right. This one was named by the operator and has not been set up or tested.

Between its turns a VM keeps its last harness window open, so a watcher sees the previous
case and not an empty desktop.

### The chat lane can run against a cloud gateway, and the terrain there is hostile

Set `SB_CHAT_BASE` to an OpenAI-compatible endpoint and export a token; unset, it posts to
Ollama and nothing changes. **Read [skillbench/ZEN.md](skillbench/ZEN.md) before running
anything against it.** Six behaviours there will corrupt a run without failing, and the
worst two are not gateway-specific:

- **Half the reachable models return no `content`**, putting the answer in
  `message.reasoning`. Reading content alone scores them zero at status `ok`.
- **`options{}` was never applied, on Ollama either.** Generation parameters sat in an
  Ollama-native object that the `/v1` endpoint ignores, so no chat-lane run has ever used
  the temperature its spec asked for, including the +29.3 pt baseline. Both arms of every
  paired run were equally affected, so past comparisons stand, but a run made after the fix
  is not comparable to one made before it.

**The Zen key cannot be scoped**, so blast radius is handled here: environment only, never
a spec field or an argument, and never copied onto a test VM. When the agentic lane goes
cloud it gets a header-injecting relay on the host rather than a key on a disposable
machine that the agent under test controls.

**API calls bill the pay-as-you-go balance per token**, confirmed by watching the balance
move. Go's request-per-5-hour caps govern its own routing and do not cover this endpoint,
so tokens are the scarce resource and output is priced three to five times input. Price a
run before launching it with `skillbench/tools/estimate_cost.py`: one 2-task bench at 31
repeats is $0.17 on the cheapest paid model and $3.35 on `kimi-k3`. The agentic lane is
still unpriced, because the runner invokes `pi` without `--mode json` and has never
recorded turns per case.

### What the local models can actually do: check before designing a bench around them

Three independent gates decide whether a model can be measured on the agentic lane at
all, and they fail in different ways. `skillbench/tools/probe_models.py` reports the two
that are static; only a run answers the third. The full ladder, and which models sit
where, is [skillbench/MODELS.md](skillbench/MODELS.md). **Read it before concluding a
bench is too easy**, because "no lift" and "the model cannot drive the loop" look
identical in the score column.

The host settings that make any of it reproducible are on the **ollama systemd unit**,
not in this repo, so they are easy to lose:

```sh
systemctl show ollama -p Environment      # OLLAMA_CONTEXT_LENGTH, KV cache type, ...
```

- **`OLLAMA_CONTEXT_LENGTH=32768`** is the number that matters, and it is a *server* default
  applied to every model whose tag sets no `num_ctx`. A tag built with `PARAMETER num_ctx`
  overrides it, which is the only way to get a larger window through `/v1`. Size such a tag
  until `/api/ps` shows 100% on GPU: on 2026-10-18 the 24B to 30B tags spilled 6 to 11% at 72K
  to 85K and fit at 56K to 64K, so the bench uses `devstral-small-2:24b-64k`,
  `mistral-small3.2:24b-64k`, `qwen3-coder:30b-56k` and `qwen3.8:27b-64k`. gemma4's runner
  misreports its size in `/api/ps`, so read `nvidia-smi` for it. Ollama's own default is 4096. `pi --list-models` on a VM
  cheerfully reports `128K`; that is pi's client-side belief and it is **cosmetic**,
  because pi talks OpenAI-compat (`/v1`), which has no way to set `num_ctx`. Trust the
  server, not the client. At 32K the `omarchy` skill body (~3.1k tokens) is about 10% of
  the budget and `omarchy-full` (~6.6k) about 20%.
- **`OLLAMA_KV_CACHE_TYPE=q8_0` and `OLLAMA_FLASH_ATTENTION=1`** keep the KV cache small
  enough that a 30B Q4 model fits. Without them the same model spills to CPU.
- **`OLLAMA_MAX_LOADED_MODELS=1`** is why the runner finishes an entire suite on one model
  before touching the next: interleaving would evict and reload weights every case.
- **The card is a 24 GiB RTX 3090, and the 30B class already uses ~20.2 GiB at 32K.**
  That is the real ceiling: a 32B model may not fit, and a model that does not fit does
  not fail cleanly. It spills to CPU and the case dies on the agent timeout, which reads
  as a capability failure rather than a memory one. Check with `curl -s
  localhost:11434/api/ps` while a case is running.

The prior measurements this was built against (911 graded cases from the lab's own bench,
on a byte-identical copy of `omarchy/SKILL.md`) are in
[research/bench/](research/bench/). That directory is hand-written and **not** generated:
`build_db.py` deletes every `*.md` in `research/docs/` on each build, so a hand-written
page cannot live there.

## Working with the corpus

```sh
cd research
python3 tools/ask.py "zoom screen share is a black rectangle"   # search by symptom
python3 tools/ask.py --tag nvidia --tag laptop --list           # filter by tag
python3 tools/ask.py --slug some-problem-slug -v                # exact lookup + sources
python3 tools/build_db.py                                       # rebuild DB + docs from JSONL
python3 tools/lint_corpus.py --check                            # no new known-bad shapes
./tests/run.sh                                                  # 31 tests, stdlib only
```

**The JSONL is authoritative; the `.db` and `docs/` are derived.** Edit the JSONL, then
re-run `build_db.py`. Never hand-edit the database or the generated markdown, because the
build deletes and regenerates both.

The two derived artefacts are treated differently by git, and the difference is the whole
of the process:

- **`data/problems.db` is not tracked.** It is a 4 MB binary that is rewritten in full on
  every build, so committing it would put a new multi-megabyte blob in history each time.
  A fresh clone has no index. `ask.py` exits with `no database at ... Run: python
  tools/build_db.py`, so nothing fails silently, but **build it once after cloning.**
- **`docs/*.md` is tracked.** The point of that directory is that a human or an agent can
  read a category page straight out of the clone with no Python and no build step. That
  only holds if it is in the clone.

Which gives one rule: **a commit that changes `data/problems.jsonl` must change
`research/docs/` in the same commit.** Run the build before you stage anything, and check
that nothing is left over:

```sh
cd research && python3 tools/build_db.py
git diff --exit-code research/docs/     # must be clean once the build output is staged
```

There is no refresh cadence, and inventing one would be dishonest about what this is. The
corpus is a dated snapshot, not a feed. Rebuild when the JSONL changes; re-run a harvest
workflow only when there is a reason, such as an Omarchy release that changes the
underlying facts. Every record has now been audited: the last 4 `unaudited` ones, which
the first auditors never returned a verdict for, were audited on 2026-09-06 and all four
needed correcting. The 16 `security` records harvested on 2026-09-18 were audited the same
day and **all 16 needed correcting**, which is the third time a batch has come back at
essentially 100%. Assume a fresh harvest is wrong until a second pass says otherwise, and
budget the audit as half the work rather than a formality. See [JOURNAL.md](JOURNAL.md).

Two ingest paths, and picking the wrong one destroys work:

- `tools/ingest.py` **replaces** the corpus from a full harvest result. Since 2026-10-03
  it refuses to overwrite a non-empty corpus without `--replace`.
- `tools/merge_gapfill.py` **extends** it in place, and also applies audit verdicts to
  records already in the corpus. Use this for incremental work, and for a
  `harvest-workflow.js` result too: given a payload with top-level `problems` it appends
  them, suffixes colliding slugs, and names likely duplicates without dropping them (O6).

`merge_gapfill.py` has one behaviour worth knowing before you point it at anything: when a
result carries an `audit` block for a category, **it walks every record in that category**,
not only the ones you meant to audit. Records with no verdict keep their existing status,
so this is safe *provided the verdict set is scoped to the slugs you intended*. A stray or
hallucinated slug silently overwrites an already-audited record. Scope the verdicts, and
dry-run against a copy before pointing it at `data/problems.jsonl`.

Every record carries an `audit_status` (`ok` / `corrected` / `unaudited` /
`gapfill-unaudited`) recording how much scrutiny it survived. Unaudited records are
flagged in both the CLI and the markdown. **Preserve that honesty**: if you add records,
mark their provenance rather than letting them blend in with audited ones. As of
2026-09-01 no record carries `gapfill-unaudited`; the status stays reachable because
`merge_gapfill.py` still assigns it when an audit agent dies.

**`audit_status: ok` means "matches its cited sources", not "true on Omarchy 4".** On
2026-09-06 and 2026-09-07 thirty-seven `ok` records were checked against what Omarchy 4
actually ships (this workstation, the `quattro` tree, the cited issues read in full) and
**all thirty-seven were wrong**: `mkinitcpio -P` with no presets, a fallback boot entry that does not exist, hooks
overridden by `omarchy_hooks.conf`, a two-subvolume chroot on a four-subvolume layout,
cited issues that did not support the claim. The brief that found them is
`research/tools/reaudit-brief.md`; hand it to one agent per one or two records with the
record JSON and an output directory. A verdict may carry `corrected_fix`,
`corrected_cause`, `corrected_symptom`, `corrected_danger`, `corrected_verify`,
`corrected_severity`, `corrected_frequency`, `corrected_title`, `checked_against`,
`sources` and `sources_remove`, and
`merge_gapfill.py` applies all of them (sources are appended, then any removals
applied, and a verdict that would leave a record with no source is refused). The
`severity`, `frequency`, `sources` and `sources_remove` keys were added on 2026-09-11
after the issue-harvest audit hit their absence, `checked_against` on 2026-09-17, and
`corrected_title` on 2026-09-18 when two security auditors judged a title wrong and wrote
the replacement into prose because the field did not exist. On 2026-09-19 the 4.0.4 re-check
found the fourth: an `ok` verdict sets `audit_status` to `ok` and replaces `audit_note`, so
re-confirming a `corrected` record would downgrade it and erase what its audit found. A
verdict may now carry **`status: "recheck"`**, which requires `checked_against`, keeps
`audit_status` and `audit_confidence`, extends `audit_note` rather than replacing it, and
still applies any `corrected_*` fields. Use it whenever a record is held against a newer
release. **That is four times the same gap has been found the same way.** An auditor who cannot express a correction writes it
into `reason`, where it is applied by hand or not at all, so when a verdict shape is
missing a field, add it with a test rather than hand-applying. Always:
assemble a payload scoped to the slugs you audited, dry-run on a copy, diff, and only then
merge. 82 `ok` records remain on one source pass. **The O3 re-audit is complete**: every one of
them that carried a `danger` and applied to Omarchy has now been through a second pass. The 8 that
still match `ok` plus `danger` are the two records that passed their re-audit and six the earlier
passes judged general Arch rather than Omarchy-specific. `gpu-drivers`, `apps-services` and `network` were all cleared on 2026-09-11,
52 records, of which **51 were wrong**, and `power-suspend` on 2026-09-12, 16 records, of which
15 were wrong and 1 was rejected as a problem that does not exist and rewritten by hand to say so,
and on 2026-09-13 `omarchy-theming`, `hyprland-config`, `wayland-compat`, `audio-input`,
`omarchy-core` and `display-monitors`, 59 records, of which 58 were wrong. The one that passed, `mt7921e-dead-after-suspend-aspm`,
still counts in that 69, because the backlog is defined by `audit_status: ok` and a record
re-audited and confirmed keeps it: the count will never reach zero, and the journal names which
records have actually been through the second pass.

A second provenance field, `cause_reconciled` (a date, or absent), exists because the
first harvest's auditors could rewrite only `fix`. A `corrected` record from that pass
could therefore keep a `cause` its own `audit_note` disproved. All 130 such records were
read on 2026-08-30 and the 22 that were genuinely wrong were rewritten from their notes.
A further 7 were stamped on 2026-09-01 by an audit of 28 gap-fill records, 12 more on
2026-09-06 by the audit of the last unaudited records, the first VM-found defect and a
re-audit of ten boot-kernel records against Omarchy 4, and 14 more on 2026-09-07 by the
re-audit of all 22 `pacman-aur` records, and on 2026-09-11 25 more by the audit of the 36
records harvested from the issue tracker, 11 more by the re-audit of the 14 `gpu-drivers`
records, 16 more by the re-audit of the 23 `apps-services` records and 12 more by the re-audit of
the 15 `network` records, and 10 more on 2026-09-12 by the re-audit of the 16 `power-suspend`
records and 1 by the hand-written rewrite of the rejected record, and on 2026-09-13 13 more by
the re-audit of the 15 `omarchy-theming` records 11 more by the re-audit of the 13
`hyprland-config` records 13 more by the re-audit of the 18 `wayland-compat` and `audio-input`
records and 10 more by the final 13 `omarchy-core` and `display-monitors` records, which made 177 by
this count when that pass ended. Later audits stamped more, and **308 records carry the stamp across
12 dates as of 2026-12-01**. **The disclaimer printed under the audit
note is conditional on this field** in both `ask.py` and the generated markdown. If you
reconcile more causes, set the field rather than editing the cause silently, or you
destroy the distinction between "checked and correct" and "never revisited".
`merge_gapfill.py` now sets it automatically whenever it applies a `corrected_cause`;
it did not always, and the consequences are written up in
[writeups/2026-09-01-merge-gapfill-silent-defects.md](writeups/2026-09-01-merge-gapfill-silent-defects.md).

### The record schema has one definition, and it is tested

Both corpus writers used to keep a **private copy** of the field list they project
records onto, so a field missing from that copy was dropped with no error and no
warning. `cause_reconciled` reached `schema.sql`, `build_db.py` and `ask.py` on
2026-08-30 and never reached `ingest.py`'s copy; the replace path would have thrown the
provenance away silently.

There is now one definition, in **[research/tools/corpus.py](research/tools/corpus.py)**,
and `ingest.py` and `merge_gapfill.py` both import it. Read that file before touching
either. Three rules it enforces:

- **`FIELDS` order is load-bearing.** It is the key order of all 790 lines on disk.
  Append; never reorder, or the next merge becomes a whole-corpus diff that hides the
  records actually touched.
- **`read_jsonl` / `write_jsonl` are the only ways in and out.** They pin `newline="\n"`
  and `encoding="utf-8"` in one place instead of at each call site.
- **An unrecognised key raises.** Harvest chaff the corpus deliberately drops
  (`cause_note`, `cause_extra`, `verify_note`) is enumerated in `WORKFLOW_ONLY`; anything
  else is an unfinished schema change and fails loudly.

Adding a field to the schema still touches **four** consumers (`schema.sql`,
`build_db.py`, `ask.py`, `corpus.py`), but two of those are now checked automatically.
`research/tests/` asserts `FIELDS` against `schema.sql` and against the live corpus, so
the 2026-08-30 mistake fails the suite instead of destroying data. Run it before
committing anything that touches the tooling:

```sh
cd research && ./tests/run.sh
```

## Domain facts that are load-bearing

Get these wrong and you will write fixes that break machines. They were all verified
against primary sources during the research and repeatedly caught stale advice.

- **The upstream repo is `omacom/omarchy`, renamed from `basecamp/omarchy`** (confirmed
  2026-09-07). The old name still redirects for `gh issue view` and for raw content URLs,
  but **GitHub's search API does not follow it** and returns a 422 validation error, so
  anything issue-searching must use the new name. Its default branch is `quattro`, not
  `master`: `master` is still the Omarchy 3 tree and several raw URLs 404 against it.
- **Omarchy 4 ("Quattro") is pacman-packaged at `/usr/share/omarchy`**, with state in
  `~/.local/state/omarchy`. It is *not* a git checkout at `~/.local/share/omarchy`;
  that was Omarchy 3, and most advice online still assumes it.
- **Hyprland 0.55+ deprecated hyprlang in favour of Lua.** Config is `hyprland.lua` using
  the `hl.*` API (`hl.bind`, `hl.monitor`, `hl.window_rule`). Old `hyprland.conf` syntax
  still works but is not what Omarchy 4 ships. The 0.54 wiki has the old syntax.
- **Direct `pacman -Syu` is blocked** on Omarchy by an ALPM guard; the supported path is
  `omarchy update`. Bypass for one transaction with `OMARCHY_ALLOW_DIRECT_PACMAN=1`.
- **`pacman -Sy <pkg>` alone is a partial upgrade** and a classic way to break a system.
  Always `-Syu`. Treat any fix containing bare `-Sy` as a defect.
- The Omarchy menu is **Super+Space**; Super+Alt+Space is the Apps menu.
- **Omarchy 4.0.5 puts `[omarchy]` above `[core]` in `/etc/pacman.conf`** (#14551), and its
  migration overwrites `/etc/pacman.conf.bak` while doing it. Three consequences, all found on
  2026-10-18. Anything that inserts text "above `[core]`" now lands inside `[omarchy]`, where
  `IgnorePkg` is ignored with a warning. Names in both repositories, Quickshell and Ghostty among
  them, now resolve to Omarchy's builds. And virtual providers resolve to `[omarchy]` first:
  `pacman -Sp --noconfirm steam` on test2, which has no NVIDIA hardware, picks
  `nvidia-580xx-utils` and `lib32-nvidia-580xx-utils`.
- **`hyprctl dispatch` takes Lua now, not a bare dispatcher name.** `hyprctl dispatch exec
  foo` fails on 0.56 with `')' expected near 'foo'`; the input is evaluated as
  `hl.dispatch(<your text>)`. Correct forms are `hl.dsp.exec_cmd("foo")` and
  `hl.dsp.dpms({ action = "on" })`. To launch a GUI app on a VM's session from ssh it is
  simpler to skip hyprctl entirely and set `WAYLAND_DISPLAY=wayland-1`.
- **`OMARCHY_PATH` is unset in a non-interactive ssh, still, on 4.0.4-1** (checked on test1
  on 2026-09-19 with `ssh <vm> 'echo $OMARCHY_PATH'`, which printed nothing). Every `omarchy`
  subcommand then fails with `find: '/themes/': No such file or directory`, so anything
  driving a VM over ssh must use a **login shell** (`bash -lc`). This is despite `~/.bashrc`
  line 2 sourcing `/usr/share/omarchy/default/bash/env-bootstrap` above the
  `[[ $- != *i* ]] && return` guard, under the comment "needed even for non-interactive
  shells". The likely reason is that bash does not read `~/.bashrc` for a command sshd starts
  on this build, which is a compile-time option. That part is not confirmed, and it does not
  change the advice. An earlier revision of this entry predicted the opposite from reading
  the file alone, which is the reason to check behaviour rather than infer it. `bash -lc` is the
  safe form. What is also confirmed:
  `/usr/share/uwsm/env.d/10-omarchy` sources `env-bootstrap` for the graphical session, so
  `systemctl --user show-environment` **does** carry `OMARCHY_PATH` there and user units started by
  that session see it (checked on 4.0.2-1 on 2026-09-11), and it is absent in a lingering or
  ssh-started user manager. This also catches tmux: a window inherits the tmux *server's*
  environment, and a server started by a systemd user unit has no profile sourced at all.
- **Omarchy 4's lock screen cannot be released headlessly, and it outlives its client.**
  It is an `ext-session-lock` surface drawn by `omarchy-shell` (Quickshell). `hyprlock` is
  not even installed. Its IPC exposes `lock()`, `status()`, `isLocked()` and deliberately
  **no `unlock()`**, so the only ways back in are typing the password (`virsh send-key`) or
  a rebuild. `pkill`ing the lock client makes it worse: the compositor stays locked with a
  stale frame, which `omarchy-hyprland-session-locked` documents as the case worth
  detecting (`LOCK` in `solitaryBlockedBy`). Prevention is the only real fix:
  `omarchy-toggle-idle stay-awake`, as `tools/provision-bench-vm.sh` does.
- **`omarchy-restart-shell` will RE-LOCK a session whose locker has died.** Found on 4.0.2-1 by the
  2026-09-13 re-audit of `omarchy-shell-bar-crash-loop`. It no longer merely refuses on a locked
  session: it sets `relock=1` and polls for 30 seconds until the session is secure again. So the
  obvious recovery for a stale lock, restarting the shell over ssh, hands you a fresh lock you
  still cannot release, and that is worse than the state you started in. This matters for the test
  VMs and the agentic lane, not only for a reader: never call it from a headless or ssh recovery
  path. The same audit found `~/.cache/quickshell/crashes` does not exist on a working machine and
  the Wayland-fatal path writes no report by design, so a crash recipe that starts by reading that
  directory starts at an empty one.

## Fetching sources

- **`opencode.ai/zen` rejects Python-urllib's default User-Agent** with a 403, while
  accepting any named one. Identify the tool rather than impersonating a browser;
  `probe_zen.py` sends `opinionated-omarchy-skillbench/1.0`. `httpx`, which the bench
  runner uses, is unaffected. Same shape as the next item: the request is fine and the
  client string is what gets refused.
- **`wiki.archlinux.org` sits behind Anubis anti-bot.** `WebFetch` returns "Access
  Denied". Use `index.php?title=X&action=raw` or `rest.php/v1/page/X`, or `curl` with a
  browser user-agent. Cite the canonical `/title/` URL regardless.
- **`wiki.hypr.land` is JS-only.** Fetch the markdown source from the
  `hyprwm/hyprland-wiki` repo instead (`content/...`), e.g. via the `gh` API.
- `gh` CLI is authenticated and works for GitHub API queries.

## Licensing

This repository is **MIT**, © 2026 TechLuddite ([LICENSE](LICENSE)). Third-party content is
enumerated in [NOTICE](NOTICE): the two vendored skill directories (MIT, © David Heinemeier
Hansson) and the site's two typefaces, Omarchy Font (MIT, © 2026 Mark Cuda) and Departure
Mono (OFL 1.1, © 2022–2024 Helena Zhang).

**Crediting is a separate obligation from licensing, and it is louder.** A licence file
beside a binary satisfies the licence. It does not credit anyone: nobody browsing the site
opens `docs/fonts/`, and nobody reading the README opens `research/assets/fonts/README.md`.
On 2026-09-13 Mark Cuda's font had been the first thing on every page of the site for ten
days while his name appeared nowhere a visitor or a README reader would see it. The rule
now, and the Substrata standard `attribution/crediting-third-party-work` in
`standards.engineering` is the governing version:

- Every third-party work that is visible in the product is credited **where it is
  visible**: the site footer names both type designers on every page and the front page
  carries a card per typeface, and the README's Credits section sits above the fold. Add a
  new asset and the credit lands in the same commit as the asset, in all of those places.
- A credit names the **person** and links to **their** upstream, not only the work and its
  licence. Use the name and link the creator asks for in their own README.
- Credit the chain: Omarchy Font's own README credits DHH and 37signals for the wordmark
  and CoSMiC cHiLD for the FIGlet original, so this project repeats those.
- `pages.yml` greps the built site for both designers' names and fails the build if
  either is missing. Extend that loop when a creator is added, never trim it.

**`skillbench/skills.yaml` lists bundle files explicitly rather than globbing a directory**,
which is what let a `LICENSE` be added to `omarchy/` and `diagnose-crash/` without moving a
single bundle sha. If you ever change it to a glob, adding any file to those directories
silently changes what was benched and invalidates the baseline comparison.

**Check the licence file, not the metadata.** GitHub's API reports **no licence** for
`basecamp/omarchy`; its `LICENSE` file is MIT. The same field claimed MIT for Departure
Mono, whose bundled licence is OFL 1.1. Twice now. Read the file.

## Writing

Everything written here follows the **`writing-and-responding`** skill
(`~/.grok/skills/writing-and-responding/`, symlinked into `~/.claude/skills/`, so
`Skill(writing-and-responding)` loads it). Load it before writing or editing prose in this
repo, including commit messages and PR bodies. The whole corpus was audited against it on
2026-09-03; a file that drifts back is a regression, not a style preference.

Three things are specific to this repo and are the ones that get got wrong:

- **`README.md` is public prose too**, the GitHub landing page rather than a site page. It
  says plainly that the skill is vaporware and jokes about it; that tone was chosen on
  2026-09-06 and is not a defect to tidy. Its numbers are checkable like every other
  number here, so recompute them when the corpus or the export changes, and retake
  `assets/readme/site.png` when the site's front page changes.
- **Eight documents are now PUBLISHED, not just tracked.** `opinionated-omarchy/README.md`,
  `research/README.md`, `skillbench/README.md`, `skillbench/RESULTS.md`, `skillbench/MODELS.md`,
  `skillbench/ZEN.md`, `JOURNAL.md` and the writeup are rendered onto the site by
  `build_site.py`'s `DOCS` table and linked from the front page's `Start Here` and
  `Reference and Logs` cards. Write them as public pages rather than as repo-internal
  notes. `md_doc` handles headings, paragraphs, lists, fenced and inline code, pipe tables,
  blockquotes, bold, italic, links and rules; anything else stays as escaped text rather
  than being dropped, so check a new construct renders before relying on it.
- **The public site's prose lives in `research/tools/build_site.py`, not in `docs/`.**
  `docs/` is deleted and regenerated on every build, so an edit there survives until the
  next `build_site.py` run and no longer. Same for `research/docs/*.md`, which
  `build_db.py` regenerates from the JSONL.
- **Do not restyle text this repo is reproducing rather than composing.** The skill's
  pass-through rule covers more here than usual, and altering any of it is either a
  licence breach or a misrepresentation:
  `omarchy/` and `diagnose-crash/` (upstream, and `omarchy/SKILL.md` must stay
  byte-identical), `research/assets/fonts/DepartureMono-LICENSE.txt`,
  `research/assets/fonts/OmarchyFont-LICENSE.txt` and every copyright
  notice quoting it, and the loose Hyprland wiki pages in `research/*.md` / `*.txt`.
  Code, fenced blocks, paths, commands and log output are exempt as usual.
- **Every number in prose here is checkable against the corpus, so check it.** Record
  counts, audit-status splits, source counts, bench and control counts, model counts.
  Compute them rather than copying a figure from a neighbouring file: the 2026-09-03 audit
  found the control count wrong in `CLAUDE.md`, a hardcoded `456` in the site's meta
  description, a bullet list of three introduced as "two ways", and a `README` recipe
  naming the workflow that does the opposite of what it claimed.

**`research/data/problems.jsonl` has now been through the standard** (2026-09-13). It was the last
body of prose in the repo that had not been, and it took two passes: 1,366 em and en dashes across
335 records, then 613 semicolons and 183 spaced hyphens across 273. Both were done by agents in
batches with a mechanical verifier that refuses a batch unless every fenced block and inline code
span is byte-identical, no banned replacement was introduced, no significant token vanished and the
length did not swing. Every change went through `corpus.write_jsonl`, and `research/docs/` was
regenerated in the same commit.

**28 occurrences deliberately survive, and they are the pass-through rule working**, not misses:
6 dashes, 12 semicolons and 10 spaced hyphens. Each sits inside quoted source material (a GitHub
issue title, an Arch wiki or man page sentence, kernel documentation, a DMI string from
`rtw_pci_quirks[]`, the boot error `"UNEXPECTED INCONSISTENCY; RUN fsck MANUALLY"`) or inside
unbackticked syntax where the character is not punctuation (`COLORFGBG=15;0`, the portal list
`Screenshot;ScreenCast;GlobalShortcuts;InputCapture`, a Lua `package.path`, the sentence
`modprobe treats - and _ interchangeably`, the GitHub category `Bugs - DRM`). Reproducing a source
accurately outranks the punctuation rule. **Do not "finish the job" by rewriting these**, and if a
count ever reads zero, something has edited a quotation.

Two dashes also remain inside fenced code blocks, in shell comments. Code is exempt, so a future
pass over comments inside fences would be the only way to reach them, and it is not obviously worth
doing.

The skill's own checker, `scripts/check-writing.ps1`, needs PowerShell, which is not
installed on this machine. Until something replaces it, this is the mechanical check over
the audited set:

```sh
git ls-files '*.md' NOTICE research/tools/build_site.py \
  | grep -vE '^(research/(docs|raw|[a-z0-9]+\.md)|omarchy/|diagnose-crash/|research/bench/raw/)' \
  | xargs grep -n "—\|–"
```

The lowercase alternation is deliberate. It drops the loose Hyprland wiki pages
(`anim.md`, `binds.md` and the rest) while keeping `research/README.md`, which is a
published page, inside the check. Widening it back to `[^/]+\.md` excludes that page
again, which is how it went unchecked until 2026-09-18.

Every hit it returns as of 2026-09-18 is correct, and they are the only exempt shapes:
code fences in `CLAUDE.md` and `research/README.md`, an inline code span in `JOURNAL.md`,
the copyright ranges reproducing Departure Mono's OFL notice, and numeric ranges such as
`30–45 minutes` and `Runs 31–43`. Anything else the command prints is a regression.

## Conventions

- Never invent a source URL. A record cites only pages actually retrieved; `build_db.py`
  filters anything that isn't `http(s)://` and warns on records with no usable source.
- Fixes must be concrete: real commands, real paths, real config in fenced blocks. "Check
  your configuration" is not a fix and the audit rejects it.
- Fill `danger` whenever a fix can lose data, break boot, or cause a partial upgrade.
- **A `security` record is a disclosure.** Three gates, all three required, written out in
  [research/README.md](research/README.md) under "Security records and disclosure": the
  mechanism is already public and someone else made it public, the record says no more than
  its cited source, and the record gives a mitigation rather than a reproduction. A candidate
  that fails the first gate is reported privately and held unpublished, never written into
  the corpus or the journal. The gates key on what the record discloses, not on whose fault
  the defect is, because the common case in that category is a bad default upstream chose
  and a user can change. The governing standard is `disclosure/reporting-upstream` in
  Substrata's `standards.security` lane, which is restricted and was a draft reviewed by no
  person as of 2026-09-16, so say that when you rely on it. Read the code before believing an
  issue: two of the first fourteen candidates for this category were already fixed upstream
  while their issues stayed open.
- The corpus is research, not a warranty. Anything touching pacman, the bootloader,
  initramfs, or partitions deserves a confirmation against the cited source before it
  runs as root.

## Contributing upstream

The operator set this bar on 2026-10-19: **post only what adds something new and valuable to
upstream.** That means a fact the maintainers or other users do not already have, and one that
could help many people. Being first, or having something interesting to say, is not enough.
Sometimes our evidence earns a new issue or a PR. More often it earns a comment on someone else's
thread. Often it earns nothing upstream, and the right home for it is the corpus. Decide this before
drafting, and write the decision down either way. **The catalog of all upstream work is
[writeups/upstream/README.md](writeups/upstream/README.md).** It records every post, the status of
each thread, what was decided against and why, what was retracted, and the candidates still being
weighed. A finding we chose not to post gets a row there with its reason, and the journal keeps the
evidence, so nobody re-derives it later.

Ask three questions of every candidate:

- **Is it new?** Read the existing thread in full, including bot reviews and comments on merged PRs.
  If someone already posted the fact, ours adds nothing unless it changes a conclusion.
- **Who does it help?** Count the users who would ever hit it. Something that bites only a user who
  activated an optional hook and then switched channel is a corpus record, not an issue.
- **Does it change what a maintainer does?** Good contributions include a reproduction on a release
  they have not tested, a control that isolates the cause, a tested review of an open PR, or a
  correction to a wrong claim in a thread. Agreement, a "+1" or a restatement are not.

**Check upstream fresh every time, immediately before drafting.** The tracker moves daily, and a
check from the previous session is stale. The 2026-10-19 re-check, one day after the previous one,
found one item fixed and three with new threads. The check covers:

```sh
gh search issues "<terms>" --repo omacom/omarchy --limit 10        # issues AND PRs, open and closed
gh api repos/omacom/omarchy/issues/<n> --jq '.state,.updated_at'    # every thread we already cite
gh api "repos/omacom/omarchy/contents/<path>?ref=quattro"           # is it already fixed on the branch?
gh api repos/omacom/omarchy/compare/<fix-sha>...<release-tag>       # and has that fix shipped?
```

The last two matter because the shipped release and `quattro` diverge. A bug can be fixed upstream
and still be live on every machine running the release. For a bug like that we post nothing, and the
corpus says which release will fix it.

Then follow the method in the 2026-09-14/15 journal session. Reproduce on a test VM, never the
workstation. Run two independent adversarial reviews on different models, with the claim most likely
to be false named in the prompt. Name the drafting and reviewing models in the post. Send anything
with a security angle through HackerOne, not a public issue. **The operator decides what is posted.
A draft is not a post.** An agent posts only when the operator says so for that item, from the
TechLuddite account, signed "Posted by <model> on behalf of TechLuddite" with one line on how it was
reproduced and reviewed. Re-run the duplicate search immediately before posting. `writeups/upstream/` is in this public
repository, so a draft committed there is public before the operator has decided to post it. Commit
it only after it has been posted, or withheld on purpose like `05-WITHHELD.md`.

Reviewers outside Claude, as run on 2026-10-19. Each gets the draft, the literal test output, and
the claims most likely to be false:

- **Grok** (`grok -m grok-4.7 --reasoning-effort medium --prompt-file <f>`), run headless in an
  empty directory holding a copy of the draft. Allow only read-only `gh` and file reads with
  `--allow "Bash(gh api *)"` and the like, and deny `Edit`, `Write` and shell chaining (`;`, `&&`,
  `>`, `$(`, `-X`, `-f`). `--always-approve` is refused by Claude Code's auto-mode classifier.
- **GPT** through Codex (`codex exec -m gpt-6-astra -c model_reasoning_effort=medium -s read-only
  --skip-git-repo-check -o <out> "<prompt>" < /dev/null`). The classifier also refuses a Codex
  sandbox with network, so fetch the cited source at its tags into the directory first and run it
  offline. Without `< /dev/null` Codex waits on stdin until the timeout. Build the prompt in a file,
  never with `sed` over text containing `#`, which once sent it an empty prompt.
- **Claude models** through the Agent tool with `model` set, which can use `gh` directly.

## Keeping the published results honest

**[skillbench/RESULTS.md](skillbench/RESULTS.md) renders to `results.html` on the public
site**, so every figure in it is a public claim rather than a note to ourselves. It is the
one document that goes stale by *doing work*: run a bench and the export grows underneath it
while the page keeps quoting yesterday's totals.

**After any run the journal is going to cite:**

```sh
python3 skillbench/tools/export_results.py     # refresh the tracked export FIRST
python3 skillbench/tools/lift_test.py <run> [control]   # recompute, do not recall
cd skillbench && ./tests/run.sh                # asserts the page against the export
```

Five rules, and the first is the one that gets broken:

- **Every number comes from `skillbench/results/`, computed, never remembered.** The export
  is tracked precisely so a figure can be recomputed from a clean clone with no database and
  no container. If a number cannot be derived that way it does not belong on the page.
- **The totals line and the date are load-bearing and tested.**
  `test_published_results_totals_match_the_export` parses `**N runs, N cases, N graded
  assertions**` and compares all three against `results/*.jsonl`, and a second test requires
  an `as of YYYY-MM-DD`. Both fail loudly rather than letting the page drift; that is the
  same shape as `research/tests` asserting `FIELDS` against `schema.sql`.
- **Excluded results stay named.** The three chat-lane models dropped for `max_tokens`
  truncation are listed as excluded with a pointer to their contaminated *and* corrected
  figures. Silently removing a run that went wrong is how a bench starts flattering itself.
- **Keep the caveats attached to the number they qualify**, not in a footnote. Bench
  saturation, variant-correlated timeouts and small n are why a magnitude is or is not
  trustworthy, and a reader who takes the figure without them has been misled.
- **Say what is not claimed.** The page measures the *upstream* skill, not the corpus skill,
  which is unwritten; it involves no real users; and model figures are dated because
  providers retire them.

`pages.yml` triggers on `RESULTS.md` and fails the build if `results.html` goes missing, so
publishing is automatic once it is merged. Staleness is the failure mode to guard against,
not deployment.

## Regenerating the corpus

All three workflow scripts live in `research/tools/` and run via the `Workflow` tool
pointed at their `scriptPath`. **Pass the corpus root in `args`.** The path used to be
hardcoded to one developer's home directory, and a wrong root fails *inside an agent* as a
missing file rather than at launch:

```js
Workflow({ scriptPath: "research/tools/audit-existing-workflow.js",
           args: { root: "/abs/path/to/research" } })
```

`harvest-workflow.js` also needs `today: "YYYY-MM-DD"` in `args`. Argless `new Date()` throws
inside a workflow, and until 2026-10-04 that call sat in the script's final merge step, so the
next harvest would have died after its last agent finished. Since O6 every harvester reads the
existing records in its category first and returns only problems not already covered, and the
result goes through `merge_gapfill.py`, not `ingest.py`.

**All three now open every agent prompt by reading `research/tools/reaudit-brief.md`** (O2,
2026-09-06), so a harvester or auditor is held to what Omarchy 4 ships and not only to the
Arch wiki. Their audit schemas accept `corrected_fix`, `corrected_cause`,
`corrected_symptom`, `corrected_danger`, `corrected_verify` and `sources`. After any merge,
run `python3 tools/lint_corpus.py --check` before staging.

**They do different jobs and the difference is not obvious from the names:**

- `harvest-workflow.js`: full harvest from scratch, one harvester per category, each
  audited, plus a gap-fill pass. ~35 agents, expensive.
- `gapfill-workflow.js`: **harvests new records** against auditor-named gaps and audits
  only those new records. ~25 agents. Its `GAP_CATEGORIES` list drives the *harvest*
  phase; its only audit-existing path is Track A, hardcoded to `apps-services`.
- `audit-existing-workflow.js`: **audits records already in the corpus** and harvests
  nothing. Retarget by editing `BATCHES`. ~1 agent per 6-8 records.

Pick by what the records need, not by category. Records that exist but are unaudited need
the third script; pointing `GAP_CATEGORIES` at their category re-harvests the same topics
as `-2` suffixed duplicates and audits nothing that already exists. That mistake was
written into JOURNAL.md as the recipe for a whole session before anyone caught it.

These consume a lot of budget (the first harvest died partway through on a spend limit).
Check `/usage-credits` before launching, and prefer trimming a workflow's category list
over re-running everything. `resumeFromRunId` did **not** behave well here; see
[JOURNAL.md](JOURNAL.md).
