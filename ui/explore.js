"use strict";
// The recipe explorer (§13.9; Decisions 0216, 0217, 0222): a recipe as a process map. It draws the description the
// server makes (explore.py) and works out no rule of its own. It builds DOM nodes, never HTML strings, so nothing in a
// recipe is ever run or rendered as markup.
(function () {
  // ---- pure parts (tests/test_ui_explore_js.py runs them under node) -------------------------------------------

  /** The map's address for a package, the opened groups and the selected step. */
  function address(pkg, open, step) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(pkg || {})) if (v != null && v !== "") q.set(k, v);
    for (const g of [...(open || [])].sort()) q.append("open", g);
    if (step) q.set("step", step);
    const s = q.toString();
    return "/recipes" + (s ? "?" + s : "");
  }

  /** What an address names: {pkg, open, step}; pkg is null when it names no recipe. */
  function parseAddress(search) {
    const q = new URLSearchParams(search || "");
    const pkg = {};
    for (const k of ["from", "project", "recipe", "repo", "commit", "ref", "path"]) if (q.get(k) != null) pkg[k] = q.get(k);
    return { pkg: pkg.from ? pkg : null, open: q.getAll("open"), step: q.get("step") || null };
  }

  /** Every step and group by path. */
  function index(steps, out) {
    out = out || {};
    for (const s of steps || []) { out[s.path] = s; if (s.steps) index(s.steps, out); }
    return out;
  }

  /** The nearest drawn node for a path: a step inside a closed group is drawn as its group. */
  function drawn(path, open) {
    const parts = path.split("/");
    for (let i = 1; i < parts.length; i++) if (!open.has(parts.slice(0, i).join("/"))) return parts.slice(0, i).join("/");
    return path;
  }

  /** The links to draw: "after" (runs after), "loop" (goes back) and, for the selected step, "reads". */
  function links(steps, open, selected) {
    const all = index(steps), out = [], seen = new Set();
    const add = (from, to, kind) => {
      const a = drawn(from, open), b = drawn(to, open), key = a + ">" + b + ">" + kind;
      // A step inside an open group is not linked to the group that holds it.
      if (a === b || seen.has(key) || a.startsWith(b + "/") || b.startsWith(a + "/")) return;
      seen.add(key); out.push({ from: a, to: b, kind });
    };
    for (const s of Object.values(all)) {
      if (drawn(s.path, open) !== s.path) continue;
      for (const a of s.after) add(a, s.path, "after");
      if (s.kind === "group" && open.has(s.path) && s.group.loop) for (const j of s.group.loop.judges) add(j, s.group.loop.back_to, "loop");
    }
    const sel = selected && all[selected];
    if (sel) {
      for (const i of sel.inputs || []) if (i.step) add(i.step, sel.path, "reads");
      for (const r of sel.readers || []) add(sel.path, r.step, "reads");
    }
    return out;
  }

  /** Member steps of a group in rows: each below what it runs after, independent ones side by side. */
  function rowsOf(steps) {
    const by = Object.fromEntries(steps.map((s) => [s.path, s])), depth = {};
    const at = (s) => depth[s.path] != null ? depth[s.path] : (depth[s.path] = 1 + Math.max(-1, ...s.after.filter((a) => by[a]).map((a) => at(by[a]))));
    const rows = [];
    for (const s of steps) (rows[at(s)] = rows[at(s)] || []).push(s);
    return rows.filter(Boolean);
  }

  /** An SVG path between two boxes: down from one row to the next, or round the side (``boxes``: what it must clear). */
  function curve(a, b, opts) {
    const o = opts || {}, r = (n) => Math.round(n * 10) / 10;
    if (o.side) {
      const left = o.side === "left", xa = left ? a.x : a.x + a.w, xb = left ? b.x : b.x + b.w;
      const ya = a.y + a.h / 2, yb = b.y + b.h / 2 + (o.nudge || 0), lo = Math.min(a.y, b.y), hi = Math.max(a.y + a.h, b.y + b.h);
      const apart = a.x + a.w / 2 < b.x || a.x + a.w / 2 > b.x + b.w;  // not in one column: keep to the target's own
      const beside = [b, ...(apart ? [] : [a]), ...(o.boxes || []).filter((c) => c !== a && c.y < hi && c.y + c.h > lo && c.x < b.x + b.w && c.x + c.w > b.x)];
      const out = left ? Math.min(...beside.map((c) => c.x)) - o.gap : Math.max(...beside.map((c) => c.x + c.w)) + o.gap;
      if (apart && b.y > a.y + a.h) {  // down, along the gap under the row, then down beside the target
        const x1 = a.x + a.w / 2, y1 = a.y + a.h, turn = y1 + 12;
        return `M${r(x1)} ${r(y1)} L${r(x1)} ${r(turn)} L${r(out)} ${r(turn)} L${r(out)} ${r(yb)} L${r(xb)} ${r(yb)}`;
      }
      return `M${r(xa)} ${r(ya)} C${r(out)} ${r(ya)} ${r(out)} ${r(ya)} ${r(out)} ${r(ya + Math.sign(yb - ya) * Math.min(18, Math.abs(yb - ya) / 2))} `
        + `L${r(out)} ${r(yb - Math.sign(yb - ya) * Math.min(18, Math.abs(yb - ya) / 2))} C${r(out)} ${r(yb)} ${r(out)} ${r(yb)} ${r(xb)} ${r(yb)}`;
    }
    const x1 = a.x + a.w / 2, y1 = a.y + a.h, x2 = b.x + b.w / 2, y2 = b.y, m = (y1 + y2) / 2;
    return `M${r(x1)} ${r(y1)} C${r(x1)} ${r(m)} ${r(x2)} ${r(m)} ${r(x2)} ${r(y2)}`;
  }

  /** Whether another box lies in the way of a straight link from a to b. */
  function blocked(a, b, boxes) {
    const top = a.y + a.h, bottom = b.y, x1 = a.x + a.w / 2, x2 = b.x + b.w / 2;
    if (bottom <= top) return true;
    return boxes.some((c) => c !== a && c !== b && c.y >= top - 1 && c.y + c.h <= bottom + 1 && c.x < Math.max(x1, x2) + 4 && c.x + c.w > Math.min(x1, x2) - 4);
  }

  const pure = { address, parseAddress, index, drawn, links, rowsOf, curve, blocked };

  // ---- the page ------------------------------------------------------------------------------------------------

  const inRecipes = () => typeof location !== "undefined" && location.pathname === "/recipes" && !window.BATON_STATIC;
  window.BatonExplore = { ...pure, inRecipes };
  if (!inRecipes()) return;

  const $ = (id) => document.getElementById(id);
  const SVG = "http://www.w3.org/2000/svg";
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(Infinity)) { if (kid == null || kid === false || kid === "") continue; el.append(kid instanceof Node ? kid : document.createTextNode(String(kid))); }
    return el;
  }
  const help = (ref, label) => h("button", { type: "button", class: "help", "data-help": ref, "aria-label": "Help: " + label }, "?");

  async function call(method, path, body) {
    const init = { method, headers: {} };
    if (method !== "GET") { init.headers = { "X-Baton-UI": "1", "Content-Type": "application/json" }; init.body = JSON.stringify(body || {}); }
    let res, out;
    try { res = await fetch(path, init); out = await res.json(); }
    catch (e) { throw new Error("This page has lost touch with Baton. Start it again with `baton ui`."); }
    if (!res.ok) { const err = new Error(out.message || "Refused."); err.code = out.error; err.problems = out.problems || []; throw err; }
    return out;
  }
  const query = (pkg, more) => "?" + new URLSearchParams({ ...pkg, ...(more || {}) }).toString();

  // What is open now. Opening another recipe replaces it only once the other one has been read.
  let pkg = null, d = null, all = {}, open = new Set(), selected = null;

  function remember(push) {
    const url = address(pkg, open, selected);
    if (url !== location.pathname + location.search) history[push ? "pushState" : "replaceState"](null, "", url);
  }

  // -- choosing a recipe -----------------------------------------------------------------------------------------

  let project = null;  // the project whose copies the picker lists

  async function picker(message, problems) {
    document.title = "Open a recipe · Baton";
    $("rec-map").hidden = true;
    const box = $("rec-picker"); box.hidden = false;
    const list = h("div", { class: "rec-list", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading the recipes on this computer…"));
    const cancel = d ? h("button", { type: "button", class: "quiet", onclick: closePicker }, "Cancel") : null;
    box.replaceChildren(...[
      h("div", { class: "page-head row" }, h("div", {}, h("h1", { tabindex: "-1" }, "Open a recipe", " ", help("ui.recipes.open", "opening a recipe")),
        h("p", { class: "sub" }, "See what a process does, where you decide and what you get. Opening one only reads it.")), cancel),
      failure(message, problems), list].filter(Boolean));
    box.querySelector("h1").focus();
    await fillLocal(list);
  }

  function failure(message, problems) {
    if (!message) return null;
    return h("div", { class: "rec-problem", role: "alert" }, h("p", {}, message), problemList(problems));
  }
  const problemList = (problems) => (problems && problems.length) ? h("details", {}, h("summary", {}, problems.length === 1 ? "The problem" : "The " + problems.length + " problems"),
    h("ul", {}, problems.map((p) => h("li", {}, h("code", {}, p.where), " ", p.message)))) : null;

  function closePicker() {
    $("rec-picker").hidden = true; $("rec-map").hidden = false;
    document.title = d.id + " · Baton";
    draw();
    const b = $("rec-open"); if (b) b.focus();
  }

  async function fillLocal(box) {
    let out;
    try { out = await call("GET", "/api/recipes" + (project ? "?project=" + encodeURIComponent(project) : "")); }
    catch (e) { box.replaceChildren(failure(e.message)); return; }
    const pick = h("select", { id: "rec-project" }, h("option", { value: "" }, "No project"),
      out.projects.map((p) => h("option", { value: p, selected: p === out.project }, p)));
    pick.addEventListener("change", () => { project = pick.value || null; fillLocal(box).then(() => { const s = $("rec-project"); if (s) s.focus(); }); });
    box.replaceChildren(...[
      out.projects.length ? h("p", { class: "row-start" }, h("label", { for: "rec-project" }, "Also list the recipes used by "), pick) : null,
      out.project ? section("Used by " + out.project, out.vendored, { from: "project", project: out.project },
        out.problem || "This project has no recipes of its own yet.") : null,
      section("Baton's catalog", out.catalog, { from: "catalog" }, "This install has no catalog recipes."),
    ].filter(Boolean));
  }

  function section(title, rows, from, empty) {
    return h("section", {}, h("h2", {}, title), rows.length ? h("ul", { class: "rec-choices" }, rows.map((r) => {
      const b = h("button", { type: "button", class: "quiet rec-choice" },
        h("span", { class: "name" }, r.id), h("span", { class: "muted" }, "version " + r.version + " · " + title),
        r.description ? h("span", { class: "rec-desc" }, r.description) : null,
        r.retired ? h("span", { class: "warn" }, "Retired: " + r.retired + " replaces it") : null,
        r.problem ? h("span", { class: "warn" }, r.problem) : null);
      b.addEventListener("click", () => openRecipe({ ...from, recipe: r.recipe }, b));
      return h("li", {}, b);
    })) : h("p", { class: "muted" }, empty));
  }

  async function openRecipe(next, btn, view) {
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); btn.append(h("span", { class: "muted", role: "status" }, "Opening…")); }
    let got;
    try { got = await call("GET", "/api/recipes/map" + query(next)); }
    catch (e) { await picker(e.message, e.problems); return; }
    pkg = next; d = got; all = index(d.steps);
    open = new Set(((view && view.open) || []).filter((p) => all[p] && all[p].kind === "group"));
    selected = view && all[view.step] ? view.step : null;
    for (let p = selected; p && p.includes("/");) { p = p.slice(0, p.lastIndexOf("/")); open.add(p); }
    $("rec-picker").hidden = true; $("rec-map").hidden = false;
    document.title = d.id + " · Baton";
    render(); remember(!view);
    if (!view) $("rec-title").focus();
  }

  // -- the map ---------------------------------------------------------------------------------------------------

  const whenText = (when) => (when || []).map((w) => w.text).join(". ");

  function glance(title, rows, empty, shown) {
    const n = rows.length > shown + 1 ? shown : rows.length;
    return h("section", { class: "card" }, h("h2", {}, title), rows.length ? h("ul", {}, rows.slice(0, n)) : h("p", { class: "muted" }, empty),
      rows.length > n ? h("details", {}, h("summary", {}, rows.length - n + " more"), h("ul", {}, rows.slice(n))) : null);
  }

  function render() {
    const need = d.starting.filter((s) => s.required), may = d.starting.filter((s) => !s.required);
    const item = (s) => h("li", {}, h("span", { class: "name" }, words(s.name)), s.text ? ": " + s.text : "");
    $("rec-map").replaceChildren(...[
      h("div", { class: "page-head row" }, h("div", {}, h("h1", { id: "rec-title", tabindex: "-1" }, words(d.id)),
        h("p", { class: "sub" }, d.recipe + " · " + d.source.label), h("p", { class: "muted small" }, "Package ", h("code", {}, d.sha256.slice(0, 12)))),
        h("div", { class: "row-start" }, h("button", { type: "button", id: "rec-open", onclick: () => picker() }, "Open recipe"))),
      d.runs ? null : h("div", { class: "rec-problem" }, h("p", {}, "Baton would not run this recipe as it is. The map shows what can be read."), problemList(d.problems)),
      d.retired ? h("p", { class: "warn" }, "This recipe is retired. " + d.retired + " replaces it.") : null,
      d.description ? h("p", { class: "rec-purpose" }, d.description) : null,
      h("div", { class: "rec-glance" },
        glance("What you give", [...need.map(item), may.length ? h("li", {}, h("details", {}, h("summary", {}, may.length + " more if you have " + (may.length === 1 ? "it" : "them")), h("ul", {}, may.map(item)))) : null].filter(Boolean),
          "Nothing needs to be ready before it starts.", 6),
        glance("Where you decide", d.decisions.map((x) => h("li", {}, stepLink(x.step, x.text), x.when.length ? h("div", { class: "muted small" }, whenText(x.when)) : null)),
          "It asks you for no decisions of its own.", 3),
        glance("What you get", d.outcomes.map((x) => h("li", {}, stepLink(x.step, x.changes ? "Changes to your project's files" : words(x.name)), x.changes ? " from " + all[x.step].title : "", x.place ? [" in ", h("code", {}, x.place)] : "", x.when.length ? h("div", { class: "muted small" }, whenText(x.when)) : null)),
          "It puts no files in your project. Its results stay in Baton's record of the work.", 3)),
      h("div", { class: "rec-bar row" }, h("h2", {}, "The process ", help("ui.recipes.map", "reading the map")),
        h("div", { class: "row-start" }, legend(), h("button", { type: "button", class: "quiet", id: "rec-whole", onclick: whole }, "Whole map"))),
      h("div", { class: "rec-board", id: "rec-board" }),
    ].filter(Boolean));
    draw();
  }

  const words = (s) => String(s).replace(/[_-]+/g, " ");
  const legend = () => h("span", { class: "rec-legend muted small" }, h("span", { class: "key after" }, "runs after"), h("span", { class: "key loop" }, "goes back"));

  function stepLink(path, text) {
    if (!all[path]) return text;
    return h("button", { type: "button", class: "link", onclick: () => show(path) }, text);
  }

  /** Bring a step into view, opening the groups that hold it. */
  function show(path) {
    for (let p = path; p.includes("/");) { p = p.slice(0, p.lastIndexOf("/")); open.add(p); }
    selected = path;
    draw(); remember();
    const b = nodeButton(path); if (b) { b.focus(); b.scrollIntoView({ block: "center" }); }
  }

  function whole() { open = new Set(); selected = null; draw(); remember(); $("rec-whole").focus(); }

  const nodeButton = (path) => [...$("rec-board").querySelectorAll("button.node-main")].find((b) => b.dataset.path === path) || null;

  function draw() {
    const board = $("rec-board"); if (!board) return;
    const row = (ids) => h("div", { class: "rec-row" }, ids.map((id) => node(all[id])));
    const svg = document.createElementNS(SVG, "svg"); svg.setAttribute("class", "rec-links"); svg.setAttribute("aria-hidden", "true");
    const lanes = d.layout.lanes;
    board.replaceChildren(svg, ...d.layout.trunk.map(row),
      ...(lanes.length ? [h("div", { class: "rec-lanes" + (lanes.length > 1 ? " many" : "") }, lanes.map((l) =>
        h("div", { class: "rec-lane" }, l.label ? h("p", { class: "lane-label" }, l.label) : null, l.rows.map(row))))] : []));
    $("rec-whole").disabled = !open.size && !selected;
    drawLinks();
  }

  function node(s) {
    const isGroup = s.kind === "group", isOpen = isGroup && open.has(s.path);
    const badges = [];
    if (isGroup) badges.push(s.steps.length + " steps");
    if (isGroup && s.group.each) badges.push("repeats for each");
    if (isGroup && s.group.loop) badges.push("repeats, at most " + s.group.loop.max + " rounds");
    if (!isGroup && s.asks_you) badges.push(s.who.kind === "person" ? "a person does this" : "you decide");
    if (!isGroup && s.who.kind === "program") badges.push("a program does this");
    const main = h("button", { type: "button", class: "node-main", "data-path": s.path, "aria-expanded": isGroup ? String(isOpen) : null,
      "aria-pressed": isGroup ? null : String(selected === s.path) },
      h("span", { class: "name" }, s.title), s.when.length ? h("span", { class: "node-when" }, whenText(s.when)) : null,
      badges.length ? h("span", { class: "node-badges" }, badges.map((b) => h("span", { class: "badge" }, b))) : null);
    main.addEventListener("click", () => {
      if (isGroup) { if (isOpen) { open.delete(s.path); if (selected && selected.startsWith(s.path + "/")) selected = null; } else open.add(s.path); }
      else selected = selected === s.path ? null : s.path;
      draw(); remember();
      const b = nodeButton(s.path); if (b) b.focus();
    });
    return h("div", { class: "node " + s.kind + (isOpen ? " open" : "") + (selected === s.path ? " selected" : "") + (s.when.length ? " conditional" : ""), "data-box": s.path }, main,
      isOpen ? h("div", { class: "node-inside" }, s.group.sentences.map((t) => h("p", { class: "muted small" }, t + ".")),
        rowsOf(s.steps).map((r) => h("div", { class: "rec-row" }, r.map(node)))) : null);
  }

  function drawLinks() {
    const board = $("rec-board"), svg = board && board.querySelector("svg.rec-links");
    if (!svg) return;
    const base = board.getBoundingClientRect(), boxes = {};
    for (const el of board.querySelectorAll("[data-box]")) {
      const r = el.getBoundingClientRect();
      boxes[el.dataset.box] = { x: r.left - base.left, y: r.top - base.top, w: r.width, h: r.height, path: el.dataset.box };
    }
    svg.setAttribute("width", board.clientWidth); svg.setAttribute("height", board.scrollHeight);
    const defs = document.createElementNS(SVG, "defs"), kids = [defs];
    for (const kind of ["after", "loop", "reads"]) {
      const m = document.createElementNS(SVG, "marker"), p = document.createElementNS(SVG, "path");
      for (const [k, v] of Object.entries({ id: "arrow-" + kind, viewBox: "0 0 8 8", refX: 7, refY: 4, markerWidth: 7, markerHeight: 7, orient: "auto" })) m.setAttribute(k, v);
      p.setAttribute("d", "M0 0L8 4L0 8z"); p.setAttribute("class", "head " + kind); m.append(p); defs.append(m);
    }
    const used = { left: 0, right: 0 };
    for (const l of links(d.steps, open, selected)) {
      const a = boxes[l.from], b = boxes[l.to]; if (!a || !b) continue;
      // Only boxes beside these two can be in the way, not the ones that hold them or lie inside them.
      const near = Object.values(boxes).filter((c) => !a.path.startsWith(c.path + "/") && !b.path.startsWith(c.path + "/") && !c.path.startsWith(a.path + "/") && !c.path.startsWith(b.path + "/"));
      const side = l.kind !== "after" ? "right" : blocked(a, b, near) ? "left" : null;
      const p = document.createElementNS(SVG, "path");
      p.setAttribute("d", curve(a, b, side ? { side, boxes: near, gap: 12 + 7 * (used[side]++ % 4), nudge: l.kind === "reads" ? 6 : 0 } : {}));
      p.setAttribute("class", "link-line " + l.kind); p.setAttribute("marker-end", "url(#arrow-" + l.kind + ")");
      kids.push(p);
    }
    svg.replaceChildren(...kids);
  }

  // -- starting --------------------------------------------------------------------------------------------------

  async function route() {
    const at = parseAddress(location.search);
    if (at.pkg && at.pkg.project) project = at.pkg.project;
    if (!at.pkg) { if (location.search.includes("project=")) project = new URLSearchParams(location.search).get("project"); return picker(); }
    if (d && JSON.stringify(at.pkg) === JSON.stringify(pkg)) {
      open = new Set(at.open.filter((p) => all[p])); selected = all[at.step] ? at.step : null;
      $("rec-picker").hidden = true; $("rec-map").hidden = false; draw(); return;
    }
    return openRecipe(at.pkg, null, at);
  }

  $("view-setup").hidden = true; $("view-recipes").hidden = false;
  new ResizeObserver(drawLinks).observe($("rec-map"));
  window.addEventListener("popstate", route);
  route();
})();
