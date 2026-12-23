import { run, describe } from "./model.js";
import { SPECS } from "./markups.js";
import { drawPlan, viewBox } from "./plan.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const PLAN_BOX = [-10.5, -2, 33.5, 43.5];
const LABEL = { open: "To review", approved: "Approved", rejected: "Rejected", applied: "Applied", done: "By hand" };

const base = await (await fetch("model.json")).json();
let state, view3d = null;

function fresh() {
  return {
    model: base, view: "plan", level: "L1", selected: "S4", preview: null, undo: [], message: null,
    specs: SPECS.map((s) => ({ ...s, status: "open", thread: [] })),
  };
}
const spec = (id) => state.specs.find((s) => s.id === id);
const approved = () => state.specs.filter((s) => s.status === "approved" && !s.manual);
const signature = () => JSON.stringify(approved().map((s) => [s.id, s.steps]));

// ---------------------------------------------------------------- drawing
function drawSheet() {
  const sel = spec(state.selected), is3d = state.view === "3d";
  const levels = base.levels.filter((l) => l.id !== "RF").map((l) => [l.id, l.name]);
  if (is3d) levels.push(["ALL", "Whole house"]);
  $("levels").innerHTML = levels.map(([id, name]) => `<button type="button" data-level="${id}" aria-pressed="${state.level === id}">${name}</button>`).join("");
  for (const b of $("views").children) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  $("inkToggle").hidden = is3d || state.level !== "L1";
  $("plan").toggleAttribute("hidden", is3d);
  $("three").hidden = !is3d;
  if (is3d) {
    $("caption").textContent = view3d ? "Drag to turn, scroll to zoom. The selected spec's elements are blue." : "";
    view3d?.update(state.model, state.level, sel);
  } else {
    $("plan").setAttribute("viewBox", viewBox(PLAN_BOX, base.depth));
    $("plan").innerHTML = drawPlan(state.model, state.level, { specs: state.specs, selected: sel, ink: $("ink").checked });
    $("caption").textContent = state.level === "L1" ? "Level 1, street at the bottom. Select a red note to open its spec." : "The markup is on Level 1.";
  }
}

async function show3d() {
  if (!view3d) {
    try {
      const { createView } = await import("./view3d.js");
      view3d = createView($("three"));
    } catch (e) {
      console.error(e);
      $("three").innerHTML = "<p>The 3D view couldn't start. It needs WebGL, which this browser has turned off or doesn't support. The plan view shows the same changes.</p>";
      return;
    }
  }
  view3d.frame(base, state.level);
}

// ------------------------------------------------------------------ specs
function closeup(s, ink) {
  return `<svg viewBox="${viewBox(s.box, base.depth)}" role="img" aria-label="${ink ? "Close-up of the markup" : "Same area in the model"}">${drawPlan(state.model, "L1", { specs: ink ? [{ ...s, status: "open" }] : [], selected: s })}</svg>`;
}

function changeText(s, steps = s.steps) {
  if (s.manual) return `<p>${esc(s.proposal)}</p>`;
  // An applied step describes itself against the model as it was before the apply.
  const m = s.status === "applied" ? s.appliedTo : state.model;
  return steps.map((x) => `<p>${esc(describe(m, x))}</p>`).join("");
}

function thread(s) {
  return s.thread.map((t, i) => {
    let card = "";
    if (t.revision) {
      const verdict = { open: `<div class="row"><button type="button" class="btn primary" data-do="accept" data-i="${i}">Accept revision</button><button type="button" class="btn quiet" data-do="dismiss" data-i="${i}">Dismiss</button></div>`,
        accepted: "<small>Revision accepted</small>", dismissed: "<small>Revision dismissed</small>" }[t.state];
      const change = t.state === "open" ? changeText(s, t.revision.steps) : "";
      card = `<div class="revision">${change}${verdict}</div>`;
    }
    return `<p class="you">${esc(t.ask)}</p><div class="ai"><p>${esc(t.reply)}</p>${card}</div>`;
  }).join("");
}

function detail(s) {
  const locked = s.status === "applied";
  const left = locked ? [] : s.chat.map((c, i) => [c, i]).filter(([, i]) => !s.thread.some((t) => t.i === i));
  const actions = locked ? "" : `<div class="row">
      <button type="button" class="btn${s.status === "open" ? " primary" : ""}" data-do="approve" aria-pressed="${s.status === "approved" || s.status === "done"}">${s.manual ? "Approve, do by hand" : "Approve"}</button>
      <button type="button" class="btn" data-do="reject" aria-pressed="${s.status === "rejected"}">Reject</button></div>`;
  return `<div class="detail">
    <div class="closeups"><figure>${closeup(s, true)}<figcaption>The ink</figcaption></figure><figure>${closeup(s, false)}<figcaption>The model now</figcaption></figure></div>
    <dl><dt>Read as</dt><dd><q>${esc(s.text)}</q> <span class="conf">${Math.round(s.confidence * 100)}% confident</span>${s.note ? `<br><small>${esc(s.note)}</small>` : ""}</dd>
    <dt>${s.manual ? "By hand" : "Change"}</dt><dd class="change">${changeText(s)}</dd></dl>
    ${actions}
    ${s.thread.length || left.length ? `<div class="talk">${thread(s)}${left.map(([c, i]) => `<button type="button" class="ask" data-do="ask" data-i="${i}">${esc(c.ask)}</button>`).join("")}</div>` : ""}
  </div>`;
}

