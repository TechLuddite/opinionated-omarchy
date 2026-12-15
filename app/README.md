# Opinionated AI (Desktop App)

Standalone C++ and Qt 6 Quick desktop interface for browsing read-only Opinionated AI knowledge packs (`upstream.db`), managing writable local SQLite entries (`local.db`), creating linked overrides, clones, and notes from upstream records, and running hash/integrity checks and upstream updates.

Follows Omarchy's active theme (`colors.toml`, light and dark), Hyprland corner rounding, and language settings live, and supports multiple registered dual-DB packs via `~/.local/share/opinionated/registry.db`.

## Build, test, and install locally

```sh
cd app
./bin/test
cmake --install build --prefix ~/.local
```

Launch from the Omarchy app launcher (`Super + Space` -> `Opinionated AI`) or from a terminal:

```sh
opinionated                        # open default active pack
opinionated --pack omarchy         # open a specific registered pack
opinionated --tab maintenance      # open directly on Maintenance
```

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `1` / `2` / `3` | Switch between Upstream (RO), Local (RW), and Maintenance |
| `/` or `Ctrl+K` | Focus the search field |
| `Up` / `Down` | Move through the active list |
| `Ctrl+N` | Create a new local entry |
| `Ctrl+S` | Save the active local entry |
| `?` or `F1` | Show the shortcuts popup |
| `Q` or `Ctrl+Q` | Quit |
