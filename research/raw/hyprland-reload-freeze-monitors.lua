-- See https://wiki.hypr.land/Configuring/Basics/Monitors/
-- List current monitors and supported resolutions with: hyprctl monitors all

-- Monitor scale is Hyprland's scale for the output. It sizes everything
-- Wayland-native, accepts fractions (1.6, 1.75), and applies immediately.
-- "auto" lets Hyprland pick per display.
local omarchy_monitor_scale = "auto"
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })

-- Configure a specific monitor.
-- hl.monitor({ output = "DP-2", mode = "2560x1440@144", position = "0x0", scale = 1 })

-- External DP-1 monitor: 1920x1080 @ 60Hz, to the right of the built-in display.
-- Applied automatically on every login (Hyprland loads this file at startup).
local built_in_display = "Virtual-1"
local has_built_in = false
for _, m in ipairs(hl.get_monitors()) do
  if m.name == built_in_display then has_built_in = true break end
end
local dp1_position = has_built_in and ("right-of-" .. built_in_display) or "auto"
local omarchy_dp1 = {
  output = "DP-1",
  mode = "1920x1080@60",
  position = dp1_position,
  scale = 1,
}
if has_built_in then
  hl.monitor(omarchy_dp1)
end

-- Portrait/rotated secondary monitor (transform: 1 = 90°, 3 = 270°).
-- hl.monitor({ output = "DP-2", mode = "preferred", position = "auto", scale = 1, transform = 1 })

-- GDK scale is GDK_SCALE, the factor GTK draws its own UI at. It's what
-- sizes X11/XWayland windows, which Omarchy leaves unscaled so they stay
-- crisp instead of being stretched by the compositor. GTK only honors whole
-- numbers, so use the nearest integer to the monitor scale, and restart an
-- app for a change to reach it.
local omarchy_gdk_scale = 2
hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))
