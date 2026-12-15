# Opinionated AI Shell Plugin

Companion Omarchy bar widget (`io.github.techluddite.opinionated`) for monitoring registered Opinionated AI dual-DB packs (`upstream.db` + `local.db`), checking for upstream updates on click or an opt-in interval, and launching the `Opinionated AI` desktop app.

## Install locally

```sh
rm -rf ~/.config/omarchy/plugins/io.github.techluddite.opinionated
cp -a "$(pwd)" ~/.config/omarchy/plugins/io.github.techluddite.opinionated
omarchy plugin validate ~/.config/omarchy/plugins/io.github.techluddite.opinionated
omarchy bar put io.github.techluddite.opinionated --section right
```

## Behavior

- **Bar icon:** Material Design database glyph tinted by worst health across all registered packs (neutral when healthy, accent when an upstream update or rebuild is pending, urgent if an install or hash check fails).
- **Left click:** opens the status popup listing every registered pack, per-pack install/update counts, opt-in auto-check interval (`Off`, `30m`, `6h`, `24h`, stored in SQLite `plugin-prefs.db`, disabled by default), manual **Check updates**, and direct launch into `Opinionated` or `opinionated --pack <id>`.
- **Right click:** refreshes local status immediately.

## Remove / Uninstall

Remove the plugin from the bar and uninstall it from `~/.config/omarchy/plugins/`:

```sh
omarchy bar drop io.github.techluddite.opinionated
omarchy plugin remove io.github.techluddite.opinionated
rm -rf ~/.config/omarchy/plugins/io.github.techluddite.opinionated
```
