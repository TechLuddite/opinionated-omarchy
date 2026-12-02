/**
 * bench-stats: session figures in the bottom row of pi.
 *
 * pi's own footer shows context use and tokens per second on the left and the model on
 * the right, with the middle of the row empty. This draws the same row with the middle
 * filled: how long the current prompt has been running, how many model turns and tool
 * calls it has taken, how many tool calls failed, how many requests ended in an error,
 * and the output tokens so far.
 *
 * ctx.ui.setStatus() would be the smaller change, but pi prints an extension status on a
 * second line under its footer. Putting the figures in the row itself needs
 * ctx.ui.setFooter(), which replaces the built-in footer, so this file redraws the two
 * things that footer showed. Tokens per second is measured here, as the last response's
 * output tokens over the time between its first and last stream event.
 *
 * It only reads events and draws the footer. It registers no tool, sends no message and
 * changes no entry, so the model's context is the same with or without it.
 */
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { truncateToWidth, visibleWidth } from "@earendil-works/pi-tui";

export default function (pi: ExtensionAPI) {
	let startedAt = 0; // ms, 0 while idle before the first prompt
	let endedAt = 0; // ms, 0 while a prompt is running
	let turns = 0;
	let tools = 0;
	let toolErrors = 0;
	let requestErrors = 0;
	let outputTokens = 0;
	let timer: ReturnType<typeof setInterval> | undefined;

	const clock = (ms: number) => {
		const s = Math.max(0, Math.floor(ms / 1000));
		return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
	};
	const count = (n: number) => (n < 1000 ? `${n}` : `${(n / 1000).toFixed(1)}k`);

	let redraw: (() => void) | undefined;
	let responseStart = 0;
	let tokPerSec = 0;

	function stats(theme: ExtensionContext["ui"]["theme"]): string[] {
		const running = startedAt && !endedAt;
		const elapsed = startedAt ? clock((endedAt || Date.now()) - startedAt) : "0:00";
		const parts = [
			theme.fg(running ? "accent" : "dim", elapsed),
			theme.fg("dim", `${turns} turn${turns === 1 ? "" : "s"}`),
			theme.fg("dim", `${tools} tool${tools === 1 ? "" : "s"}`),
		];
		if (toolErrors) parts.push(theme.fg("warning", `${toolErrors} failed`));
		if (requestErrors) parts.push(theme.fg("error", `${requestErrors} err`));
		parts.push(theme.fg("dim", `↓${count(outputTokens)}`));
		return parts;
	}

	function install(ctx: ExtensionContext) {
		if (!ctx.hasUI) return;
		ctx.ui.setFooter((tui, theme) => {
			redraw = () => tui.requestRender();
			return {
				dispose() {
					redraw = undefined;
				},
				invalidate() {},
				render(width: number): string[] {
					const dot = theme.fg("dim", " · ");
					// Left: what pi's own footer shows there.
					const usage = ctx.getContextUsage() as { tokens?: number | null; percent?: number | null } | undefined;
					const tokens = usage?.tokens ?? 0;
					const window = (ctx.model as { contextWindow?: number } | undefined)?.contextWindow;
					const pct = usage?.percent ?? (window ? (tokens / window) * 100 : undefined);
					let left = tokens < 1000 ? `${tokens}` : tokens < 10000 ? `${(tokens / 1000).toFixed(1)}K` : `${Math.round(tokens / 1000)}K`;
					if (pct != null) left += ` (${pct.toFixed(1)}%)`;
					if (tokPerSec) left += ` • ${Math.round(tokPerSec)} tok/s`;
					left = theme.fg("dim", left);
					// Right: the model.
					const m = ctx.model as { provider?: string; id?: string } | undefined;
					const right = theme.fg("dim", m ? `(${m.provider}) ${m.id}` : "no model");
					// Middle: as many figures as fit, dropped from the end when the row is narrow.
					const parts = stats(theme);
					const room = width - visibleWidth(left) - visibleWidth(right) - 4;
					while (parts.length && visibleWidth(parts.join(dot)) > room) parts.pop();
					const mid = parts.join(dot);
					const gap = Math.max(2, width - visibleWidth(left) - visibleWidth(mid) - visibleWidth(right));
					const before = mid ? Math.floor(gap / 2) : gap;
					const line = left + " ".repeat(before) + mid + " ".repeat(gap - before) + right;
					return [truncateToWidth(line, width)];
				},
			};
		});
	}

	function draw(_ctx: ExtensionContext) {
		redraw?.();
	}

	function stopTimer() {
		if (timer) clearInterval(timer);
		timer = undefined;
	}

	pi.on("session_start", async (_event, ctx) => {
		install(ctx);
		// pi 1.7.0 puts its own footer in place after this event, which undoes the call
		// above. Found by trial on 2026-12-02: the footer only held when set again later.
		setTimeout(() => install(ctx), 400);
	});

	pi.on("agent_start", async (_event, ctx) => {
		// A retry or a follow-up starts another low-level run inside the same prompt.
		if (!startedAt || endedAt) {
			startedAt = Date.now();
			endedAt = 0;
			turns = tools = toolErrors = requestErrors = outputTokens = 0;
		}
		stopTimer();
		timer = setInterval(() => draw(ctx), 1000);
		draw(ctx);
	});

	pi.on("turn_start", async (_event, ctx) => {
		turns++;
		draw(ctx);
	});

	pi.on("tool_execution_end", async (event, ctx) => {
		tools++;
		if (event.isError) toolErrors++;
		draw(ctx);
	});

	pi.on("message_start", async (event) => {
		if ((event.message as { role?: string }).role === "assistant") responseStart = Date.now();
	});

	pi.on("message_end", async (event, ctx) => {
		const m = event.message as { role?: string; stopReason?: string; usage?: { output?: number } };
		if (m.role !== "assistant") return;
		const out = m.usage?.output ?? 0;
		outputTokens += out;
		const took = (Date.now() - responseStart) / 1000;
		if (responseStart && out > 0 && took > 0.2) tokPerSec = out / took;
		if (m.stopReason === "error") requestErrors++;
		draw(ctx);
	});

	pi.on("agent_settled", async (_event, ctx) => {
		endedAt = Date.now();
		stopTimer();
		draw(ctx);
	});

	pi.on("session_shutdown", async () => stopTimer());
}
