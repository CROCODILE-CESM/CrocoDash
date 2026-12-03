/* CrocoDash YAML recipe builder.
 *
 * Fetches /api/data from the local server (crocodash explore, localhost:8766),
 * builds the form, and assembles recipe.yaml as the user types.
 */
(function () {
  "use strict";

  const SERVER = "http://localhost:8766";
  const gen = document.getElementById("croc-gen");
  const yaml = document.getElementById("croc-yaml");
  let D = null;

  /* ── Bootstrap ─────────────────────────────────────────────────────────── */

  async function init() {
    try {
      const r = await fetch(SERVER + "/api/data");
      if (!r.ok) throw new Error("server error");
      D = await r.json();
    } catch {
      yaml.textContent =
        "Start the server, then refresh:\n\n  crocodash explore\n\n" +
        "Or from Python:\n\n" +
        "  import uvicorn\n" +
        "  from CrocoDash.server import app\n" +
        "  uvicorn.run(app, host='localhost', port=8766)";
      return;
    }
    buildForm();
    gen.addEventListener("input", update);
    update();
  }

  /* ── DOM helpers ────────────────────────────────────────────────────────── */

  function mkSel(id, opts) {
    const s = document.createElement("select");
    s.id = id;
    opts.forEach((o) => s.add(new Option(o.label, o.value)));
    return s;
  }

  function mkInput(id, def, param) {
    const inp = document.createElement("input");
    inp.id = id;
    inp.value = def;
    inp.type = /^-?\d/.test(String(def)) ? "number" : "text";
    if (param) inp.dataset.param = param;
    return inp;
  }

  function appendRow(parent, label, el) {
    const lbl = document.createElement("label");
    lbl.textContent = label;
    parent.appendChild(lbl);
    parent.appendChild(el);
  }

  /* ── Form building ──────────────────────────────────────────────────────── */

  function buildSection(container, selectSlot, opts, idPrefix) {
    const s = mkSel(idPrefix + "-type", opts);
    s.addEventListener("change", function () {
      container.querySelectorAll(".param-group").forEach(
        (d) => (d.style.display = "none")
      );
      const target = document.getElementById(idPrefix + "-" + this.value);
      if (target) target.style.display = "";
      update();
    });
    selectSlot.appendChild(s);

    opts.forEach((opt, i) => {
      const div = document.createElement("div");
      div.id = idPrefix + "-" + opt.value;
      div.className = "g-row param-group";
      div.style.display = i === 0 ? "" : "none";
      opt.params.forEach((p) => {
        appendRow(div, p.label, mkInput(idPrefix + "-" + opt.value + "-" + p.name, p.default, p.name));
      });
      container.appendChild(div);
    });
  }

  function buildForm() {
    // Compset selects
    const cf = document.getElementById("croc-compset-fields");
    const dims = [
      ["atm", "Atmosphere"], ["ocn", "Ocean"], ["ice", "Sea ice"],
      ["wav", "Waves"],      ["rof", "Runoff"],
    ];
    dims.forEach(([key, lbl]) => appendRow(cf, lbl, mkSel("croc-" + key, D[key])));

    // Topo
    buildSection(
      document.getElementById("croc-topo-section"),
      document.getElementById("croc-topo-sel"),
      D.topo, "croc-topo"
    );

    // VGrid
    buildSection(
      document.getElementById("croc-vgrid-section"),
      document.getElementById("croc-vgrid-sel"),
      D.vgrid, "croc-vgrid"
    );

    // Ocean product + method
    const pf = document.getElementById("croc-product-fields");
    const fnSel = mkSel("croc-fn", []);
    const refreshFns = () => {
      const prod = D.products.mom6.find(
        (p) => p.value === document.getElementById("croc-product").value
      );
      fnSel.innerHTML = "";
      (prod?.functions || []).forEach((fn) =>
        fnSel.add(new Option(fn.label || fn.name, fn.name))
      );
      update();
    };
    const prodSel = mkSel("croc-product", D.products.mom6);
    prodSel.addEventListener("change", refreshFns);
    appendRow(pf, "Ocean data", prodSel);
    appendRow(pf, "Method", fnSel);
    refreshFns();
  }

  /* ── YAML assembly ──────────────────────────────────────────────────────── */

  function v(id, def = "") {
    const e = document.getElementById(id);
    return e ? e.value || def : def;
  }

  function sectionParams(prefix) {
    const typ = v(prefix + "-type");
    const div = document.getElementById(prefix + "-" + typ);
    if (!div) return "";
    return Array.from(div.querySelectorAll("input"))
      .map((e) => `  ${e.dataset.param}: ${e.value}`)
      .join("\n");
  }

  function compset() {
    const atm = v("croc-atm");
    const pre = D.prefixes[atm] || "2000";
    return (
      `${pre}_DATM%${atm}_SLND_${v("croc-ice")}_` +
      `${v("croc-ocn")}_${v("croc-rof")}_SGLC_${v("croc-wav")}`
    );
  }

  function update() {
    if (!D) return;
    const start = v("croc-start", "2020-01-01");
    const end   = v("croc-end",   "2020-01-08");
    yaml.textContent = [
      "grid:",
      `  lenx: ${v("croc-lenx", "10.0")}`,
      `  leny: ${v("croc-leny", "10.0")}`,
      `  resolution: ${v("croc-resolution", "1.0")}`,
      `  xstart: ${v("croc-xstart", "-60.0")}`,
      `  ystart: ${v("croc-ystart", "30.0")}`,
      "",
      "topo:",
      `  source: ${v("croc-topo-type", "flat")}`,
      `  min_depth: ${v("croc-min-depth", "10.0")}`,
      sectionParams("croc-topo"),
      "",
      "vgrid:",
      `  type: ${v("croc-vgrid-type", "uniform")}`,
      sectionParams("croc-vgrid"),
      "",
      "case:",
      `  name: ${v("croc-name", "my_case")}`,
      `  compset: ${compset()}`,
      `  machine: ${v("croc-machine", "derecho")}`,
      `  project: ${v("croc-project", "ncgd0011")}`,
      "",
      "forcings:",
      `  date_range: ["${start} 00:00:00", "${end} 00:00:00"]`,
      `  product_name: ${v("croc-product")}`,
      `  function_name: ${v("croc-fn")}`,
    ].join("\n");
  }

  /* ── Copy button ────────────────────────────────────────────────────────── */

  document.getElementById("croc-copy").addEventListener("click", function () {
    navigator.clipboard.writeText(yaml.textContent);
    this.textContent = "Copied!";
    setTimeout(() => (this.textContent = "Copy"), 1500);
  });

  init();
})();