function drawSpecs() {
  $("specs").innerHTML = state.specs.map((s) => {
    const open = s.id === state.selected;
    return `<article class="spec ${s.status}${open ? " open" : ""}" data-spec="${s.id}">
      <h2><button type="button" data-do="select" aria-expanded="${open}"><b>${s.id}</b><span>${esc(s.title)}</span><i class="st">${LABEL[s.status]}</i></button></h2>${open ? detail(s) : ""}</article>`;
  }).join("");
}

// ------------------------------------------------------------------- send
const plural = (n) => `${n} approved change${n === 1 ? "" : "s"}`;

function drawSend() {
  const n = approved().length, ready = state.preview && state.preview.sig === signature();
  $("dry").disabled = !n || !!ready;
  $("apply").disabled = !ready;
  $("undo").disabled = !state.undo.length;
  const m = state.message || (n ? { text: `${plural(n)}. A dry run checks them against the model before anything is applied.` } : { text: "Approve a spec to send it to the model." });
  $("status").textContent = m.text;
  $("status").className = m.kind || "";
}

function dryRun() {
  const list = approved();
  try {
    const r = run(state.model, list.flatMap((s) => s.steps));
    state.preview = { sig: signature(), result: r };
    state.message = { kind: "ok", text: `Dry run passed for ${list.map((s) => s.id).join(", ")}. Elements added: ${r.added.length}, modified: ${r.modified.length}, deleted: ${r.deleted.length}. The model hasn't changed yet.` };
  } catch (e) {
    state.preview = null;
    state.message = { kind: "bad", text: `Dry run failed, so the model is unchanged. ${e.message}` };
  }
}

function apply() {
  if (!state.preview || state.preview.sig !== signature()) return;
  const list = approved();
  state.undo.push({ model: state.model, ids: list.map((s) => s.id) });
  for (const s of list) { s.appliedTo = state.model; s.status = "applied"; }
  state.model = state.preview.result.model;
  state.preview = null;
  state.message = { kind: "ok", text: `Applied ${list.map((s) => s.id).join(", ")} as one undo step. Switch between Plan and 3D to see the result.` };
}

function undo() {
  const u = state.undo.pop();
  if (!u) return;
  state.model = u.model;
  for (const id of u.ids) spec(id).status = "approved";
  state.preview = null;
  state.message = { text: `Undid ${u.ids.join(", ")}. ${u.ids.length === 1 ? "It's" : "They're"} approved again and can be re-sent.` };
}

// ----------------------------------------------------------------- events
function draw() { drawSheet(); drawSpecs(); drawSend(); }

// Any change to a spec makes an earlier dry run stale.
function touch() { state.preview = null; state.message = null; }

function select(id) {
  state.selected = state.selected === id ? null : id;
  if (state.selected && state.view === "plan") state.level = "L1";
}

$("specs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-do]");
  if (!b) return;
  const s = spec(b.closest("[data-spec]").dataset.spec), i = +b.dataset.i, what = b.dataset.do;
  if (what === "select") select(s.id);
  if (what === "ask") {
    const c = s.chat[i];
    s.thread.push({ i, ask: c.ask, reply: c.reply, revision: c.revision, state: "open" });
  }
  if (what === "accept") {
    const { text, note, confidence, steps } = s.thread[i].revision;
    Object.assign(s, { text, note, confidence, steps, status: "open" });
    s.thread[i].state = "accepted"; touch();
  }
  if (what === "dismiss") s.thread[i].state = "dismissed";
  if (what === "approve") { s.status = s.manual ? "done" : "approved"; touch(); }
  if (what === "reject") { s.status = "rejected"; touch(); }
  draw();
  // Redrawing replaces the button, so put focus back on the spec for keyboard users.
  const again = document.querySelector(`[data-spec="${s.id}"] [data-do="${what}"]${b.dataset.i ? `[data-i="${i}"]` : ""}`)
    || document.querySelector(`article[data-spec="${s.id}"] h2 button`);
  again.focus({ preventScroll: true });
});

$("plan").addEventListener("click", (e) => {
  const g = e.target.closest("[data-spec]");
  if (!g) return;
  state.selected = g.dataset.spec;
  draw();
  document.querySelector(`article[data-spec="${state.selected}"]`).scrollIntoView({ block: "nearest", behavior: "smooth" });
});

$("views").addEventListener("click", async (e) => {
  const v = e.target.dataset.view;
  if (!v || v === state.view) return;
  state.view = v;
  if (v === "plan" && state.level === "ALL") state.level = "L1";
  drawSheet();
  if (v === "3d") { await show3d(); drawSheet(); }
});
$("levels").addEventListener("click", (e) => {
  if (!e.target.dataset.level) return;
  state.level = e.target.dataset.level;
  drawSheet();
  if (state.view === "3d") view3d?.frame(base, state.level);
  document.querySelector(`[data-level="${state.level}"]`).focus();
});
$("ink").addEventListener("change", drawSheet);
$("dry").addEventListener("click", () => { dryRun(); draw(); });
$("apply").addEventListener("click", () => { apply(); draw(); });
$("undo").addEventListener("click", () => { undo(); draw(); });
$("reset").addEventListener("click", () => { const { view, level } = state; state = { ...fresh(), view, level }; draw(); });

state = fresh();
draw();
