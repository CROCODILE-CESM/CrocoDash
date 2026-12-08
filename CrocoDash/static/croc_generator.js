/* CrocoDash recipe builder: a stepped form that writes recipe.yaml.
 *
 * A thin front end for CrocoDash.server, which says what to ask and writes the
 * YAML: GET /api/schema (grid, topo, vgrid and case fields), POST /api/forcings
 * (a compset's forcing arguments) and POST /api/recipe (the form as YAML,
 * checked). <div id="croc-gen" data-api="..." data-docs="...">: data-api is the
 * server's address ("" for this page's own), data-docs the docs root.
 */
(function () {
  "use strict";

  const root = document.getElementById("croc-gen");
  if (!root) return; // the docs load this on every page

  const API = (root.dataset.api || "").replace(/\/$/, "");
  const DOCS = root.dataset.docs || "";
  const TITLES = {
    grid: "Horizontal grid", topo: "Bathymetry", vgrid: "Vertical grid",
    case: "Case and compset", forcings: "Forcings",
  };

  // What was typed and changed, and the step: kept across reloads (the docs
  // preview reloads on every rebuild).
  const STORE = "croc-gen:" + API;
  const saved = Object.assign({ values: {}, touched: {}, step: 0 }, (() => {
    try { return JSON.parse(sessionStorage.getItem(STORE)); } catch (e) { return null; }
  })());

  let S; // the schema
  const steps = []; // {key, el, fields, choose}
  let current = 0, timer, yamlEl, todoEl, nav, back, next, finish;

  function el(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) e[k] = v;
    e.append(...kids);
    return e;
  }

  function api(path, body) {
    const opts = body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    };
    return fetch(API + path, opts).then((r) => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    });
  }

  // A value as the form shows it: text as is, anything else as JSON.
  const shown = (v) => (v === null || v === undefined ? "" : typeof v === "string" ? v : JSON.stringify(v));

  /* ── Fields ──────────────────────────────────────────────────────────── */

  // A field's input. key is what the saved form knows it by; name is its key
  // in the recipe. A field with choices is a select.
  function field(key, name, def, { choices, hint, onChange } = {}) {
    const required = def === S.required;
    let e;
    if (choices && choices.length) {
      e = el("select");
      if (!required) e.add(new Option("", ""));
      choices.forEach((c) => e.add(new Option(shown(c), shown(c))));
    } else {
      e = el("input", { type: "text", placeholder: required ? "required" : "" });
    }
    const f = { key, name, required, hint, el: e };
    const want = key in saved.values ? saved.values[key] : required ? "" : shown(def);
    e.value = want;
    if (e.tagName === "SELECT" && e.selectedIndex < 0) {
      // Product names match case-insensitively. Otherwise the first option: for
      // a required select, or for a value the options no longer hold (another
      // product's access method), which then counts as changed.
      const o = [...e.options].find((o) => o.value.toLowerCase() === want.toLowerCase());
      e.value = (o || e.options[required ? 0 : 1]).value;
      if (!o && want) changed(f);
    }
    e.addEventListener("input", () => { changed(f); update(); });
    if (onChange) e.addEventListener("change", onChange);
    return f;
  }

  function changed(f) {
    saved.touched[f.key] = true;
    saved.values[f.key] = f.el.value;
  }

  // Required fields, then the optional ones under "More options".
  function rows(parent, fields, open = false) {
    const req = el("div", { className: "croc-rows" });
    const opt = el("div", { className: "croc-rows" });
    fields.forEach((f) => {
      const box = f.required ? req : opt;
      box.append(el("label", { textContent: f.name + (f.required ? " *" : "") }), f.el);
      if (f.hint) box.append(el("small", { className: "croc-hint", textContent: f.hint }));
    });
    if (req.childElementCount) parent.append(req);
    if (opt.childElementCount) {
      parent.append(el("details", { open }, el("summary", { textContent: "More options" }), opt));
    }
  }

  /* ── Steps ───────────────────────────────────────────────────────────── */

  // grid, topo, vgrid and case: the section's fields, and for the first three
  // a select of mom6_forge methods, each with its own fields.
  function buildStep(key) {
    const sec = S[key];
    const choices = sec.choices || {};
    const box = el("fieldset", { className: "croc-step" }, el("legend", { textContent: TITLES[key] }));
    const step = {
      key, el: box,
      fields: Object.entries(sec.fields).map(([n, d]) => field(`${key}.${n}`, n, d, {
        choices: choices[n], onChange: n === "compset" ? loadForcings : null,
      })),
    };
    rows(box, step.fields);
    if (sec.choose) {
      const sel = field(`${key}.${sec.choose}`, sec.choose, S.required, { choices: Object.keys(sec.options) });
      box.append(el("div", { className: "croc-rows" }, el("label", { textContent: sec.choose + " *" }), sel.el));
      step.choose = { field: sel, groups: {} };
      for (const [opt, params] of Object.entries(sec.options)) {
        const g = { el: box.appendChild(el("div")), fields: [] };
        g.fields = Object.entries(params).map(([n, d]) => field(`${key}.${opt}.${n}`, n, d));
        rows(g.el, g.fields, true);
        step.choose.groups[opt] = g;
      }
      const showGroup = () => {
        for (const [opt, g] of Object.entries(step.choose.groups)) g.el.hidden = opt !== sel.el.value;
      };
      sel.el.addEventListener("change", showGroup);
      showGroup();
    }
    return step;
  }

  // The forcings the compset takes, one box per forcing: open when it has a
  // required argument, folded away when it is optional. Picking a product
  // reloads them, for that product's access methods; so does a select that
  // starts on its first option.
  function loadForcings() {
    const step = steps.find((s) => s.key === "forcings");
    const compset = steps.find((s) => s.key === "case").fields.find((f) => f.name === "compset").el.value;
    const valuesOf = () => {
      const values = {};
      step.fields.forEach((f) => { if (f.el.value) values[f.name] = f.el.value; });
      return values;
    };
    const values = valuesOf();
    return api("/api/forcings", { compset, values }).then((specs) => {
      const groups = {};
      specs.forEach((s) => (groups[s.configurator] = groups[s.configurator] || []).push(s));
      step.fields = [];
      step.body.replaceChildren(...Object.entries(groups).map(([name, specs]) => {
        const fields = specs.map((s) => field(`forcings.${s.name}`, s.name, s.required ? S.required : s.default, {
          choices: s.choices, hint: s.comment, onChange: s.choices ? loadForcings : null,
        }));
        step.fields.push(...fields);
        const box = el("div", { className: "croc-cfg" });
        if (specs.some((s) => s.required)) {
          box.append(el("strong", { textContent: name }));
          rows(box, fields, true);
        } else {
          const d = el("details", { open: fields.some((f) => saved.touched[f.key]) },
            el("summary", { textContent: `${name} (optional)` }));
          rows(d, fields, true);
          box.append(d);
        }
        return box;
      }));
      if (JSON.stringify(valuesOf()) !== JSON.stringify(values)) return loadForcings();
      update();
    }).catch(fail);
  }

  /* ── The recipe ──────────────────────────────────────────────────────── */

  // The form as the server takes it: required fields (blank ones it marks to
  // fill in), and the optional ones changed and not blank.
  function sections() {
    const out = {};
    for (const s of steps) {
      const sec = (out[s.key] = {});
      const add = (f) => {
        if (f.required || (saved.touched[f.key] && f.el.value.trim())) sec[f.name] = f.el.value;
      };
      s.fields.forEach(add);
      if (s.choose) {
        sec[s.choose.field.name] = s.choose.field.el.value;
        s.choose.groups[s.choose.field.el.value].fields.forEach(add);
      }
    }
    return out;
  }

  function update() {
    clearTimeout(timer);
    timer = setTimeout(() => api("/api/recipe", { sections: sections() }).then((r) => {
      yamlEl.textContent = r.yaml;
      const todo = r.fill_in.length ? [`Still to fill in: ${r.fill_in.join(", ")}.`] : [];
      if (r.error) todo.push(r.error);
      todoEl.replaceChildren(...todo.map((t) => el("li", { textContent: t })));
      finish.update();
      save();
    }).catch(fail), 150);
  }

  function save() {
    saved.step = current;
    try { sessionStorage.setItem(STORE, JSON.stringify(saved)); } catch (e) { /* private mode */ }
  }

  function fail(err) {
    const msg = `The recipe builder's server didn't answer (${err.message}). ` +
      "Run `crocodash explore` to use it on your own machine.";
    if (todoEl) todoEl.replaceChildren(el("li", { textContent: msg }));
    else root.textContent = msg;
  }

  /* ── Last step: what to run ──────────────────────────────────────────── */

  function buildFinish() {
    const pre = el("pre");
    const box = el("fieldset", { className: "croc-step" },
      el("legend", { textContent: "Create and run" }),
      el("p", {}, "Save the recipe, then on a machine with CESM (",
        el("a", { href: DOCS + "get_started/create_your_own.html", textContent: "more" }), "):"),
      pre);
    return {
      el: box,
      update() {
        const caseroot = (sections().case || {}).caseroot || "<caseroot>";
        pre.textContent = [
          "# make the grids, the case and its forcing, then process the forcing",
          "crocodash create --config recipe.yaml",
          "",
          "# or stop before processing, and process it in a batch job",
          "crocodash create --config recipe.yaml --configure-only",
          `crocodash process --caseroot ${caseroot} --all`,
          "",
          "# build and run",
          `cd ${caseroot} && ./case.build && ./case.submit`,
        ].join("\n");
      },
    };
  }

  /* ── Layout and navigation ───────────────────────────────────────────── */

  function go(i) {
    current = i;
    [...steps.map((s) => s.el), finish.el].forEach((e, j) => (e.hidden = j !== i));
    [...nav.children].forEach((b, j) => b.classList.toggle("croc-on", j === i));
    back.disabled = i === 0;
    next.hidden = i === steps.length;
    save();
  }

  function build() {
    ["grid", "topo", "vgrid", "case"].forEach((k) => steps.push(buildStep(k)));
    const fbox = el("fieldset", { className: "croc-step" }, el("legend", { textContent: TITLES.forcings }));
    steps.push({ key: "forcings", el: fbox, fields: [], body: fbox.appendChild(el("div")) });
    finish = buildFinish();

    nav = el("div", { className: "croc-nav" });
    [...steps.map((s) => TITLES[s.key]), "Create and run"].forEach((t, i) => {
      const b = el("button", { type: "button", textContent: `${i + 1}. ${t}` });
      b.addEventListener("click", () => go(i));
      nav.append(b);
    });
    back = el("button", { type: "button", textContent: "← Back" });
    next = el("button", { type: "button", textContent: "Next →" });
    back.addEventListener("click", () => go(current - 1));
    next.addEventListener("click", () => go(current + 1));

    yamlEl = el("pre", { id: "croc-yaml" });
    todoEl = el("ul", { className: "croc-warn" });
    const copy = el("button", { type: "button", textContent: "Copy" });
    copy.addEventListener("click", () => {
      navigator.clipboard.writeText(yamlEl.textContent);
      copy.textContent = "Copied!";
      setTimeout(() => (copy.textContent = "Copy"), 1500);
    });
    const dl = el("button", { type: "button", textContent: "Download" });
    dl.addEventListener("click", () => {
      const blob = new Blob([yamlEl.textContent], { type: "text/yaml" });
      el("a", { download: "recipe.yaml", href: URL.createObjectURL(blob) }).click();
    });
    const reset = el("button", { type: "button", textContent: "Start over" });
    reset.addEventListener("click", () => { sessionStorage.removeItem(STORE); location.reload(); });

    const form = el("form", { className: "croc-form" }, ...steps.map((s) => s.el), finish.el,
      el("div", { className: "croc-buttons" }, back, next));
    form.addEventListener("submit", (e) => e.preventDefault());
    root.replaceChildren(nav, el("div", { className: "croc-body" }, form,
      el("div", { className: "croc-out" }, el("strong", { textContent: "recipe.yaml" }), todoEl,
        yamlEl, copy, " ", dl, " ", reset)));
    go(Math.min(saved.step || 0, steps.length));
    loadForcings();
  }

  api("/api/schema").then((s) => { S = s; build(); }).catch(fail);
})();
