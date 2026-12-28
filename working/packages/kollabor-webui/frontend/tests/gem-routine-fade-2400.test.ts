import { expect, it, vi } from "vitest";
import { gemEngine } from "../src/components/gems/gem-engine";
import { ACTIVITY_OF, ROUTINES, ROUTINE_MODES } from "../src/components/gems/gem-routines";
import type { FaceFrame } from "../src/components/gems/gem-face";

function canvas() {
  const calls: number[] = [];
  const stack: number[] = [];
  const state: Record<string, any> = {
    globalAlpha: 0.5, font: "10px sans-serif", lineWidth: 1,
    save() { stack.push(state.globalAlpha); },
    restore() { state.globalAlpha = stack.pop() ?? state.globalAlpha; },
  };
  const paints = new Set(["fill", "stroke", "fillRect", "strokeRect", "fillText", "strokeText", "drawImage"]);
  const ctx = new Proxy(state, { get(s, k: string) {
    if (k in s) return s[k];
    if (paints.has(k)) return () => calls.push(s.globalAlpha);
    if (k.startsWith("create")) return () => ({ addColorStop() {} });
    if (k === "measureText") return () => ({ width: 10 });
    return () => {};
  } }) as unknown as CanvasRenderingContext2D;
  return { ctx, calls };
}

function frame(ctx: CanvasRenderingContext2D, t: number, activity: FaceFrame["activity"]): FaceFrame {
  return { ctx, t, since: t, prev: activity, box: { x: 0, y: 0, s: 120 },
    anchor: { x: 0.5, y: 0.5, gap: 1.15, view: { x0: -0.2, x1: 1.2, y0: -0.3, y1: 1.1 } },
    shift: { x: 0, y: 0 }, look: { x: 0, y: 0 }, blink: 0, activity, style: "round", hat: "none",
    season: "none", rgb: [100, 120, 150], dark: false, talk: 1, desk: 1, atDesk: true,
    bubble: 1, big: true, seed: 2.1, still: false, lid: 0, mouthOpen: 0, leave: 0,
    deskSide: 1, laptopSide: 1, dual: 0, hands: { drawn: 0 }, keyHands: false } as FaceFrame;
}

it("preserves inherited opacity in every routine's drawings", () => {
  const violations: string[] = [];
  for (const mode of ROUTINE_MODES) for (const r of ROUTINES[mode]) {
    for (let u = 0; u <= 20; u += 0.05) {
      const { ctx, calls } = canvas();
      const c = { u, t: 100 + u, seed: 2.1, desk: 1 };
      const f = frame(ctx, c.t, ACTIVITY_OF[mode]);
      r.held?.(f, c); r.fx?.(f, c);
      if (calls.some((a) => a > 0.500001)) { violations.push(`${mode}/${r.id}`); break; }
    }
  }
  expect(violations).toEqual([]);
});

it("fades outgoing then incoming drawings without overlap on a routine change", () => {
  const engine = gemEngine as any;
  const draws: { name: string; alpha: number; u: number }[] = [];
  const old = { id: "old", held: (f: FaceFrame, c: any) => draws.push({ name: "old", alpha: f.ctx.globalAlpha, u: c.u }) };
  const next = { id: "next", held: (f: FaceFrame, c: any) => draws.push({ name: "next", alpha: f.ctx.globalAlpha, u: c.u }) };
  const list = ROUTINES.busy as any[];
  const before = list.slice();
  list.splice(0, list.length, old, next);
  const { ctx } = canvas();
  const avatar: any = { ctx, px: 120, near: 1, bob: 0, slide: 0, props: { size: 80 }, sparks: [],
    activity: "typing", prev: "typing", activitySince: 0, seed: 1, desk: 0, moves: {}, carry: {},
    routine: { mode: "busy", index: 0, since: 0, until: 10, last: { busy: 0 } } };
  const spies = [vi.spyOn(engine, "crownClip").mockReturnValue(null), vi.spyOn(engine, "paintLayer").mockReturnValue(null),
    vi.spyOn(engine, "drawGlints").mockImplementation(() => {}), vi.spyOn(engine, "auraPaint").mockReturnValue(null),
    vi.spyOn(Math, "random").mockReturnValue(0.5)];
  try {
    const draw = (t: number) => {
      draws.length = 0;
      avatar.play = engine.routineOf(avatar, "typing", t);
      const f = frame(ctx, t, "typing"); f.desk = 0;
      engine.paint2d({ avatar, frame: f, sx: 0, sy: 0, glow: 0, seat: { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0, vis: 1 }, stretch: [1, 1], faceScale: 1 }, {});
      return draws.slice();
    };
    expect(draw(9.9).map((d) => d.name)).toEqual(["old"]);
    const first = draw(10.1); expect(first.map((d) => d.name)).toEqual(["old"]); expect(first[0].alpha).toBeGreaterThan(0); expect(first[0].alpha).toBeLessThan(0.5); expect(first[0].u).toBeCloseTo(10.1);
    const middle = draw(10.3); expect(middle.every((d) => d.alpha < 0.001)).toBe(true);
    const second = draw(10.45); expect(second.map((d) => d.name)).toEqual(["next"]); expect(second[0].alpha).toBeGreaterThan(0); expect(second[0].alpha).toBeLessThan(0.5);
    const end = draw(10.7); expect(end.map((d) => d.name)).toEqual(["next"]); expect(end[0].alpha).toBeCloseTo(0.5);
  } finally { list.splice(0, list.length, ...before); spies.forEach((s) => s.mockRestore()); }
});
