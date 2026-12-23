// The demo's stand-in for Revit: applies typed edit steps to a copy of the model
// and reports what changed. Lengths are decimal feet, as in townhouse_spec.py.

const EPS = 0.02;
const clone = (o) => JSON.parse(JSON.stringify(o));
const openings = (m) => [...m.doors, ...m.windows];

export function ftin(ft) {
  const q = Math.round(Math.abs(ft) * 48) / 4; // nearest 1/4 inch
  const f = Math.floor(q / 12);
  const i = q - 12 * f;
  const frac = { 0.25: " 1/4", 0.5: " 1/2", 0.75: " 3/4" }[i % 1] || "";
  return `${f}'-${Math.floor(i)}${frac}"`;
}

export function area(room) {
  const p = room.outline;
  let a = 0;
  for (let i = 0; i < p.length; i++) {
    const [x0, y0] = p[i], [x1, y1] = p[(i + 1) % p.length];
    a += x0 * y1 - x1 * y0;
  }
  return Math.abs(a / 2);
}

export const wallLength = (w) => Math.hypot(w.end[0] - w.start[0], w.end[1] - w.start[1]);

export function alongWall(w, pt) {
  const L = wallLength(w);
  return ((pt[0] - w.start[0]) * (w.end[0] - w.start[0]) + (pt[1] - w.start[1]) * (w.end[1] - w.start[1])) / L;
}

function moveWall(m, id, dx, dy, touched) {
  const w = m.walls.find((x) => x.id === id);
  if (!w) throw new Error(`Wall ${id} isn't in the model.`);
  const old = clone(w);
  const half = m.wallTypes[w.type].thickness / 2 + EPS;
  const near = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) < EPS;
  const shift = (p) => [p[0] + dx, p[1] + dy];
  const lo = [0, 1].map((k) => Math.min(old.start[k], old.end[k]) - half);
  const hi = [0, 1].map((k) => Math.max(old.start[k], old.end[k]) + half);
  const onWall = (p) => p[0] >= lo[0] && p[0] <= hi[0] && p[1] >= lo[1] && p[1] <= hi[1];

  // Joined walls stretch to stay connected, as they do in Revit.
  for (const o of m.walls) {
    if (o.level !== old.level || o.id === id) continue;
    for (const end of ["start", "end"]) {
      if (near(o[end], old.start) || near(o[end], old.end)) { o[end] = shift(o[end]); touched.add(o.id); }
    }
  }
  w.start = shift(w.start); w.end = shift(w.end); touched.add(id);
  for (const o of openings(m)) if (o.host === id) { o.at = shift(o.at); touched.add(o.id); }
  for (const r of m.rooms) if (r.level === old.level) r.outline = r.outline.map((p) => (onWall(p) ? shift(p) : p));
  for (const s of m.separations) {
    if (s.level !== old.level) continue;
    for (const end of ["start", "end"]) if (onWall(s[end])) s[end] = shift(s[end]);
  }
}

// Openings must fit in their wall and not overlap each other.
function validate(m) {
  for (const w of m.walls) {
    const L = wallLength(w);
    const spans = openings(m).filter((o) => o.host === w.id)
      .map((o) => ({ id: o.id, a: alongWall(w, o.at) - o.width / 2, b: alongWall(w, o.at) + o.width / 2 }))
      .sort((p, q) => p.a - q.a);
    spans.forEach((s, i) => {
      if (s.a < 0 || s.b > L) throw new Error(`${s.id} doesn't fit in wall ${w.id}.`);
      if (i && spans[i - 1].b > s.a) throw new Error(`${spans[i - 1].id} and ${s.id} overlap in wall ${w.id}.`);
    });
  }
}

// All or nothing: throws, leaving the input untouched, if any step is invalid.
export function run(model, steps) {
  const m = clone(model);
  const added = new Set(), modified = new Set(), deleted = new Set();
  for (const s of steps) {
    if (s.action === "move") {
      moveWall(m, s.id, s.dx, s.dy, modified);
    } else if (s.action === "delete") {
      if (!openings(m).some((o) => o.id === s.id)) throw new Error(`${s.id} isn't in the model.`);
      m.doors = m.doors.filter((o) => o.id !== s.id);
      m.windows = m.windows.filter((o) => o.id !== s.id);
      deleted.add(s.id);
    } else if (s.action === "set_parameter") {
      const r = m.rooms.find((x) => x.number === s.id);
      if (!r) throw new Error(`Room ${s.id} isn't in the model.`);
      r.name = s.value; modified.add("room " + s.id);
    } else if (s.action === "change_type") {
      const o = openings(m).find((x) => x.id === s.id);
      if (!o) throw new Error(`${s.id} isn't in the model.`);
      o.width = s.width; modified.add(s.id);
    } else if (s.action === "create_wall") {
      m.walls.push({ id: s.id, level: s.level, type: s.type, start: s.start, end: s.end });
      added.add(s.id);
    } else throw new Error(`Unknown action ${s.action}`);
  }
  validate(m);
  return { model: m, added: [...added], modified: [...modified], deleted: [...deleted] };
}

// Plain sentences built from the steps themselves, so the text can't drift from the edit.
export function describe(model, step) {
  switch (step.action) {
    case "move": {
      const parts = [];
      if (step.dx) parts.push(`${ftin(step.dx)} to the ${step.dx > 0 ? "right" : "left"}`);
      if (step.dy) parts.push(`${ftin(step.dy)} toward the ${step.dy > 0 ? "rear" : "street"}`);
      return `Move wall ${step.id} ${parts.join(" and ")}. Its door and the walls joined to it follow.`;
    }
    case "delete": return `Delete window ${step.id}.`;
    case "set_parameter": {
      const r = model.rooms.find((x) => x.number === step.id);
      return `Rename room ${step.id}: “${r.name}” → “${step.value}”.`;
    }
    case "change_type": {
      const o = openings(model).find((x) => x.id === step.id);
      return `Change door ${step.id} from ${ftin(o.width)} to ${ftin(step.width)} wide.`;
    }
    case "create_wall": {
      const L = Math.hypot(step.end[0] - step.start[0], step.end[1] - step.start[1]);
      return `Add a wall ${ftin(L)} long, type “${model.wallTypes[step.type].name}”.`;
    }
  }
}
