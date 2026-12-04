/* CrocoDash recipe builder: a stepped form that writes recipe.yaml as you go.
 *
 * Everything it shows comes from CrocoDash.builder.builder_data(), loaded from
 * the URL in <div id="croc-gen" data-src="...">: a static JSON file in the
 * docs, /api/data under `crocodash explore`. data-docs is the docs root that
 * hint links are relative to. This file only renders that data; to add a
 * field, hint or option, change builder.py.
 */
(function () {
  "use strict";

  const root = document.getElementById("croc-gen");
  if (!root) return; // the docs load this on every page

  const DOCS = root.dataset.docs || "";
  const steps = []; // {key, el, warnEl, fields, variant, cfg}
  const chosen = {}; // optional configurators switched on
  let D, combo, yamlEl, nav, back, next;
  let current = 0, reached = 0;

  /* ── Helpers ─────────────────────────────────────────────────────────── */

  function el(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null) continue;
      if (k === "dataset") Object.assign(e.dataset, v);
      else e[k] = v;
    }
    e.append(...kids);
    return e;
  }

  // A YAML scalar: numbers, bools and lists bare, other text quoted when needed.
  function scalar(v) {
    if (v === "") return '""';
    if (/^(-?\d+(\.\d+)?|true|false)$/.test(v) || /^\[.*\]$/.test(v)) return v;
    if (/^[\w\/.~][\w\-\/.~%:]*$/.test(v) && !/^(yes|no|on|off|null)$/i.test(v)) return v;
    return JSON.stringify(v);
  }

  const stepOf = (key) => steps.find((s) => s.key === key);
  const get = (step, n) => step.fields.find((i) => i.f.name === n);
  const caseName = () => get(steps[0], "name").el.value.trim() || "my_case";

  /* ── Fields ──────────────────────────────────────────────────────────── */

  function input(f) {
    let e;
    if (f.kind === "bool") {
      e = el("input", { type: "checkbox", checked: !!f.default });
    } else if (f.kind === "select" || f.kind === "function") {
      e = el("select");
      (f.options || []).forEach((o) => e.add(new Option(o.label, o.value)));
      if (f.default) e.value = f.default;
    } else if (f.kind === "checks") {
      e = el("span", { className: "croc-checks" });
      f.options.forEach((o) =>
        e.append(el("label", {},
          el("input", { type: "checkbox", value: o.value, checked: f.default.includes(o.value) }),
          " " + o.label)));
    } else {
      e = el("input", {
        type: f.kind === "number" ? "number" : f.kind === "date" ? "date" : "text",
        step: f.kind === "number" ? "any" : undefined,
        value: shown(f),
        required: f.required,
        placeholder: f.required ? "required" : "optional",
      });
      if (f.kind === "text") e.setAttribute("list", "croc-paths");
    }
    return { f, el: e };
  }

  // A field's default as the form shows it.
  function shown(f) {
    if (f.default === null || f.default === undefined) return "";
    return f.kind === "json" || f.kind === "checks" ? JSON.stringify(f.default) : String(f.default);
  }

  // An access-method select follows the product select it belongs to.
  function linkFunctions(items) {
    items.filter((i) => i.f.kind === "function").forEach((fn) => {
      const prod = items.find((i) => i.f.name === fn.f.name.replace("function_name", "product_name"));
      if (!prod) return;
      const fill = () => {
        fn.product = prod.f.options.find((o) => o.value === prod.el.value);
        fn.el.replaceChildren(...(fn.product ? fn.product.functions : [])
          .map((m) => new Option(m.label, m.value)));
      };
      prod.el.addEventListener("change", fill);
      fill();
    });
  }

  // The field's YAML value, or "" when empty.
  function value(item) {
    const { f, el: e } = item;
    if (f.kind === "bool") return String(e.checked);
    if (f.kind === "checks") {
      return JSON.stringify([...e.querySelectorAll("input:checked")].map((c) => c.value));
    }
    return String(e.value).trim().replaceAll("{name}", caseName());
  }

  // Lines for these fields: required ones always, optional ones when changed.
  function lines(items) {
    return items
      .filter((i) => i.f.required ||
        (value(i) !== "" && value(i) !== shown(i.f).replaceAll("{name}", caseName())))
      .map((i) => `  ${i.f.name}: ${scalar(value(i))}`);
  }

  function rows(parent, items) {
    const req = el("div", { className: "croc-rows" });
    const opt = el("div", { className: "croc-rows" });
    items.forEach((i) => {
      const box = i.f.required ? req : opt;
      box.append(el("label", { textContent: i.f.label + (i.f.required ? " *" : "") }), i.el);
      if (i.f.hint) box.append(el("small", { className: "croc-hint", textContent: i.f.hint }));
    });
    parent.append(req);
    if (opt.childElementCount) {
      parent.append(el("details", {}, el("summary", { textContent: "More options" }), opt));
    }
  }

  /* ── Steps ───────────────────────────────────────────────────────────── */

  function hints(key) {
    const ul = el("ul", { className: "croc-tips" });
    (D.hints[key] || []).forEach((h) => {
      const li = el("li", { textContent: h.text + " " });
      if (h.ref) li.append(el("a", { href: DOCS + h.ref, target: "_blank", textContent: "More" }));
      ul.append(li);
    });
    return ul.childElementCount ? ul : "";
  }

  function buildStep(s) {
    const box = el("fieldset", { className: "croc-step" }, el("legend", { textContent: s.title }));
    const step = { key: s.key, el: box, fields: s.fields.map(input) };
    if (s.key === "case") buildCompset(box);
    rows(box, step.fields);
    linkFunctions(step.fields);

    if (s.variant) {
      const sel = el("select");
      s.variant.options.forEach((o) => sel.add(new Option(o.label, o.value)));
      box.append(el("div", { className: "croc-rows" },
        el("label", { textContent: s.variant.name + " *" }), sel));
      step.variant = { name: s.variant.name, el: sel, groups: {} };
      s.variant.options.forEach((o, n) => {
        const items = o.fields.map(input);
        const g = el("div", { hidden: n > 0 });
        rows(g, items);
        box.append(g);
        step.variant.groups[o.value] = { el: g, items };
      });
      sel.addEventListener("change", () => {
        for (const [k, g] of Object.entries(step.variant.groups)) g.el.hidden = k !== sel.value;
      });
    }
    if (s.key === "forcings") step.cfgBox = box.appendChild(el("div"));
    step.warnEl = box.appendChild(el("ul", { className: "croc-warn" }));
    box.append(hints(s.key));
    return step;
  }

  function buildCompset(box) {
    const C = D.compsets;
    if (!C.combos.length) {
      box.append(el("p", { className: "croc-warn",
        textContent: "This build had no CESM checkout (CESMROOT unset), so there are no compsets." }));
      return;
    }
    const pick = el("div", { className: "croc-rows" });
    const selects = {};
    C.dimensions.forEach((d) => {
      const s = el("select", { dataset: { dim: d.key } });
      d.options.forEach((o) => s.add(new Option(o.label, o.value)));
      selects[d.key] = s;
      pick.append(el("label", { textContent: d.label }), s);
    });
    const result = el("p", { className: "croc-result" });
    box.append(pick, result);

    // The combination with the changed component that keeps the most other choices.
    function closest(key) {
      const score = (c) => C.dimensions.filter((d) => c.choice[d.key] === selects[d.key].value).length;
      return C.combos.filter((c) => c.choice[key] === selects[key].value)
        .sort((a, b) => score(b) - score(a))[0];
    }
    function show(c) {
      combo = c;
      C.dimensions.forEach((d) => (selects[d.key].value = c.choice[d.key]));
      result.replaceChildren("Compset ", el("code", { textContent: c.lname }),
        c.alias ? ` (alias ${c.alias})` : "",
        c.atm_grid_name ? `, atm_grid_name ${c.atm_grid_name}` : "");
      buildForcings();
    }
    pick.addEventListener("change", (e) => show(closest(e.target.dataset.dim)));
    buildCompset.start = () =>
      show(C.combos.find((c) => c.alias === "CR_JRA") || C.combos[0]);
  }

  // The forcings the chosen compset needs or allows, with their arguments.
  function buildForcings() {
    const step = stepOf("forcings");
    if (!step || !combo) return;
    step.cfg = [];
    step.cfgBox.replaceChildren();
    const add = (name, how) => {
      const c = D.configurators[name];
      const on = how !== "optional" || !!chosen[name];
      const head = el("div", { className: "croc-cfg-head" });
      if (how === "optional") {
        const cb = el("input", { type: "checkbox", checked: on });
        cb.addEventListener("change", () => { chosen[name] = cb.checked; buildForcings(); update(); });
        head.append(el("label", {}, cb, ` ${name}`));
      } else {
        head.append(el("strong", { textContent: name }));
      }
      head.append(" ", el("em", { textContent: how }), " ",
        el("a", { href: DOCS + c.ref, target: "_blank", textContent: "arguments" }));
      const sec = el("div", { className: "croc-cfg" }, head);
      if (on && c.fields.length) {
        const items = c.fields.map(input);
        rows(sec, items);
        linkFunctions(items);
        step.cfg.push(...items);
      }
      step.cfgBox.append(sec);
    };
    combo.required.forEach((n) => add(n, "required"));
    combo.auto.forEach((n) => add(n, "on automatically"));
    combo.optional.forEach((n) => add(n, "optional"));
    const used = [...combo.required, ...combo.auto, ...combo.optional];
    const off = Object.keys(D.configurators).filter((n) => !used.includes(n));
    if (off.length) step.cfgBox.append(el("p", { className: "croc-off",
      textContent: "Not available with this compset: " + off.join(", ") }));
  }

  /* ── YAML and checks ─────────────────────────────────────────────────── */

  function section(step) {
    const out = [step.key + ":"];
    if (step.key === "case" && combo) {
      out.push(`  compset: ${scalar(combo.lname)}`);
      if (combo.atm_grid_name) out.push(`  atm_grid_name: ${combo.atm_grid_name}`);
    }
    if (step.key === "forcings") {
      const d = (n) => value(get(step, n));
      out.push(`  date_range: ["${d("start")} 00:00:00", "${d("end")} 00:00:00"]`);
      out.push(...lines(step.fields.filter((i) => !["start", "end"].includes(i.f.name))));
      out.push(...lines(step.cfg || []));
      return out;
    }
    out.push(...lines(step.fields));
    if (step.variant) {
      out.push(`  ${step.variant.name}: ${step.variant.el.value}`);
      out.push(...lines(step.variant.groups[step.variant.el.value].items));
    }
    return out;
  }

  // What the user may have missed, per step.
  function warnings(step) {
    const w = [];
    let items = [...step.fields, ...(step.cfg || [])];
    if (step.variant) items = items.concat(step.variant.groups[step.variant.el.value].items);
    items.filter((i) => i.f.required && value(i) === "")
      .forEach((i) => w.push(`${i.f.label} is required.`));
    const num = (n) => Number(value(get(step, n)));
    if (step.key === "grid") {
      const nx = num("lenx") / num("resolution"), ny = num("leny") / num("resolution");
      if (nx && ny) {
        w.push(`${Math.round(nx)} × ${Math.round(ny)} grid: ` +
          `${Math.round(nx * ny).toLocaleString()} columns.`);
        if (nx * ny > 1e6) w.push("Over a million columns: forcing processing will take a long time.");
      }
      if (num("ystart") < -90 || num("ystart") + num("leny") > 90) w.push("The grid runs past a pole.");
    }
    if (step.key === "case") {
      if (value(get(step, "machine")) === "derecho" && !value(get(step, "project")))
        w.push("Derecho needs a project code to submit jobs.");
      if (combo && combo.note) w.push(combo.note);
    }
    if (step.key === "forcings") {
      if (value(get(step, "end")) <= value(get(step, "start")))
        w.push("The end date must be after the start date.");
      const fn = get(step, "function_name");
      const machine = value(get(stepOf("case"), "machine"));
      if (/rda/.test(value(fn)) && machine !== "derecho")
        w.push(`${value(fn)} only works on GLADE (machine derecho).`);
      const m = fn.product && fn.product.functions.find((x) => x.value === value(fn));
      if (m && m.how) w.push(m.how);
    }
    return w;
  }

  function update() {
    const shownSteps = steps.slice(0, Math.min(reached, steps.length - 1) + 1);
    yamlEl.textContent = shownSteps.map((s) => section(s).join("\n")).join("\n\n") + "\n";
    steps.forEach((s) => s.warnEl.replaceChildren(...warnings(s).map((t) => el("li", { textContent: t }))));
    finish.update();
  }

  /* ── Last step: what to run ──────────────────────────────────────────── */

  const finish = {
    build() {
      this.pre = el("pre");
      const dl = el("button", { type: "button", textContent: "Download recipe.yaml" });
      dl.addEventListener("click", () => {
        const blob = new Blob([yamlEl.textContent], { type: "text/yaml" });
        el("a", { download: "recipe.yaml", href: URL.createObjectURL(blob) }).click();
      });
      this.el = el("fieldset", { className: "croc-step" },
        el("legend", { textContent: "Create and run" }),
        el("p", { textContent: "Save the recipe, then on a machine with CESM:" }), this.pre, dl,
        hints("create"));
      return this.el;
    },
    update() {
      const caseroot = value(get(stepOf("case"), "caseroot"));
      this.pre.textContent = [
        "# make the grids, the case and its forcing, then process the forcing",
        "crocodash create --config recipe.yaml",
        "",
        "# or stop before processing, and process it in a batch job",
        "crocodash create --config recipe.yaml --configure-only",
        `crocodash process --caseroot ${caseroot} --all`,
        "",
        "# build and run",
        `cd ${caseroot} && ./case.build && ./case.submit`,
        "",
        "# write the case back out as a recipe, to share or copy it",
        `crocodash dump --caseroot ${caseroot}`,
      ].join("\n");
    },
  };

  /* ── Layout and navigation ───────────────────────────────────────────── */

  function go(i) {
    current = i;
    reached = Math.max(reached, i);
    [...steps.map((s) => s.el), finish.el].forEach((e, j) => (e.hidden = j !== i));
    [...nav.children].forEach((b, j) => {
      b.classList.toggle("croc-on", j === i);
      b.disabled = j > reached + 1;
    });
    back.disabled = i === 0;
    next.hidden = i === steps.length;
    update();
  }

  function build() {
    D.steps.forEach((s) => steps.push(buildStep(s)));
    if (buildCompset.start) buildCompset.start();

    const paths = el("datalist", { id: "croc-paths" });
    Object.values(D.known_paths).forEach((m) => Object.values(m)
      .filter((p) => p.startsWith("/")).forEach((p) => paths.append(el("option", { value: p }))));

    nav = el("div", { className: "croc-nav" });
    [...D.steps.map((s) => s.title), "Create and run"].forEach((t, i) => {
      const b = el("button", { type: "button", textContent: `${i + 1}. ${t}` });
      b.addEventListener("click", () => go(i));
      nav.append(b);
    });
    back = el("button", { type: "button", textContent: "← Back" });
    next = el("button", { type: "button", textContent: "Next →" });
    back.addEventListener("click", () => go(current - 1));
    next.addEventListener("click", () => go(current + 1));

    yamlEl = el("pre", { id: "croc-yaml" });
    const copy = el("button", { type: "button", textContent: "Copy" });
    copy.addEventListener("click", () => {
      navigator.clipboard.writeText(yamlEl.textContent);
      copy.textContent = "Copied!";
      setTimeout(() => (copy.textContent = "Copy"), 1500);
    });

    const form = el("form", { className: "croc-form" }, ...steps.map((s) => s.el), finish.build(),
      el("div", { className: "croc-buttons" }, back, next));
    form.addEventListener("submit", (e) => e.preventDefault());
    root.replaceChildren(paths, nav, el("div", { className: "croc-body" }, form,
      el("div", { className: "croc-out" }, el("strong", { textContent: "recipe.yaml" }), yamlEl, copy)));
    root.addEventListener("input", update);
    root.addEventListener("change", update);
    go(0);
  }

  fetch(root.dataset.src || "/api/data")
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { D = d; build(); })
    .catch((err) => {
      root.textContent = `The recipe builder couldn't load its data (${err}). ` +
        "Run `crocodash explore` to serve it.";
    });
})();
