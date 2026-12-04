/* CrocoDash YAML recipe builder.
 *
 * Fills <div id="croc-gen"> with a form built from /api/data (served by
 * `crocodash explore`, localhost:8766) and assembles recipe.yaml, in the
 * format CrocoDash.recipe reads, as the user types. Served by the server
 * itself at / and loaded by the docs page.
 */
(function () {
  "use strict";

  const gen = document.getElementById("croc-gen");
  if (!gen) return; // the docs load this on every page

  // The server's own page sets data-server="" (same origin); the docs page
  // falls back to the default `crocodash explore` port.
  const SERVER = gen.dataset.server ?? "http://localhost:8766";
  let D = null;
  let yamlEl = null;

  /* ── DOM helpers ────────────────────────────────────────────────────────── */

  function el(tag, attrs = {}, ...children) {
    const e = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (k === "dataset") Object.assign(e.dataset, v);
      else if (v !== undefined && v !== null) e[k] = v;
    });
    children.forEach((c) => e.append(c));
    return e;
  }

  function mkSel(id, opts) {
    const s = el("select", { id });
    opts.forEach((o) => s.add(new Option(o.label, o.value)));
    return s;
  }

  function row(parent, label, input) {
    parent.append(el("label", { htmlFor: input.id, textContent: label }), input);
    return input;
  }

  function fieldset(title, ...children) {
    return el("fieldset", {}, el("legend", { textContent: title }), ...children);
  }

  // A text/number input whose value is used as typed.
  function field(parent, id, label, value, type = "text", extra = {}) {
    return row(parent, label, el("input", { id, value, type, ...extra }));
  }

  /* ── Parameter sections (topo / vgrid) ──────────────────────────────────── */

  function paramInput(id, p) {
    if (p.kind === "bool") {
      const s = mkSel(id, [
        { value: "false", label: "false" },
        { value: "true", label: "true" },
      ]);
      s.value = String(p.default);
      return s;
    }
    return el("input", {
      id,
      type: p.kind === "number" ? "number" : "text",
      // Required params start at their example value, so the default recipe runs.
      value: p.default ?? (p.required ? p.placeholder : "") ?? "",
      placeholder: p.required ? "required" : "",
      required: p.required,
      step: p.kind === "number" ? "any" : undefined,
    });
  }

  function paramSection(parent, prefix, opts) {
    const head = el("div", { className: "g-row" });
    const sel = row(head, "Type", mkSel(prefix + "-type", opts));
    parent.append(head);

    opts.forEach((opt, i) => {
      const req = el("div", { className: "g-row" });
      const adv = el("div", { className: "g-row" });
      opt.params.forEach((p) => {
        const inp = paramInput(`${prefix}-${opt.value}-${p.name}`, p);
        inp.dataset.param = p.name;
        inp.dataset.kind = p.kind;
        inp.dataset.default = p.default === null ? "" : String(p.default);
        inp.dataset.required = p.required ? "1" : "";
        row(p.required ? req : adv, p.label + (p.required ? " *" : ""), inp);
      });
      const group = el("div", { id: `${prefix}-${opt.value}`, className: "param-group" }, req);
      if (adv.childElementCount) {
        group.append(el("details", {}, el("summary", { textContent: "Optional" }), adv));
      }
      group.hidden = i !== 0;
      parent.append(group);
    });

    sel.addEventListener("change", () => {
      opts.forEach((o) => {
        document.getElementById(`${prefix}-${o.value}`).hidden = o.value !== sel.value;
      });
    });
  }

  // YAML lines for the visible group: required params always, optional ones
  // only when changed from their default.
  function paramLines(prefix) {
    const group = document.getElementById(`${prefix}-${v(prefix + "-type")}`);
    if (!group) return [];
    return Array.from(group.querySelectorAll("[data-param]"))
      .filter((e) => e.dataset.required || e.value !== e.dataset.default)
      .filter((e) => e.dataset.required || e.value !== "")
      .map((e) => `  ${e.dataset.param}: ${scalar(e.value, e.dataset.kind)}`);
  }

  /* ── Form ───────────────────────────────────────────────────────────────── */

  function buildForm() {
    const left = el("div", { id: "croc-left" });

    const caseRow = el("div", { className: "g-row" });
    field(caseRow, "croc-name", "Case name", "my_case");
    field(caseRow, "croc-cesmroot", "CESM root *", D.cesmroot, "text", {
      placeholder: "/path/to/cesm", required: true,
    });
    field(caseRow, "croc-casedir", "Cases directory", "~/croc_cases");
    field(caseRow, "croc-inputroot", "Input directory", "~/croc_input");
    field(caseRow, "croc-machine", "Machine", "derecho");
    field(caseRow, "croc-project", "Project", "", "text", { placeholder: "optional" });
    left.append(fieldset("Case", caseRow));

    const cf = el("div", { className: "g-row" });
    [["atm", "Atmosphere"], ["ocn", "Ocean"], ["ice", "Sea ice"],
     ["wav", "Waves"], ["rof", "Runoff"]].forEach(([k, lbl]) =>
      row(cf, lbl, mkSel("croc-" + k, D[k]))
    );
    left.append(fieldset("Compset", cf));

    const gr = el("div", { className: "g-row" });
    field(gr, "croc-lenx", "East-west (°)", "10.0", "number", { step: "any" });
    field(gr, "croc-leny", "North-south (°)", "10.0", "number", { step: "any" });
    field(gr, "croc-resolution", "Resolution (°)", "1.0", "number", { step: "any" });
    field(gr, "croc-xstart", "West longitude (°)", "-60.0", "number", { step: "any" });
    field(gr, "croc-ystart", "South latitude (°)", "30.0", "number", { step: "any" });
    left.append(fieldset("Grid", gr));

    const topoMin = el("div", { className: "g-row" });
    field(topoMin, "croc-min-depth", "Min depth (m)", "10.0", "number", { step: "any" });
    const topo = fieldset("Topography", topoMin);
    paramSection(topo, "croc-topo", D.topo);
    left.append(topo);

    const vgrid = fieldset("Vertical grid");
    paramSection(vgrid, "croc-vgrid", D.vgrid);
    left.append(vgrid);

    const fr = el("div", { className: "g-row" });
    field(fr, "croc-start", "Start date", "2020-01-01", "date");
    field(fr, "croc-end", "End date", "2020-01-08", "date");
    const prodSel = row(fr, "Ocean data", mkSel("croc-product", D.products.mom6));
    const fnSel = row(fr, "Method", mkSel("croc-fn", []));
    const refreshFns = () => {
      const prod = D.products.mom6.find((p) => p.value === prodSel.value);
      fnSel.innerHTML = "";
      (prod?.functions || []).forEach((fn) => fnSel.add(new Option(fn.label, fn.name)));
    };
    if (D.products.mom6.some((p) => p.value === "glorys")) prodSel.value = "glorys";
    prodSel.addEventListener("change", refreshFns);
    refreshFns();
    left.append(fieldset("Forcings", fr));

    yamlEl = el("pre", { id: "croc-yaml" });
    const copy = el("button", { id: "croc-copy", type: "button", textContent: "Copy" });
    copy.addEventListener("click", () => {
      navigator.clipboard.writeText(yamlEl.textContent);
      copy.textContent = "Copied!";
      setTimeout(() => (copy.textContent = "Copy"), 1500);
    });
    const right = el("div", { id: "croc-right" },
      el("strong", { textContent: "recipe.yaml" }), yamlEl, copy);

    gen.replaceChildren(left, right);
    // "change" fires after the select handlers above have updated the form.
    gen.addEventListener("input", update);
    gen.addEventListener("change", update);
  }

  /* ── YAML assembly ──────────────────────────────────────────────────────── */

  function v(id) {
    const e = document.getElementById(id);
    return e ? e.value.trim() : "";
  }

  // Quote strings YAML would read as something else (numbers, bools, null,
  // anything with special characters); leave numbers and bools bare.
  function scalar(val, kind = "text") {
    if (val === "") return '""';
    if (kind === "number" && !isNaN(Number(val))) return val;
    if (kind === "bool") return val;
    if (/^[\w\/.~][\w\-\/.~%]*$/.test(val) && isNaN(Number(val)) &&
        !/^(true|false|yes|no|on|off|null|~)$/i.test(val)) return val;
    return JSON.stringify(val);
  }

  function joinPath(dir, name) {
    return dir.replace(/\/+$/, "") + "/" + name;
  }

  function compset() {
    const atm = v("croc-atm");
    const pre = D.prefixes[atm] || "2000";
    return `${pre}_DATM%${atm}_SLND_${v("croc-ice")}_` +
      `${v("croc-ocn")}_${v("croc-rof")}_SGLC_${v("croc-wav")}`;
  }

  function update() {
    if (!D) return;
    const name = v("croc-name") || "my_case";
    const num = (id) => scalar(v(id), "number");
    const lines = [
      "grid:",
      `  name: ${scalar(name)}`,
      `  lenx: ${num("croc-lenx")}`,
      `  leny: ${num("croc-leny")}`,
      `  resolution: ${num("croc-resolution")}`,
      `  xstart: ${num("croc-xstart")}`,
      `  ystart: ${num("croc-ystart")}`,
      "",
      "topo:",
      `  min_depth: ${num("croc-min-depth")}`,
      `  source: ${v("croc-topo-type")}`,
      ...paramLines("croc-topo"),
      "",
      "vgrid:",
      `  type: ${v("croc-vgrid-type")}`,
      ...paramLines("croc-vgrid"),
      "",
      "case:",
      `  cesmroot: ${scalar(v("croc-cesmroot"))}`,
      `  caseroot: ${scalar(joinPath(v("croc-casedir"), name))}`,
      `  inputdir: ${scalar(joinPath(v("croc-inputroot"), name))}`,
      `  compset: ${scalar(compset())}`,
      `  atm_grid_name: ${scalar(D.atm_grid[v("croc-atm")] || "TL319")}`,
      `  machine: ${scalar(v("croc-machine"))}`,
    ];
    if (v("croc-project")) lines.push(`  project: ${scalar(v("croc-project"))}`);
    lines.push(
      "",
      "forcings:",
      `  date_range: ["${v("croc-start")} 00:00:00", "${v("croc-end")} 00:00:00"]`,
      `  product_name: ${scalar(v("croc-product"))}`,
      `  function_name: ${scalar(v("croc-fn"))}`,
    );
    yamlEl.textContent = lines.join("\n") + "\n";
  }

  /* ── Bootstrap ─────────────────────────────────────────────────────────── */

  async function init() {
    try {
      const r = await fetch(SERVER + "/api/data");
      if (!r.ok) throw new Error("server error");
      D = await r.json();
    } catch {
      gen.replaceChildren(el("pre", {
        id: "croc-yaml",
        textContent: "Start the server, then refresh:\n\n  crocodash explore\n",
      }));
      return;
    }
    buildForm();
    update();
  }

  init();
})();
