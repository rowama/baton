"use strict";
// The recipe explorer (§13.9; Decisions 0216, 0217, 0222): a recipe as a process map. It draws the description the
// server makes (explore.py) and works out no rule of its own. It builds DOM nodes, never HTML strings, so nothing in a
// recipe is ever run or rendered as markup.
(function () {
  // ---- pure parts (tests/test_ui_explore_js.py runs them under node) -------------------------------------------

  /** The map's address for a package, the opened groups, the selected step and the chosen ratings. */
  function address(pkg, open, step, rates) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(pkg || {})) if (v != null && (v !== "" || k === "path")) q.set(k, v);
    for (const g of [...(open || [])].sort()) q.append("open", g);
    if (step) q.set("step", step);
    for (const [a, v] of Object.entries(rates || {})) if (v) q.set("rate." + a, v);
    const s = q.toString();
    return "/recipes" + (s ? "?" + s : "");
  }

  /** What an address names: {pkg, open, step, rates}; pkg is null when it names no recipe. */
  function parseAddress(search) {
    const q = new URLSearchParams(search || "");
    const pkg = {};
    for (const k of ["from", "project", "recipe", "repo", "commit", "path"]) if (q.get(k) != null) pkg[k] = q.get(k);
    const rates = {};
    for (const [k, v] of q) if (k.startsWith("rate.") && v) rates[k.slice(5)] = v;
    return { pkg: pkg.from ? pkg : null, open: q.getAll("open"), step: q.get("step") || null, rates };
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

  /** The links to draw: "after" (what runs next), "loop" (goes back, for ``group``) and, for the selected step, "reads"
   *  (where its inputs and its output flow; ``items`` names each input carried, so one line can stand for several). */
  function links(steps, open, selected) {
    const all = index(steps), out = [], seen = {};
    const add = (from, to, kind, more) => {
      const a = drawn(from, open), b = drawn(to, open), key = a + ">" + b + ">" + kind;
      // A step inside an open group is not linked to the group that holds it.
      if (a === b || a.startsWith(b + "/") || b.startsWith(a + "/")) return;
      if (seen[key]) { if (more && more.items) seen[key].items.push(...more.items); return; }
      out.push(seen[key] = { from: a, to: b, kind, ...more });
    };
    for (const s of Object.values(all)) {
      if (drawn(s.path, open) !== s.path) continue;
      for (const a of s.after) add(a, s.path, "after");
      if (s.kind === "group" && open.has(s.path) && s.group.loop) for (const j of s.group.loop.judges) add(j, s.group.loop.back_to, "loop", { group: s.path });
    }
    const sel = selected && all[selected];
    if (sel) {
      for (const i of sel.inputs || []) if (i.step) add(i.step, sel.path, "reads", { items: [{ step: sel.path, input: i.name }] });
      for (const r of sel.readers || []) add(sel.path, r.step, "reads", { items: [{ step: r.step, input: r.input }] });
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
  let rates = {}, plan = null;  // the ratings chosen, and what would run at them (the server's answer)
  let file = null;  // the package file being read in the panel
  let asking = 0;  // the latest opening asked for; an earlier one that answers late is dropped

  function remember(push) {
    const url = address(pkg, open, selected, rates);
    if (url !== location.pathname + location.search) history[push ? "pushState" : "replaceState"](null, "", url);
  }

  // -- choosing a recipe -----------------------------------------------------------------------------------------

  let project = null;  // the project whose copies the picker lists
  let where = "local";  // which source the picker shows
  let link = "", found = null;  // the GitHub link being opened, and the recipes found there

  async function picker(message, problems) {
    document.title = "Open a recipe · Baton";
    $("rec-map").hidden = true;
    const box = $("rec-picker"); box.hidden = false;
    const list = h("div", { class: "rec-list" });
    const tab = (id, text) => h("label", { class: "check" }, h("input", { type: "radio", name: "rec-where", value: id, checked: where === id, onchange: () => { where = id; fillSource(list); } }), text);
    const cancel = d ? h("button", { type: "button", class: "quiet", onclick: closePicker }, "Cancel") : null;
    box.replaceChildren(...[
      h("div", { class: "page-head row" }, h("div", {}, h("h1", { tabindex: "-1" }, "Open a recipe", " ", help("ui.recipes.open", "opening a recipe")),
        h("p", { class: "sub" }, "See what a process does, where you decide and what you get. Opening one only reads it.")), cancel),
      h("fieldset", { class: "rec-where" }, h("legend", { class: "sr" }, "Where the recipe is"), tab("local", "Local catalog"), tab("github", "GitHub repository")),
      failure(message, problems), list].filter(Boolean));
    box.querySelector("h1").focus();
    await fillSource(list);
  }

  async function fillSource(box) {
    if (where === "github") { fillGitHub(box); return; }
    box.replaceChildren(h("p", { class: "muted", role: "status" }, "Reading the recipes on this computer…"));
    await fillLocal(box);
  }

  function fillGitHub(box) {
    const at = h("input", { id: "rec-link", type: "text", inputmode: "url", autocomplete: "off", spellcheck: "false", placeholder: "https://github.com/owner/repository", value: link });
    const go = h("button", { type: "submit" }, "Find recipes");
    const out = h("div", { "aria-live": "polite" }, found ? foundList() : null);
    const form = h("form", { class: "card rec-github" }, h("label", { class: "label", for: "rec-link" }, "Link to a repository, or to a recipe's folder ", help("ui.recipes.github", "opening from GitHub")),
      h("div", { class: "row-start" }, at, go), h("p", { class: "muted small" }, "Private repositories open too, if this computer is signed in to GitHub with an account that can read them."));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      link = at.value.trim(); found = null;
      if (!link) { out.replaceChildren(failure("Paste a link first.")); at.focus(); return; }
      go.disabled = true; out.replaceChildren(h("p", { class: "muted", role: "status" }, "Looking on GitHub…"));
      const asked = link, mine = ++asking;
      try {
        const got = await call("POST", "/api/recipes/github", { link });
        if (asked !== link || mine !== asking || !document.contains(form)) return;  // canceled, or another link was asked for
        if (got.packages.length === 1 && !got.packages[0].problem) { await openRecipe(address_of(got, got.packages[0])); return; }
        found = got; out.replaceChildren(foundList()); out.querySelector("h2").focus();
      } catch (err) { out.replaceChildren(failure(err.message, err.problems)); at.focus(); }
      finally { go.disabled = false; }
    });
    box.replaceChildren(form, out);
  }

  const address_of = (got, p) => ({ from: "github", repo: got.repo, commit: got.commit, path: p.path });

  function foundList() {
    const title = found.repo + (found.ref ? " at " + found.ref : "") + " (" + found.commit.slice(0, 10) + ")";
    return h("section", {}, h("h2", { tabindex: "-1" }, "Recipes in " + title), h("ul", { class: "rec-choices" }, found.packages.map((p) => {
      const b = h("button", { type: "button", class: "quiet rec-choice" }, h("span", { class: "name" }, p.id),
        h("span", { class: "muted" }, (p.version != null ? "version " + p.version + " · " : "") + (p.path ? "folder " + p.path : "top folder")),
        p.description ? h("span", { class: "rec-desc" }, p.description) : null, p.problem ? h("span", { class: "warn" }, p.problem) : null);
      b.addEventListener("click", () => openRecipe(address_of(found, p), b));
      return h("li", {}, b);
    })), found.more ? h("p", { class: "muted" }, found.more + " more are not listed. Paste a link to a folder to see those in it.") : null);
  }

  function failure(message, problems) {
    if (!message) return null;
    return h("div", { class: "rec-problem", role: "alert" }, h("p", {}, message), problemList(problems));
  }
  const problemList = (problems) => (problems && problems.length) ? h("details", {}, h("summary", {}, problems.length === 1 ? "The problem" : "The " + problems.length + " problems"),
    h("ul", {}, problems.map((p) => h("li", {}, h("code", {}, p.where), " ", p.message)))) : null;

  function closePicker() {
    asking++;  // what was still being read is no longer wanted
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

  /** A package's description; a GitHub one the page no longer holds is fetched again, at the same commit. */
  async function readMap(next) {
    try { return await call("GET", "/api/recipes/map" + query(next)); }
    catch (e) { if (e.code !== "explore.not_open") throw e; }
    await call("POST", "/api/recipes/github", { repo: next.repo, commit: next.commit, path: next.path });
    return call("GET", "/api/recipes/map" + query(next));
  }

  async function openRecipe(next, btn, view) {
    if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); btn.append(h("span", { class: "muted", role: "status" }, "Opening…")); }
    let got;
    const mine = ++asking;
    try { got = await readMap(next); }
    catch (e) { if (mine !== asking) return; where = next.from === "github" ? "github" : "local"; await picker(e.message, e.problems); return; }
    if (mine !== asking) return;
    pkg = next; d = got; all = index(d.steps);
    open = new Set(((view && view.open) || []).filter((p) => all[p] && all[p].kind === "group"));
    selected = view && all[view.step] ? view.step : null;
    for (let p = selected; p && p.includes("/");) { p = p.slice(0, p.lastIndexOf("/")); open.add(p); }
    rates = (view && view.rates) || {}; plan = null; file = null;
    $("rec-picker").hidden = true; $("rec-map").hidden = false;
    document.title = d.id + " · Baton";
    render(); drawRates(); remember(!view);
    if (Object.keys(rates).length) await rate();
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
          "It puts no files in your project. Its results stay in Baton's record of the work.", 3),
        (d.corrections || []).length ? glance("When work goes back", d.corrections.map((c) => h("li", {}, c.text,
          h("ul", {}, c.sends.map((x) => h("li", {}, stepLink(x.step, x.text)))), h("div", { class: "muted small" }, c.at_limit))),
          "", 3) : null),
      h("div", { class: "rec-bar row" }, h("h2", {}, "The process ", help("ui.recipes.map", "reading the map")),
        h("div", { class: "row-start" }, legend(), h("button", { type: "button", class: "quiet", id: "rec-whole", onclick: whole }, "Whole map"))),
      d.ratings ? h("div", { class: "rec-rates row-start", id: "rec-rates" }) : null,
      h("div", { class: "rec-work", id: "rec-work" }, h("div", { class: "rec-board", id: "rec-board" }), h("aside", { id: "rec-panel", "aria-label": "Details", hidden: true })),
      everythingElse(),
    ].filter(Boolean));
    draw();
  }

  const words = (s) => String(s).replace(/[_-]+/g, " ");

  // The key reads along the arrow. Output lines are drawn for the selected part only, so their switch appears with them.
  let flows = true;
  try { flows = localStorage.getItem("baton.recipes.flows") !== "off"; } catch (e) { /* storage is off: shown each time */ }
  function legend() {
    const box = h("input", { type: "checkbox", id: "rec-flows", checked: flows });
    box.addEventListener("change", () => {
      flows = box.checked; drawLinks();
      try { localStorage.setItem("baton.recipes.flows", flows ? "on" : "off"); } catch (e) { /* not remembered */ }
    });
    return h("span", { class: "rec-legend muted small" }, h("label", { class: "flows", id: "rec-flows-key", hidden: true, title: "Show or hide these lines" }, box, h("span", { class: "key reads" }, "output flows to")),
      h("span", { class: "key after" }, "then"), h("span", { class: "key loop" }, "goes back to"));
  }

  // -- explanations ----------------------------------------------------------------------------------------------
  // One small popup, for a word with a dotted underline and for the lines of the map. It opens on hover, focus or tap,
  // stays while the pointer is on it, and closes on Escape.

  let tipFor = null, tipTimer = 0;
  const tip = h("div", { id: "rec-tip", role: "tooltip", hidden: true });
  document.body.append(tip);
  tip.addEventListener("pointerenter", () => clearTimeout(tipTimer));
  tip.addEventListener("pointerleave", () => hideTip(150));

  function showTip(owner, content, at) {
    clearTimeout(tipTimer);
    if (tipFor === owner && !tip.hidden) return;
    hideTip();
    tipFor = owner; tip.replaceChildren(...[content()].flat(Infinity).filter(Boolean)); tip.hidden = false;
    owner.setAttribute("aria-describedby", "rec-tip"); owner.classList.add("hot");
    const r = at ? { left: at.x, top: at.y - 6, bottom: at.y + 6 } : owner.getBoundingClientRect(), t = tip.getBoundingClientRect();
    tip.style.left = Math.max(8, Math.min(r.left, innerWidth - t.width - 8)) + "px";
    tip.style.top = (r.bottom + 6 + t.height < innerHeight ? r.bottom + 6 : Math.max(8, r.top - t.height - 6)) + "px";
  }

  function hideTip(after) {
    clearTimeout(tipTimer);
    if (after) { tipTimer = setTimeout(hideTip, after); return; }
    if (tipFor) { tipFor.removeAttribute("aria-describedby"); tipFor.classList.remove("hot"); }
    tipFor = null; tip.hidden = true;
  }

  /** A word that explains itself. */
  function term(text, content, attrs) {
    const b = h("button", { type: "button", class: "term", ...attrs }, text);
    b.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") showTip(b, content); });
    b.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hideTip(150); });
    b.addEventListener("focus", () => showTip(b, content)); b.addEventListener("blur", () => hideTip(150));
    b.addEventListener("click", () => showTip(b, content));
    return b;
  }

  const lower = (t) => t.charAt(0).toLowerCase() + t.slice(1);
  const stop = (t) => (/[.?!]$/.test(t) ? t : t + ".");

  /** What a named input is: whose name it is, what it stands for and what that holds. */
  function inputTip(path, name) {
    const i = all[path].inputs.find((x) => x.name === name);
    const holds = i.holds || [], shown = holds.slice(0, 8);
    return [h("p", {}, h("strong", {}, words(name)), " is what “" + all[path].title + "” calls " + stop(lower(i.text))),
      i.about ? h("p", {}, stop(i.about)) : null,
      shown.length ? [h("p", {}, "It holds:"), h("ul", {}, shown.map((x) => h("li", {}, h("strong", {}, x.name), x.text ? ": " + x.text : "")), holds.length > shown.length ? h("li", {}, (holds.length - shown.length) + " more") : null)] : null];
  }

  /** What a rating means, in the recipe's own words; or, from a recipe that does not say, what each choice brings in. */
  function axisTip(a) {
    if (a.about) return a.about.split("\n").map((t) => {
      const v = a.scale.find((x) => t.startsWith(x + ": "));
      return h("p", {}, v ? [h("strong", {}, v), t.slice(v.length)] : t);
    });
    return [h("p", {}, "This recipe does not explain “" + lower(a.label) + "” in a few words." + (d.ratings.file ? " Its rules for choosing are in " + d.ratings.file + ", under “Everything else in this recipe”." : "")),
      h("p", {}, "What each choice brings in:"), h("ul", {}, a.scale.map((v) => h("li", {}, h("strong", {}, v), ": ", a.brings[v].length ? a.brings[v].join("; ") : "nothing more")))];
  }

  function lineTip(l) {
    const a = all[l.from].title, b = all[l.to].title;
    if (l.kind === "after") return h("p", {}, "“" + a + "”, then “" + b + "”. If the first is skipped, the second does not wait for it.");
    if (l.kind === "loop") return all[l.group].group.sentences.map((t) => h("p", {}, stop(t)));
    return [h("p", {}, "Output of “" + a + "” flows to “" + b + "”:"), h("ul", {}, l.items.map((x) => {
      const i = all[x.step].inputs.find((y) => y.name === x.input);
      return h("li", {}, h("strong", {}, words(x.input)), x.step === l.to ? "" : " (in “" + all[x.step].title + "”)", ": " + stop(lower(i.text)), i.required ? "" : " Only if there is one.");
    }))];
  }

  function stepLink(path, text) {
    if (!all[path]) return text;
    return h("button", { type: "button", class: "link", onclick: () => show(path) }, text);
  }

  /** Bring a step into view, opening the groups that hold it. */
  function show(path) {
    for (let p = path; p.includes("/");) { p = p.slice(0, p.lastIndexOf("/")); open.add(p); }
    select(path);
    const b = nodeButton(path); if (b) b.scrollIntoView({ block: "center" });
  }

  /** Open a step's details (or close them, with null) and put the keyboard where the reader now is. */
  function select(path) {
    const was = selected;
    selected = path; file = null;
    draw(); remember();
    const to = path ? $("rec-panel").querySelector("h2") : nodeButton(was) || $("rec-whole");
    if (to) to.focus({ preventScroll: !!path });
  }

  function whole() {
    open = new Set(); selected = null; file = null; rates = {}; plan = null;
    drawRates(); draw(); remember(); $("rec-title").focus({ preventScroll: true });
  }

  // -- ratings ---------------------------------------------------------------------------------------------------

  function drawRates(problem) {
    const box = $("rec-rates"); if (!box) return;
    const selects = d.ratings.axes.map((a) => {
      const can = plan ? plan.choices[a.name] : a.scale;
      const s = h("select", { id: "rate-" + a.name }, h("option", { value: "" }, "Any"),
        a.scale.map((v) => h("option", { value: v, selected: rates[a.name] === v, disabled: !can.includes(v) }, can.includes(v) ? v : v + " (not with this)")));
      s.addEventListener("change", async () => {
        if (s.value) rates[a.name] = s.value; else delete rates[a.name];
        await rate(); remember(); const again = $("rate-" + a.name); if (again) again.focus();
      });
      s.setAttribute("aria-labelledby", "rate-name-" + a.name);
      return h("span", {}, term(a.label, () => axisTip(a), { id: "rate-name-" + a.name }), " ", s);
    });
    box.replaceChildren(h("span", { class: "muted" }, "Show what runs when:"), ...selects, help("ui.recipes.ratings", "choosing ratings"),
      ...(problem ? [h("span", { class: "warn", role: "alert" }, problem)] : []));
  }

  async function rate() {
    const asked = pkg, chosen = { ...rates };
    let got = null, problem = "";
    if (Object.keys(chosen).length) {
      try { got = await call("GET", "/api/recipes/route" + query(pkg, Object.fromEntries(Object.entries(chosen).map(([a, v]) => ["rate." + a, v])))); }
      catch (e) { problem = e.message; rates = {}; }
      if (asked !== pkg) return;  // another recipe was opened meanwhile
    }
    plan = got; drawRates(problem); draw();
  }

  const runs = (path) => (plan ? plan.steps[path] || "yes" : "yes");

  const nodeButton = (path) => [...$("rec-board").querySelectorAll("button.node-main")].find((b) => b.dataset.path === path) || null;

  function draw() {
    const board = $("rec-board"); if (!board) return;
    hideTip();
    const row = (ids) => h("div", { class: "rec-row" }, ids.map((id) => node(all[id])));
    const svg = document.createElementNS(SVG, "svg"); svg.setAttribute("class", "rec-links"); svg.setAttribute("aria-hidden", "true");
    const lanes = d.layout.lanes;
    board.replaceChildren(svg, ...d.layout.trunk.map(row),
      ...(lanes.length ? [h("div", { class: "rec-lanes" + (lanes.length > 1 ? " many" : "") }, lanes.map((l) =>
        h("div", { class: "rec-lane" }, l.label ? h("p", { class: "lane-label" }, l.label) : null, l.rows.map(row))))] : []));
    $("rec-whole").disabled = !open.size && !selected && !plan;
    drawPanel();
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
    const off = runs(s.path) === "no";
    if (off) badges.unshift("does not run");
    const main = h("button", { type: "button", class: "node-main", "data-path": s.path, "aria-expanded": isGroup ? String(isOpen) : null,
      "aria-haspopup": isGroup ? null : "dialog" },
      h("span", { class: "name" }, s.title), s.when.length ? h("span", { class: "node-when" }, whenText(s.when)) : null,
      badges.length ? h("span", { class: "node-badges" }, badges.map((b) => h("span", { class: "badge" }, b))) : null);
    main.addEventListener("click", () => {
      if (!isGroup) { select(selected === s.path ? null : s.path); return; }
      if (isOpen) { open.delete(s.path); if (selected && (selected + "/").startsWith(s.path + "/")) { selected = null; file = null; } } else open.add(s.path);
      draw(); remember();
      const b = nodeButton(s.path); if (b) b.focus();
    });
    return h("div", { class: "node " + s.kind + (isOpen ? " open" : "") + (selected === s.path ? " selected" : "") + (s.when.length ? " conditional" : "") + (off ? " off" : ""), "data-box": s.path }, main,
      isOpen ? h("div", { class: "node-inside" }, s.group.sentences.map((t) => h("p", { class: "muted small" }, t + ".")),
        h("p", {}, h("button", { type: "button", class: "link small-link", onclick: () => select(s.path) }, "About this group")),
        rowsOf(s.steps).map((r) => h("div", { class: "rec-row" }, r.map(node)))) : null);
  }

  // -- the details panel -----------------------------------------------------------------------------------------

  const FROM = { step: "set on this step", recipe: "set for the whole recipe", baton: "Baton's default" };
  const part = (title, ...kids) => { const k = kids.flat(Infinity).filter(Boolean); return k.length ? h("section", {}, h("h3", {}, title), k) : null; };
  const bullets = (rows) => (rows.length ? h("ul", {}, rows.map((r) => h("li", {}, r))) : null);
  const fileLink = (f, text) => (f.missing ? h("span", { class: "warn" }, text || f.path, " (missing from the recipe)")
    : h("button", { type: "button", class: "link", onclick: () => read(f.path) }, text || f.path));

  function drawPanel() {
    const box = $("rec-panel"), s = selected && all[selected];
    $("rec-work").classList.toggle("with-panel", !!(s || file));
    box.hidden = !(s || file);
    if (box.hidden) { box.replaceChildren(); return; }
    const close = h("button", { type: "button", class: "quiet small", onclick: () => select(null) }, "Close");
    if (file) { box.replaceChildren(fileHead(close), h("div", { id: "rec-file" }, fileBody())); return; }
    const crumbs = [h("button", { type: "button", class: "link", onclick: whole }, "Whole map")];
    const parts = s.path.split("/");
    for (let i = 1; i < parts.length; i++) { const p = parts.slice(0, i).join("/"); crumbs.push(" › ", h("button", { type: "button", class: "link", onclick: () => select(p) }, all[p].title)); }
    box.replaceChildren(...[h("div", { class: "row" }, h("p", { class: "crumbs" }, crumbs), close), h("h2", { tabindex: "-1" }, s.title),
      ...(s.kind === "group" ? groupDetails(s) : stepDetails(s)),
      s.declaration ? h("details", { class: "rec-exact" }, h("summary", {}, "Exactly as declared"),
        h("p", { class: "muted small" }, s.declaration.file + ", lines " + s.declaration.line + " to " + s.declaration.last), h("pre", {}, s.declaration.text)) : null].filter(Boolean));
  }

  function timing(s) {
    const outer = [];
    for (let p = s.path; p.includes("/");) { p = p.slice(0, p.lastIndexOf("/")); for (const w of all[p].when) outer.push(["With “" + all[p].title + "”: " + w.text.charAt(0).toLowerCase() + w.text.slice(1) + "."]); }
    const own = s.when.map((w) => [w.text + ".", w.step ? [" ", stepLink(w.step, "See that step")] : ""]);
    const now = plan && runs(s.path) !== "yes" ? [[h("strong", {}, runs(s.path) === "no" ? "It does not run at the ratings you chose." : "At the ratings chosen so far, it may or may not run.")]] : [];
    return part("When it runs", bullets([...now, ...own, ...outer, ...(own.length + outer.length ? [] : ["Always."]),
      ...(s.after.length ? [["After ", s.after.map((a, i) => [i ? ", " : "", stepLink(a, all[a].title)]), ". A part that is skipped does not hold it up."]] : [])]));
  }

  function groupDetails(s) {
    return [part("What it does", bullets(s.group.sentences.map((t) => t + "."))), timing(s),
      part("Its steps", bullets(s.steps.map((x) => stepLink(x.path, x.title)))), readers(s)];
  }

  /** Who uses its output, one row a step, with the names that step gives what it receives. */
  function readers(s) {
    const by = new Map();
    for (const r of s.readers) by.set(r.step, [...(by.get(r.step) || []), r.input]);
    return part("Who uses its output", bullets([...by].map(([p, names]) => [stepLink(p, all[p].title), h("span", { class: "muted" }, " receives: "),
      names.map((n, i) => [i ? ", " : "", term(words(n), () => inputTip(p, n))])])));
  }

  function stepDetails(s) {
    const w = s.who;
    const origin = (i) => [term(words(i.name), () => inputTip(s.path, i.name), { class: "term name" }), i.required ? "" : h("span", { class: "muted" }, " (if there is one)"), h("br"),
      i.step ? stepLink(i.step, i.text) : i.file ? fileLink(s.files.find((f) => f.path === i.file) || { path: i.file }, i.file) : i.text, i.supplied_by === "project" || i.supplied_by === "run"
        ? h("span", { class: "tag" }, i.supplied_by === "run" ? "known once the work starts" : "from your project") : i.supplied_by === "baton" ? h("span", { class: "tag" }, "from Baton") : ""];
    return [timing(s),
      part("Who does it", h("p", {}, w.text + "."), w.detail ? h("p", {}, w.detail) : null, w.wait ? h("p", {}, w.wait) : null,
        bullets([...(w.independence ? [w.independence + "."] : []), ...(w.touches || []).map((t) => t + "."),
          "Up to " + s.attempts.value + (s.attempts.value === 1 ? " try" : " tries") + " before it comes to you (" + FROM[s.attempts.from] + ")."]),
        (w.needs || []).length && w.kind !== "person" ? h("details", {}, h("summary", {}, "What it must be able to do"), bullets(w.needs.map((n) => n.text + "."))) : null),
      part("Checks and your decisions", bullets(s.checks.map((c, i) => check(s, c, i)))),
      part("What it reads", s.inputs.length ? bullets(s.inputs.map(origin)) : h("p", { class: "muted" }, "Nothing beyond its instructions.")),
      part("What it hands on", bullets([s.result ? ["A result in a set form: ", fileLink(s.result)] : null,
        ...s.outputs.map((o) => [h("span", { class: "name" }, words(o.name)), o.required ? "" : h("span", { class: "muted" }, " (if it makes one)"), o.publish ? [", saved in your project as ", h("code", {}, o.publish)] : ""]),
        s.proposes || null].filter(Boolean))), readers(s),
      part("Its files", bullets(s.files.map((f) => [f.what + ": ", fileLink(f), f.owner === "baton" ? h("span", { class: "tag" }, "from Baton") : ""])))];
  }

  function check(s, c, i) {
    const state = plan && plan.checks[s.path] && !c.implicit ? plan.checks[s.path][i] : "yes";
    return [c.type === "human" ? h("strong", {}, c.text) : c.text, /[.?!]$/.test(c.text) ? "" : ".",
      c.command ? h("pre", {}, c.command) : "", c.limit ? h("div", { class: "muted small" }, "It may take up to " + c.limit + " (" + FROM[c.limit_from] + ").") : "",
      c.labels && Object.keys(c.labels).length ? h("div", { class: "muted small" }, "Your choices: " + Object.values(c.labels).map((l) => "“" + l + "”").join(" or ") + ".") : "",
      c.independence ? h("div", { class: "muted small" }, c.independence + ".") : "", c.locks ? h("div", { class: "muted small" }, c.locks + ".") : "",
      c.type === "review" ? h("div", { class: "small" }, "It checks against ", fileLink(s.files.find((f) => f.path === c.file) || { path: c.file })) : "",
      ...(c.type === "program_verdict" ? [c.blocks, c.open_items, c.exception].filter(Boolean).map((t) => h("div", { class: "muted small" }, t)) : []),
      c.when.length ? h("div", { class: "muted small" }, whenText(c.when) + ".") : "", c.advisory ? h("div", { class: "muted small" }, c.advisory) : "",
      state === "no" && runs(s.path) !== "no" ? h("div", { class: "small" }, h("strong", {}, "Not at the ratings you chose.")) : ""];
  }

  // -- reading a file --------------------------------------------------------------------------------------------

  async function read(path) {
    const asked = file = { path, loading: true };
    draw();
    $("rec-panel").querySelector("h2").focus({ preventScroll: true });
    let got;
    try { got = await call("GET", "/api/recipes/file" + query(pkg, { file: path, sha256: d.sha256 })); }
    catch (e) { got = { path, problem: e.message }; }
    if (file !== asked) return;  // closed, or another file was chosen meanwhile
    file = got; $("rec-file").replaceChildren(fileBody());
  }

  function fileHead(close) {
    const s = selected && all[selected];
    const back = s ? h("button", { type: "button", class: "quiet small", onclick: () => { file = null; draw(); $("rec-panel").querySelector("h2").focus({ preventScroll: true }); } }, "Back to " + s.title) : null;
    return h("div", {}, h("div", { class: "row" }, back || h("span"), s ? null : close), h("h2", { tabindex: "-1", class: "rec-path" }, file.path),
      file.path.startsWith("baton:") ? h("p", { class: "muted small" }, "One of Baton's own formats. It is not a file in the recipe.") : null);
  }

  function fileBody() {
    if (file.loading) return h("p", { class: "muted", role: "status" }, "Opening…");
    if (file.problem) return h("p", { class: "warn", role: "alert" }, file.problem);
    return file.text != null ? h("pre", { class: "rec-text", tabindex: "0", "aria-label": file.path }, file.text) : h("p", {}, file.note);
  }

  // -- the rest of the recipe ------------------------------------------------------------------------------------

  const SETTINGS = { id: "Name", version: "Version", format: "The recipe format it is written in", capabilities_vocab: "The list of abilities it names", description: "Purpose",
    scope: "What it is for, and not for", parent: "The recipe it was made from", retired: "Retired", run_inputs: "What is given at the start", project_inputs: "Documents it can use from your project",
    project_outputs: "Documents it keeps for later work", defaults: "Defaults", complexity: "Ratings", sme: "Experts it can ask", continuity: "How it relates to later work" };

  function everythingElse() {
    const size = (n) => (n < 1024 ? n + " bytes" : Math.round(n / 1024) + " KB");
    const tries = all[Object.keys(all).find((p) => all[p].kind === "step" && all[p].who.kind !== "program")];
    return h("section", { class: "rec-rest" }, h("h2", {}, "Everything else in this recipe"),
      h("details", {}, h("summary", {}, "Settings for the whole recipe"), tries ? h("p", {}, "Each part gets up to " + tries.attempts.value + " tries before it comes to you (" + FROM[tries.attempts.from] + ").") : null,
        d.settings.map((x) => h("div", {}, h("h3", {}, SETTINGS[x.name] || words(x.name)), h("pre", {}, x.text)))),
      h("details", {}, h("summary", {}, "All " + d.files.length + " files"), h("ul", { class: "rec-files" }, d.files.map((f) =>
        h("li", {}, fileLink(f), f.link ? h("span", { class: "muted small" }, " a link, not opened") : f.size != null ? h("span", { class: "muted small" }, " " + size(f.size)) : "")))));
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
    const defs = document.createElementNS(SVG, "defs"), kids = [defs], hits = [];
    for (const kind of ["after", "loop", "reads"]) {
      const m = document.createElementNS(SVG, "marker"), p = document.createElementNS(SVG, "path");
      for (const [k, v] of Object.entries({ id: "arrow-" + kind, viewBox: "0 0 8 8", refX: 7, refY: 4, markerUnits: "userSpaceOnUse", markerWidth: 10, markerHeight: 10, orient: "auto" })) m.setAttribute(k, v);
      p.setAttribute("d", "M0 0L8 4L0 8z"); p.setAttribute("class", "head " + kind); m.append(p); defs.append(m);
    }
    const used = { left: 0, right: 0 }, lines = links(d.steps, open, selected);
    $("rec-flows-key").hidden = !lines.some((l) => l.kind === "reads");
    for (const l of lines) {
      if (l.kind === "reads" && !flows) continue;
      const a = boxes[l.from], b = boxes[l.to]; if (!a || !b) continue;
      // Only boxes beside these two can be in the way, not the ones that hold them or lie inside them.
      const near = Object.values(boxes).filter((c) => !a.path.startsWith(c.path + "/") && !b.path.startsWith(c.path + "/") && !c.path.startsWith(a.path + "/") && !c.path.startsWith(b.path + "/"));
      const side = l.kind !== "after" ? "right" : blocked(a, b, near) ? "left" : null;
      const p = document.createElementNS(SVG, "path");
      p.setAttribute("d", curve(a, b, side ? { side, boxes: near, gap: 12 + 7 * (used[side]++ % 4), nudge: l.kind === "reads" ? 6 : 0 } : {}));
      p.setAttribute("class", "link-line " + l.kind); p.setAttribute("marker-end", "url(#arrow-" + l.kind + ")");
      const hit = document.createElementNS(SVG, "path");  // a wider, unseen line to point at
      hit.setAttribute("d", p.getAttribute("d")); hit.setAttribute("class", "link-hit");
      const over = (on) => { p.classList.toggle("hot", on); for (const el of board.querySelectorAll("[data-box]")) if (el.dataset.box === l.from || el.dataset.box === l.to) el.classList.toggle("linked", on); };
      hit.addEventListener("pointerenter", (e) => { over(true); showTip(hit, () => lineTip(l), { x: e.clientX, y: e.clientY }); });
      hit.addEventListener("pointerleave", () => { over(false); hideTip(150); });
      kids.push(p); hits.push(hit);
    }
    kids.push(...hits);
    svg.replaceChildren(...kids);
  }

  // -- starting --------------------------------------------------------------------------------------------------

  async function route() {
    const at = parseAddress(location.search);
    if (at.pkg && at.pkg.project) project = at.pkg.project;
    if (at.pkg && !d && at.pkg.from === "github") $("rec-picker").replaceChildren(h("p", { class: "muted", role: "status" }, "Opening from GitHub…")), $("rec-picker").hidden = false;
    if (!at.pkg) { if (location.search.includes("project=")) project = new URLSearchParams(location.search).get("project"); return picker(); }
    if (d && JSON.stringify(at.pkg) === JSON.stringify(pkg)) {
      open = new Set(at.open.filter((p) => all[p])); selected = all[at.step] ? at.step : null; rates = at.rates; file = null;
      $("rec-picker").hidden = true; $("rec-map").hidden = false; await rate(); return;
    }
    return openRecipe(at.pkg, null, at);
  }

  $("view-setup").hidden = true; $("view-recipes").hidden = false;
  new ResizeObserver(drawLinks).observe($("rec-map"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !tip.hidden) { hideTip(); e.preventDefault(); return; }
    if (e.key !== "Escape" || e.defaultPrevented || document.body.classList.contains("help-open") || $("rec-map").hidden || !$("rec-panel") || $("rec-panel").hidden) return;
    if (file && selected) { file = null; draw(); $("rec-panel").querySelector("h2").focus({ preventScroll: true }); } else select(null);
  });
  window.addEventListener("popstate", route);
  route();
})();
