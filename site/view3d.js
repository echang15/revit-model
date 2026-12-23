// Builds the townhouse in 3D from the same model data as the plan.
// Model (x, y, z-up) maps to three.js (x, z, -y).
import * as T from "./vendor/three.js";
import { alongWall, wallLength } from "./model.js";

const COLORS = { FDN: 0xaaaaa5, PARTY: 0xb9b4aa, EXT: 0x7d92a5, INT: 0xf1efe9, floor: 0xcaa776, slab: 0xb4b4ae,
  stair: 0xd8b880, roof: 0x4a4d54, door: 0x96613a, glass: 0x9fcfe6, hot: 0x2563c9 };

export function createView(host) {
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.append(renderer.domElement);
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(35, 1, 1, 400);
  scene.add(new T.HemisphereLight(0xffffff, 0x9aa0a6, 2.1));
  const sun = new T.DirectionalLight(0xffffff, 1.7);
  sun.position.set(-30, 50, 25);
  scene.add(sun);
  const controls = new T.OrbitControls(camera, renderer.domElement);
  controls.maxPolarAngle = Math.PI * 0.62;
  controls.minDistance = 20; controls.maxDistance = 160;
  const render = () => renderer.render(scene, camera);
  controls.addEventListener("change", render);

  let house = null;
  const mats = {};
  const mat = (name) => (mats[name] ||= new T.MeshLambertMaterial({
    color: COLORS[name], side: T.DoubleSide, transparent: name === "glass", opacity: name === "glass" ? 0.55 : 1 }));
  const lines = new T.LineBasicMaterial({ color: 0x2b3238, transparent: true, opacity: 0.35 });

  function add(geo, name, matrix) {
    if (matrix) geo.applyMatrix4(matrix);
    house.add(new T.Mesh(geo, mat(name)), new T.LineSegments(new T.EdgesGeometry(geo, 25), lines));
  }
  function box(x0, x1, y0, y1, z0, z1, name) {
    const g = new T.BoxGeometry(x1 - x0, z1 - z0, y1 - y0);
    g.translate((x0 + x1) / 2, (z0 + z1) / 2, -(y0 + y1) / 2);
    add(g, name);
  }

  function wall(m, w, hot) {
    const li = m.levels.findIndex((l) => l.id === w.level), base = m.levels[li].elevation;
    const t = m.wallTypes[w.type].thickness, L = wallLength(w);
    // Interior walls stop under the floor above; the others run past its edge.
    const above = m.floors.find((f) => f.level === m.levels[li + 1].id);
    const H = w.height || m.levels[li + 1].elevation - base - (w.type === "INT" && above ? m.floorTypes[above.type].thickness : 0);
    const ext = w.type === "PARTY" ? 0 : t / 2;
    const ops = [...m.doors, ...m.windows].filter((o) => o.host === w.id)
      .map((o) => ({ ...o, s: alongWall(w, o.at), z: o.sill || 0 })).sort((a, b) => a.s - b.s);

    const shape = new T.Shape();
    shape.moveTo(-ext, 0);
    for (const o of ops.filter((o) => o.z === 0)) { // doors notch the bottom edge
      shape.lineTo(o.s - o.width / 2, 0); shape.lineTo(o.s - o.width / 2, o.height);
      shape.lineTo(o.s + o.width / 2, o.height); shape.lineTo(o.s + o.width / 2, 0);
    }
    shape.lineTo(L + ext, 0);
    if (w.profile) {
      const top = w.profile.slice(2).map(([y, z]) => [Math.abs(y - w.start[1]), z]).sort((a, b) => b[0] - a[0]);
      for (const [s, z] of top) shape.lineTo(s, z);
    } else { shape.lineTo(L + ext, H); shape.lineTo(-ext, H); }
    shape.closePath();
    for (const o of ops.filter((o) => o.z > 0)) {
      const p = new T.Path(), a = o.s - o.width / 2, b = o.s + o.width / 2;
      p.moveTo(a, o.z); p.lineTo(a, o.z + o.height); p.lineTo(b, o.z + o.height); p.lineTo(b, o.z); p.closePath();
      shape.holes.push(p);
    }
    const dir = new T.Vector3((w.end[0] - w.start[0]) / L, 0, -(w.end[1] - w.start[1]) / L);
    const up = new T.Vector3(0, 1, 0), nrm = new T.Vector3().crossVectors(dir, up);
    const place = (off) => new T.Matrix4().makeBasis(dir, up, nrm)
      .setPosition(w.start[0] + nrm.x * off, base, -w.start[1] + nrm.z * off);
    add(new T.ExtrudeGeometry(shape, { depth: t, bevelEnabled: false }), hot.has(w.id) ? "hot" : w.type, place(-t / 2));
    for (const o of ops) {
      const g = new T.BoxGeometry(o.width, o.height, 0.15);
      g.translate(o.s, o.z + o.height / 2, 0);
      add(g, hot.has(o.id) ? "hot" : o.sill !== undefined || o.kind === "slider" ? "glass" : "door", place(0));
    }
    if (w.type === "FDN") {
      const [x0, x1] = [w.start[0], w.end[0]].sort((a, b) => a - b), [y0, y1] = [w.start[1], w.end[1]].sort((a, b) => a - b);
      box(x0 - 1, x1 + 1, y0 - 1, y1 + 1, base - 1.4, base - 0.4, "slab");
    }
  }

  function update(m, levelId, selected) {
    if (house) { scene.remove(house); house.traverse((o) => o.geometry && o.geometry.dispose()); }
    house = new T.Group();
    const hot = new Set(selected ? selected.elements : []);
    const top = levelId === "ALL" ? m.levels.length : m.levels.findIndex((l) => l.id === levelId);
    const shown = (id) => m.levels.findIndex((l) => l.id === id) <= top;
    const elev = (id) => m.levels.find((l) => l.id === id).elevation;

    for (const w of m.walls) if (shown(w.level)) wall(m, w, hot);
    for (const f of m.floors) {
      if (!shown(f.level)) continue;
      const s = new T.Shape(); f.outline.forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y))); s.closePath();
      const t = m.floorTypes[f.type].thickness, g = new T.ExtrudeGeometry(s, { depth: t, bevelEnabled: false });
      g.rotateX(-Math.PI / 2); g.translate(0, elev(f.level) - t, 0);
      add(g, f.type === "SOG" ? "slab" : "floor");
    }
    for (const st of m.stairs) {
      if (!shown(st.base)) continue;
      const z = elev(st.base), rise = (elev(st.top) - z) / st.risers;
      for (let i = 0; i < st.risers - 1; i++) {
        box(st.x0, st.x1, st.y_start + i * st.tread, st.y_start + (i + 1) * st.tread, z + Math.max(0, i - 1) * rise, z + (i + 1) * rise, "stair");
      }
    }
    if (levelId === "ALL") {
      const r = m.roof, oh = r.overhang, z = (y) => r.base + (r.ridgeY - Math.abs(y - r.ridgeY)) * r.slope;
      const th = r.thickness * Math.hypot(1, r.slope), s = new T.Shape(), ys = [-oh, r.ridgeY, m.depth + oh];
      ys.forEach((y, i) => (i ? s.lineTo(y, z(y)) : s.moveTo(y, z(y))));
      [...ys].reverse().forEach((y) => s.lineTo(y, z(y) + th)); s.closePath();
      const g = new T.ExtrudeGeometry(s, { depth: m.width, bevelEnabled: false });
      add(g, "roof", new T.Matrix4().makeBasis(new T.Vector3(0, 0, -1), new T.Vector3(0, 1, 0), new T.Vector3(1, 0, 0)));
    }
    scene.add(house);
    render();
  }

  function frame(m, levelId) {
    const cut = levelId !== "ALL", z = cut ? m.levels.find((l) => l.id === levelId).elevation + 3 : 7;
    controls.target.set(m.width / 2, z, -m.depth / 2);
    const far = Math.max(1.15, 1.15 / camera.aspect);
    const off = cut ? [-22, 62, 40] : [-46, 26, 58];
    camera.position.set(m.width / 2 + off[0] * far, z + off[1] * far, -m.depth / 2 + off[2] * far);
    controls.update(); render();
  }

  function resize() {
    const { clientWidth: w, clientHeight: h } = host;
    if (!w || !h) return;
    camera.aspect = w / h; camera.updateProjectionMatrix();
    renderer.setSize(w, h); render();
  }
  new ResizeObserver(resize).observe(host);
  resize();
  return { update, frame };
}
