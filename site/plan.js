// Draws one level as SVG. Plan y runs away from the street, so the sheet has the street at the bottom.
import { area, alongWall, wallLength } from "./model.js";

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const n = (v) => +v.toFixed(3);

export function viewBox(b, depth) {
  return `${n(b[0])} ${n(depth - b[3])} ${n(b[2] - b[0])} ${n(b[3] - b[1])}`;
}

export function drawPlan(m, levelId, { specs = [], selected = null, ink = true } = {}) {
  const Y = (y) => m.depth - y;
  const pts = (list) => list.map(([x, y]) => `${n(x)},${n(Y(y))}`).join(" ");
  const hot = new Set(selected ? selected.elements : []);
  const cls = (base, id) => `${base}${hot.has(id) ? " hot" : ""}`;
  const out = [];

  for (const r of m.rooms.filter((r) => r.level === levelId)) out.push(`<polygon class="${cls("room", r.number)}" points="${pts(r.outline)}"/>`);
  for (const s of m.separations.filter((s) => s.level === levelId)) out.push(`<polyline class="sep" points="${pts([s.start, s.end])}"/>`);

  // Show the stair going up from this level; the top level shows the one arriving.
  const stair = m.stairs.find((s) => s.base === levelId) || m.stairs.find((s) => s.top === levelId);
  if (stair) {
    const treads = stair.risers - 1, end = stair.y_start + treads * stair.tread;
    for (let i = 0; i <= treads; i++) {
      const y = stair.y_start + i * stair.tread;
      out.push(`<polyline class="tread" points="${pts([[stair.x0, y], [stair.x1, y]])}"/>`);
    }
    const cx = (stair.x0 + stair.x1) / 2, up = stair.base === levelId;
    const tail = up ? stair.y_start + 0.4 : end - 0.4, tip = up ? end - 0.4 : stair.y_start + 0.4, d = up ? -0.5 : 0.5;
    out.push(`<polyline class="run" points="${pts([[cx, tail], [cx, tip]])}"/><polyline class="run" points="${pts([[cx - 0.35, tip + d], [cx, tip], [cx + 0.35, tip + d]])}"/>`);
  }

  for (const w of m.walls.filter((w) => w.level === levelId)) {
    const L = wallLength(w), t = m.wallTypes[w.type].thickness;
    const u = [(w.end[0] - w.start[0]) / L, (w.end[1] - w.start[1]) / L], v = [-u[1], u[0]];
    const at = (s, o) => [w.start[0] + u[0] * s + v[0] * o, w.start[1] + u[1] * s + v[1] * o];
    const quad = (a, b, o) => pts([at(a, -o), at(b, -o), at(b, o), at(a, o)]);
    const ext = w.type === "PARTY" ? 0 : t / 2;
    const low = w.height ? " low" : "";
    out.push(`<polygon class="${cls("wall" + low, w.id)}" points="${quad(-ext, L + ext, t / 2)}"/>`);
    for (const o of [...m.doors, ...m.windows].filter((o) => o.host === w.id)) {
      const s = alongWall(w, o.at), a = s - o.width / 2, b = s + o.width / 2;
      out.push(`<g class="${cls("opening", o.id)}"><polygon class="gap" points="${quad(a, b, t / 2)}"/>`);
      if (o.sill !== undefined) {
        out.push(`<polyline points="${pts([at(a, 0), at(b, 0)])}"/>`);
      } else if (o.kind === "slider") {
        out.push(`<polyline points="${pts([at(a, 0.1), at(s + 0.2, 0.1)])}"/><polyline points="${pts([at(s - 0.2, -0.1), at(b, -0.1)])}"/>`);
      } else {
        // Exterior doors swing into the house; interior ones to a fixed side of their wall.
        const mid = [m.width / 2, m.depth / 2], c = at(s, 0);
        const side = w.type === "INT" ? -1 : (mid[0] - c[0]) * v[0] + (mid[1] - c[1]) * v[1] >= 0 ? 1 : -1;
        const h = at(a, 0), open = at(a, side * o.width), shut = at(b, 0);
        out.push(`<polyline points="${pts([h, open])}"/><path class="swing" d="M${pts([open])} A${n(o.width)} ${n(o.width)} 0 0 ${side > 0 ? 1 : 0} ${pts([shut])}"/>`);
      }
      out.push("</g>");
    }
  }

  for (const r of m.rooms.filter((r) => r.level === levelId && r.name !== "Stair")) {
    // Long names wrap at the slash or space so they stay inside narrow rooms.
    const lines = r.name.length > 10 ? r.name.split(/(?<=\/) | (?!\/)/) : [r.name];
    const [x, y] = r.point, top = Y(y) - (lines.length - 1) * 0.45;
    lines.forEach((l, i) => out.push(`<text class="rname" x="${x}" y="${n(top + i * 0.95)}">${esc(l)}</text>`));
    out.push(`<text class="rarea" x="${x}" y="${n(top + lines.length * 0.95)}">${r.number} · ${Math.round(area(r))} sf</text>`);
  }

  if (ink && levelId === "L1") for (const s of specs) out.push(drawInk(s, selected, Y));
  return out.join("");
}

function drawInk(s, selected, Y) {
  const k = s.ink, curve = (p) => {
    const q = p.map(([x, y]) => [n(x), n(Y(y))]);
    return q.length === 3 ? `M${q[0]} Q${q[1]} ${q[2]}` : `M${q.map(String).join(" L")}`;
  };
  const parts = [];
  for (const [x, y, t] of k.text) parts.push(`<text x="${x}" y="${n(Y(y))}">${esc(t)}</text>`);
  for (const a of k.arrows || []) {
    const [px, py] = a[a.length - 2], [tx, ty] = a[a.length - 1];
    const ang = Math.atan2(ty - py, tx - px), wing = (d) => [tx - 0.8 * Math.cos(ang + d), ty - 0.8 * Math.sin(ang + d)];
    parts.push(`<path d="${curve(a)}"/><path d="${curve([wing(0.45), [tx, ty]])}"/><path d="${curve([wing(-0.45), [tx, ty]])}"/>`);
  }
  if (k.strike) parts.push(`<path d="${curve(k.strike)}"/>`);
  if (k.line) parts.push(`<path class="thick" d="${curve(k.line)}"/>`);
  if (k.cross) {
    const [x0, y0, x1, y1] = k.cross;
    parts.push(`<path d="${curve([[x0, y0], [x1, y1]])}"/><path d="${curve([[x0, y1], [x1, y0]])}"/>`);
  }
  const state = ["applied", "rejected", "done"].includes(s.status) ? " settled" : "";
  const sel = selected && selected.id === s.id ? " sel" : "";
  return `<g class="ink${state}${sel}" data-spec="${s.id}">${parts.join("")}</g>`;
}
