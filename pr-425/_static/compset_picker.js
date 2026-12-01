// Compset picker on explore/index.html.
//
// All data and code text are written by docs/source/_generate/explorer.py into the page's
// #compset-picker-data JSON; this file only shows them. Picking a component keeps the choices
// valid by moving to the closest compset CESM defines (a tiny version of visualCaseGen's solver).
// docs/check_compset_picker.py clicks through it in a headless browser in CI.
(function () {
  "use strict";

  function esc(text) {
    return String(text).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function init() {
    var root = document.getElementById("compset-picker");
    var dataEl = document.getElementById("compset-picker-data");
    if (!root || !dataEl) return;
    try {
      start(root, JSON.parse(dataEl.textContent));
    } catch (err) {
      root.textContent = "The compset picker failed to load: " + err;
      throw err;
    }
  }

  function start(root, data) {
    var dims = data.dimensions;
    var compsets = data.compsets;
    var forcings = data.forcings;
    var current = compsets.filter(function (c) { return c.alias === "CR_JRA"; })[0] || compsets[0];
    var chosen = {}; // optional forcings switched on
    var lang = "py";

    function agreement(c) {
      return dims.filter(function (d) { return c.choice[d.key] === current.choice[d.key]; }).length;
    }

    // The compset with this component value that changes the fewest other choices.
    function closest(key, value) {
      var best = null;
      compsets.forEach(function (c) {
        if (c.choice[key] === value && (!best || agreement(c) > agreement(best))) best = c;
      });
      return best;
    }

    function select(compset) {
      current = compset;
      chosen = {};
      render();
    }

    function code(which) {
      var parts = [data.head[which]];
      current.required.concat(current.optional).forEach(function (name) {
        var isOn = current.required.indexOf(name) >= 0 || chosen[name];
        if (isOn && forcings[name].code) parts.push(forcings[name].code[which]);
      });
      if (which === "py") parts.push(")");
      return parts.join("\n");
    }

    function render() {
      var html = '<div class="cp-dims">';
      dims.forEach(function (d) {
        html += '<div class="cp-dim"><span class="cp-dim-label">' + esc(d.label) + "</span>";
        d.options.forEach(function (o) {
          var on = current.choice[d.key] === o.value;
          var target = closest(d.key, o.value);
          var moves = target && agreement(target) < dims.length - 1;
          html += '<button type="button" class="cp-option' + (on ? " cp-on" : "") +
            (moves ? " cp-moves" : "") + '" data-dim="' + esc(d.key) + '" data-value="' +
            esc(o.value) + '" title="' + esc(o.value) + (moves ? " (changes other choices)" : "") +
            '">' + esc(o.label) + "</button>";
        });
        html += "</div>";
      });
      html += "</div>";

      html += '<p class="cp-result">Compset <code id="cp-alias">' + esc(current.alias) +
        '</code><br>Long name <code id="cp-lname">' + esc(current.lname) + "</code></p>";

      html += '<ul class="cp-forcings">';
      var off = [];
      function link(name) {
        return '<a href="' + esc(forcings[name].url) + '">' + esc(forcings[name].name) + "</a>";
      }
      current.required.forEach(function (name) {
        html += '<li class="cp-required">' + link(name) + " <em>required</em></li>";
      });
      current.optional.forEach(function (name) {
        html += '<li><label><input type="checkbox" data-forcing="' + esc(name) + '"' +
          (chosen[name] ? " checked" : "") + "> " + link(name) + " <em>optional: " +
          esc(forcings[name].switch) + "</em></label></li>";
      });
      Object.keys(forcings).forEach(function (name) {
        if (current.required.indexOf(name) < 0 && current.optional.indexOf(name) < 0) {
          off.push(forcings[name].name);
        }
      });
      if (off.length) html += '<li class="cp-off">Not available: ' + esc(off.join(", ")) + "</li>";
      html += "</ul>";

      html += '<div class="cp-tabs">';
      [["py", "Python"], ["yaml", "YAML"]].forEach(function (t) {
        html += '<button type="button" class="cp-tab' + (lang === t[0] ? " cp-on" : "") +
          '" data-lang="' + t[0] + '">' + t[1] + "</button>";
      });
      html += '<button type="button" class="cp-copy">Copy</button></div>';
      ["py", "yaml"].forEach(function (which) {
        html += '<pre id="cp-code-' + which + '"' + (which === lang ? "" : " hidden") +
          "><code>" + esc(code(which)) + "</code></pre>";
      });
      root.innerHTML = html;
    }

    root.addEventListener("click", function (e) {
      var el = e.target.closest("button");
      if (!el) return;
      if (el.dataset.dim) select(closest(el.dataset.dim, el.dataset.value));
      else if (el.dataset.lang) { lang = el.dataset.lang; render(); }
      else if (el.classList.contains("cp-copy") && navigator.clipboard) {
        navigator.clipboard.writeText(code(lang));
      }
    });
    root.addEventListener("change", function (e) {
      if (e.target.dataset.forcing) {
        chosen[e.target.dataset.forcing] = e.target.checked;
        render();
      }
    });
    render();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
