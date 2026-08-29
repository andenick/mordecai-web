/* =============================================================================
   Arcanum Site Kit — ark-plotly.js — v1.2
   ONE shared Plotly standard for every site: transparent backgrounds, fonts +
   grid + colorway driven by the kit `--ark-*` tokens, fully dark/light aware,
   re-themes live on the `ark:themechange` event (from the kit theme toggle),
   and a trimmed modebar with PNG export + a custom "Download data (CSV)" button.

   Dependency-free except window.Plotly (load plotly.min.js BEFORE this file).
   Usage:
     ArkPlotly.plot("chart_id", traces, {xaxis:{title:"%"}});   // preferred
     // or, for hand-rolled Plotly.newPlot calls, theme them:
     Plotly.newPlot(id, traces, ArkPlotly.layout(extra), ArkPlotly.config());
   All plotted divs auto-re-theme when the user toggles light/dark.
   ============================================================================= */
(function () {
  "use strict";
  var DOC = document, REG = []; // registry of {id, getRows} for re-theme + CSV

  function isDark() {
    var t = DOC.documentElement.dataset.theme;
    if (t === "dark") return true;
    if (t === "light") return false;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function tok(name, fallback) {
    var v = getComputedStyle(DOC.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fallback;
  }
  /* ── Colorway: accent-led, and DEDUPED against the accent (v1.3, 2026-08-16) ──
     The categorical colorway is `[accent, …fixed tail]`. Six of the estate's site
     accents ARE literal members of that tail (volcker #b8860b, shaikh #0d9488,
     methodex #7c4dff, lewis #dc2626, gerhard #15803d, hmda #0891b2), so slot 0 and
     one tail slot rendered at the SAME hex — measured ΔE00 0.00 on volcker's
     4-series charts, i.e. two legend entries the reader cannot tell apart
     (LENS_visual 2026-08-16, P1). Two more accents sit inside the ΔE00-10 gate of a
     tail entry without being identical (freenic 4.14, leontief 7.77).

     Rule: SUBSTITUTE, never remove. A colliding tail entry is replaced in place from
     a reserve list, so every series keeps its index — a site whose accent clears the
     gate against every tail entry gets a byte-identical colorway (measured: 10 of the
     18 shipped accents are unchanged; the 8 that change each change exactly one slot).

     Metrics: collision is CIEDE2000 < 10 under NORMAL vision (the minimal, auditable
     trigger). The replacement is then chosen to maximise its minimum ΔE00 against
     every retained colour under normal + deuteranopia + protanopia, tie-broken by
     reserve order — so the substitute is CVD-robust even though the trigger is not.
     Tritanopia is excluded on purpose: the simplified tritan matrix is the least
     reliable of the three (LENS_visual P3) and gating on it would rewrite nearly
     every site's palette. Residual intra-tail CVD pairs (e.g. #0d9488/#0891b2 6.47
     deuteranopic) are NOT addressed here — that is a whole-palette repick, tracked
     separately as LENS_visual P2. */
  var COLORWAY_TAIL = ["#6b7280", "#0d9488", "#b8860b", "#7c4dff", "#dc2626", "#15803d", "#0891b2"];
  var COLORWAY_RESERVE = ["#a21caf", "#334155", "#0369a1", "#7e22ce", "#4d7c0f", "#9a3412", "#1d4ed8", "#be123c"];
  var DE_GATE = 10;
  var CW_CACHE = {};

  function hexToRgb(h) {
    h = String(h || "").trim().replace(/^#/, "");
    if (h.length === 3) h = h.charAt(0) + h.charAt(0) + h.charAt(1) + h.charAt(1) + h.charAt(2) + h.charAt(2);
    if (!/^[0-9a-fA-F]{6}$/.test(h)) return null;
    return [parseInt(h.substr(0, 2), 16), parseInt(h.substr(2, 2), 16), parseInt(h.substr(4, 2), 16)];
  }
  function srgbLin(c) { c = c / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  function srgbUnlin(c) {
    c = c < 0 ? 0 : (c > 1 ? 1 : c);
    var v = c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
    return Math.max(0, Math.min(255, v * 255));
  }
  function rgbToLab(rgb) {
    var r = srgbLin(rgb[0]), g = srgbLin(rgb[1]), b = srgbLin(rgb[2]);
    var x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047;
    var y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b);
    var z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883;
    function f(t) { return t > 216 / 24389 ? Math.pow(t, 1 / 3) : (841 / 108) * t + 4 / 29; }
    var fx = f(x), fy = f(y), fz = f(z);
    return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
  }
  // Vienot-style dichromat simulation, applied in LINEAR sRGB.
  var CVD_M = {
    deuteranopia: [[0.625, 0.375, 0.0], [0.70, 0.30, 0.0], [0.0, 0.30, 0.70]],
    protanopia: [[0.1121, 0.8853, -0.0005], [0.1127, 0.8897, -0.0001], [0.0045, 0.0, 1.0]]
  };
  function simulate(rgb, model) {
    var m = CVD_M[model]; if (!m) return rgb;
    var r = srgbLin(rgb[0]), g = srgbLin(rgb[1]), b = srgbLin(rgb[2]);
    return [srgbUnlin(m[0][0] * r + m[0][1] * g + m[0][2] * b),
            srgbUnlin(m[1][0] * r + m[1][1] * g + m[1][2] * b),
            srgbUnlin(m[2][0] * r + m[2][1] * g + m[2][2] * b)];
  }
  function ciede2000(l1, l2) {
    var rad = Math.PI / 180, deg = 180 / Math.PI;
    var L1 = l1[0], a1 = l1[1], b1 = l1[2], L2 = l2[0], a2 = l2[1], b2 = l2[2];
    var C1 = Math.sqrt(a1 * a1 + b1 * b1), C2 = Math.sqrt(a2 * a2 + b2 * b2);
    var Cb = (C1 + C2) / 2;
    var G = Cb > 0 ? 0.5 * (1 - Math.sqrt(Math.pow(Cb, 7) / (Math.pow(Cb, 7) + Math.pow(25, 7)))) : 0.5;
    var a1p = (1 + G) * a1, a2p = (1 + G) * a2;
    var C1p = Math.sqrt(a1p * a1p + b1 * b1), C2p = Math.sqrt(a2p * a2p + b2 * b2);
    var h1p = (b1 || a1p) ? ((Math.atan2(b1, a1p) * deg + 360) % 360) : 0;
    var h2p = (b2 || a2p) ? ((Math.atan2(b2, a2p) * deg + 360) % 360) : 0;
    var dLp = L2 - L1, dCp = C2p - C1p, dhp = 0;
    if (C1p * C2p !== 0) {
      dhp = h2p - h1p;
      if (dhp > 180) dhp -= 360; else if (dhp < -180) dhp += 360;
    }
    var dHp = 2 * Math.sqrt(C1p * C2p) * Math.sin((dhp * rad) / 2);
    var Lbp = (L1 + L2) / 2, Cbp = (C1p + C2p) / 2, hbp;
    if (C1p * C2p === 0) hbp = h1p + h2p;
    else if (Math.abs(h1p - h2p) > 180) hbp = (h1p + h2p) < 360 ? (h1p + h2p + 360) / 2 : (h1p + h2p - 360) / 2;
    else hbp = (h1p + h2p) / 2;
    var T = 1 - 0.17 * Math.cos((hbp - 30) * rad) + 0.24 * Math.cos(2 * hbp * rad)
          + 0.32 * Math.cos((3 * hbp + 6) * rad) - 0.20 * Math.cos((4 * hbp - 63) * rad);
    var dTh = 30 * Math.exp(-Math.pow((hbp - 275) / 25, 2));
    var Rc = Cbp > 0 ? 2 * Math.sqrt(Math.pow(Cbp, 7) / (Math.pow(Cbp, 7) + Math.pow(25, 7))) : 0;
    var Sl = 1 + (0.015 * Math.pow(Lbp - 50, 2)) / Math.sqrt(20 + Math.pow(Lbp - 50, 2));
    var Sc = 1 + 0.045 * Cbp, Sh = 1 + 0.015 * Cbp * T;
    var Rt = -Math.sin(2 * dTh * rad) * Rc;
    return Math.sqrt(Math.pow(dLp / Sl, 2) + Math.pow(dCp / Sc, 2) + Math.pow(dHp / Sh, 2)
                     + Rt * (dCp / Sc) * (dHp / Sh));
  }
  function deMin(h1, h2, models) {
    var r1 = hexToRgb(h1), r2 = hexToRgb(h2);
    if (!r1 || !r2) return Infinity;          // unparseable -> never treated as a collision
    var best = Infinity;
    for (var i = 0; i < models.length; i++) {
      var d = ciede2000(rgbToLab(simulate(r1, models[i])), rgbToLab(simulate(r2, models[i])));
      if (d < best) best = d;
    }
    return best;
  }
  var M_NORMAL = ["normal"], M_CVD = ["normal", "deuteranopia", "protanopia"];

  function buildColorway(accent) {
    if (CW_CACHE[accent]) return CW_CACHE[accent];
    var out = [accent].concat(COLORWAY_TAIL);
    if (hexToRgb(accent)) {                    // non-hex accent (e.g. a named colour) -> leave as-is
      for (var i = 1; i < out.length; i++) {
        if (deMin(out[i], accent, M_NORMAL) >= DE_GATE) continue;
        var keep = out.slice(0, i).concat(out.slice(i + 1));
        var best = null, bestScore = -1;
        for (var c = 0; c < COLORWAY_RESERVE.length; c++) {
          var cand = COLORWAY_RESERVE[c], score = Infinity;
          for (var k = 0; k < keep.length; k++) score = Math.min(score, deMin(cand, keep[k], M_CVD));
          if (score > bestScore) { bestScore = score; best = cand; }
        }
        out[i] = best;
      }
    }
    CW_CACHE[accent] = out;
    return out;
  }

  function palette() {
    var accent = tok("--ark-accent", "#1565c0");
    return {
      fg: tok("--ark-fg", isDark() ? "#e7edf3" : "#14181d"),
      dim: tok("--ark-fg-dim", isDark() ? "#9aa7b4" : "#5a6673"),
      line: tok("--ark-line", isDark() ? "#2a313b" : "#dde3ea"),
      accent: accent,
      // a small accent-led categorical colorway (accent first, then neutral-distinct
      // hues), with any accent-colliding tail entry substituted in place — see above.
      colorway: buildColorway(accent)
    };
  }

  // Broken-/dual-axis y-title de-dup (F-9B-05). A broken-axis chart stacks two
  // cartesian subplots (yaxis + yaxis2, on separate `domain`s) for series on very
  // different scales. Plotly gives each subplot its own y-title; when both carry the
  // SAME string they render stacked/overlapping in the left margin as garbled doubled
  // text. Fix: keep the shared y-title on ONE axis only and blank the duplicates, so a
  // single legible label remains. Distinct short per-panel titles are left untouched.
  function titleText(t) {
    if (t == null) return "";
    return String(typeof t === "object" ? (t.text || "") : t).trim();
  }
  function dedupeAxisTitles(lay) {
    if (!lay) return lay;
    var keys = Object.keys(lay).filter(function (k) { return /^yaxis\d*$/.test(k); });
    if (keys.length < 2) return lay;   // single-panel chart — nothing to de-dup
    var seen = {};
    keys.forEach(function (k) {
      var ax = lay[k]; if (!ax || typeof ax !== "object") return;
      var txt = titleText(ax.title);
      if (!txt) return;
      if (seen[txt]) {                 // a prior axis already owns this exact title -> blank this one
        ax.title = (ax.title && typeof ax.title === "object") ? Object.assign({}, ax.title, { text: "" }) : "";
      } else { seen[txt] = true; }
    });
    return lay;
  }

  function layout(extra) {
    var p = palette();
    var base = {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif", size: 13, color: p.fg },
      colorway: p.colorway,
      margin: { l: 60, r: 20, t: 16, b: 44 },
      xaxis: { gridcolor: p.line, zerolinecolor: p.line, linecolor: p.line, tickfont: { color: p.dim }, title: { font: { color: p.dim } } },
      yaxis: { gridcolor: p.line, zerolinecolor: p.line, linecolor: p.line, tickfont: { color: p.dim }, title: { font: { color: p.dim } } },
      // Universal Graph Contract: legend ALWAYS below the plot (never on top / overlapping the axis)
      legend: { orientation: "h", x: 0, xanchor: "left", y: -0.18, yanchor: "top", font: { color: p.fg } },
      // tooltip colors from --ark-* tokens (fixes the white-box / white-on-white hover bug)
      hoverlabel: { bgcolor: tok("--ark-bg-soft", isDark() ? "#161b22" : "#ffffff"), bordercolor: p.line, font: { family: "system-ui,sans-serif", color: p.fg } }
    };
    return dedupeAxisTitles(deepMerge(base, extra || {}));
  }

  // CSV export of a chart's traces (the "download data" affordance).
  function tracesToCsv(div) {
    var data = (div && div.data) || [];
    if (!data.length) return "";
    var rows = [], header = ["series", "x", "y"];
    rows.push(header.join(","));
    data.forEach(function (t) {
      var name = (t.name || t.type || "series");
      var xs = t.x || t.labels || [], ys = t.y || t.values || [];
      var n = Math.max(xs.length, ys.length);
      for (var i = 0; i < n; i++) rows.push([csv(name), csv(xs[i]), csv(ys[i])].join(","));
    });
    return rows.join("\n");
  }
  function csv(v) { v = (v == null ? "" : String(v)); return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }
  function downloadCsv(div, filename) {
    var text = tracesToCsv(div); if (!text) return;
    var blob = new Blob([text], { type: "text/csv;charset=utf-8" });
    var a = DOC.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = (filename || div.id || "chart") + ".csv"; DOC.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }

  function config(opts) {
    opts = opts || {};
    return {
      responsive: true, displaylogo: false, displayModeBar: opts.modeBar === false ? false : "hover",
      modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
      modeBarButtonsToAdd: [{
        name: "Download data (CSV)", icon: (window.Plotly && Plotly.Icons && Plotly.Icons.disk) || undefined,
        click: function (gd) { downloadCsv(gd, opts.filename); }
      }],
      toImageButtonOptions: { format: "png", scale: 2 }
    };
  }

  function debounce(fn, ms) {
    var t; return function () { clearTimeout(t); t = setTimeout(fn, ms || 120); };
  }
  // Universal Graph Contract: a chart title must fit its box at every width and
  // never truncate/overflow. Plotly titles don't wrap, so we wrap long titles at word
  // boundaries and scale the font to the container width (and restore the full title
  // when the box is wide again). Width-aware so desktop keeps its one-line title.
  function wrapText(s, max) {
    var words = String(s).split(/\s+/), lines = [], cur = "";
    words.forEach(function (w) {
      if (cur && (cur + " " + w).length > max) { lines.push(cur); cur = w; }
      else { cur = cur ? cur + " " + w : w; }
    });
    if (cur) lines.push(cur);
    return lines.join("<br>");
  }
  function responsiveTitle(div) {
    if (!div || !div.layout || !div.layout.title) return;
    if (div._arkTitleText == null) div._arkTitleText = (div.layout.title.text || "");
    var full = div._arkTitleText;
    if (!full) return;
    var plain = full.replace(/<br>/g, " ");
    var w = div.clientWidth || 600;
    var perLine = Math.max(16, Math.floor(w / 9.5));   // approx chars that fit one line
    var size = w < 480 ? 14 : (w < 640 ? 16 : 18);
    var wrapped = plain.length > perLine ? wrapText(plain, perLine) : plain;
    var t = div.layout.title;
    var changed = (t.text || "") !== wrapped || !t.font || t.font.size !== size;
    if (changed) {
      try { Plotly.relayout(div, { "title.text": wrapped, "title.font.size": size,
        "margin.t": wrapped.indexOf("<br>") >= 0 ? 70 : 52 }); } catch (e) {}
    }
  }
  // Universal Graph Contract: the drawing must fit INSIDE its card, never spill over the
  // border. Plotly's `responsive:true` autosize measures the host element's BORDER box
  // (offsetHeight) but then renders into that element's CONTENT box. `.ark-chart` is both
  // the Plotly host and a bordered card (1px border + padding), so Plotly draws a canvas
  // taller than the room it actually has, and the bottom of the drawing — the x-axis
  // title, which Plotly places last — hangs below the card border. That was the
  // "x-axis title clipped by 9px" defect: 8+8 padding + 1+1 border = 18px of canvas with
  // nowhere to go, 9px of it past the border. It is invisible on charts with no x-axis
  // title (why gerhard looked fine) and on charts whose caller set a large enough
  // margin.b, which is why it read as a per-site quirk rather than one kit bug.
  // Pin the height to the measured content box so the canvas fits by construction, at
  // every width, regardless of what margins a caller passes.
  function fitHeight(div) {
    if (!div || !window.Plotly) return;
    var cs = getComputedStyle(div);
    // clientHeight excludes the border but INCLUDES padding — subtract it to get content.
    var h = Math.floor(div.clientHeight
      - (parseFloat(cs.paddingTop) || 0) - (parseFloat(cs.paddingBottom) || 0));
    if (!(h > 0)) return;
    // Idempotence guard: only relayout when the height is actually wrong. Without this the
    // ResizeObserver below and this call could ping-pong.
    if (div._fullLayout && Math.abs((div._fullLayout.height || 0) - h) < 1) return;
    try { Plotly.relayout(div, { height: h }); } catch (e) {}
  }

  // Universal Graph Contract: the legend lives BELOW the plot — and must not sit ON the
  // x-axis TITLE. `legend.y` is a fraction of the PLOT height, so the fixed -0.18 that
  // clears the title on a wide chart stops clearing it once the plot is short and the
  // horizontal legend wraps to 2-3 rows: measured 10px of glyph-on-glyph overlap at
  // 390px on volcker /aggregate and the landing ribbon (LENS_visual 2026-08-16, P2), and
  // a 3px hairline at 1024px (P3). Fixed by MEASURING the rendered x-title and legend
  // boxes and pushing the legend down by exactly the shortfall, keeping it below.
  // Single pass per rendered width (`_arkLegW`), and margin.b grows by the same amount so
  // the legend still lands inside the card. Height is already pinned by fitHeight(), so
  // this relayout cannot change clientHeight and cannot re-trigger the ResizeObserver.
  var LEGEND_CLEARANCE = 6;      // px of daylight between x-title box and legend box
  var LEGEND_MAX_SHIFT = 140;    // px — never push the legend off the card
  var LEGEND_MAX_PASSES = 3;     // growing margin.b shrinks the plot, so re-measure
  function clearLegend(div, pass) {
    pass = pass || 0;
    if (!div || !window.Plotly || !div._fullLayout) return;
    var lay = div._fullLayout;
    if (!lay.legend || lay.legend.orientation !== "h" || lay.showlegend === false) return;
    var w = div.clientWidth || 0;
    if (pass === 0 && div._arkLegW === w) return;   // already solved at this width
    var titleEl = div.querySelector(".xtitle");
    var legEl = div.querySelector("g.legend");
    if (!titleEl || !legEl) { div._arkLegW = w; return; }
    var t = titleEl.getBoundingClientRect(), l = legEl.getBoundingClientRect();
    if (!(t.height > 0) || !(l.height > 0)) return;
    var shift = LEGEND_CLEARANCE - (l.top - t.bottom);
    div._arkLegW = w;
    if (shift <= 0) return;                         // clear — converged
    shift = Math.min(shift, LEGEND_MAX_SHIFT);
    var m = lay.margin || {};
    var ph = (lay.height || 0) - (m.t || 0) - (m.b || 0);
    if (!(ph > 0)) return;
    var y = ((lay.legend.y == null) ? -0.18 : lay.legend.y) - (shift / ph);
    try {
      var pr = Plotly.relayout(div, { "legend.y": y, "margin.b": (m.b || 44) + shift });
      // Raising margin.b shrinks the plot area, which moves BOTH boxes — so re-measure
      // and correct the residual, bounded to LEGEND_MAX_PASSES. Every pass only ever
      // increases margin.b (shift > 0 is the loop condition), so this cannot oscillate.
      if (pr && pr.then && pass + 1 < LEGEND_MAX_PASSES) {
        pr.then(function () { clearLegend(div, pass + 1); });
      }
    } catch (e) {}
  }

  function plot(id, traces, extra, opts) {
    var div = (typeof id === "string") ? DOC.getElementById(id) : id;
    if (!div || !window.Plotly) return Promise.resolve(div);
    return Plotly.newPlot(div, traces, layout(extra), config(opts)).then(function () {
      register(div, extra, opts);
      responsiveTitle(div);
      fitHeight(div);
      clearLegend(div);
      // re-fit on container resize (debounced) — prevents clipped / off-graph renders on
      // relayout. Plotly.Plots.resize() re-derives the size from offsetHeight, so it
      // reintroduces the border-box overshoot every time — fitHeight must run after it.
      if (window.ResizeObserver && !div._arkRO) {
        div._arkRO = new ResizeObserver(debounce(function () {
          try { Plotly.Plots.resize(div); responsiveTitle(div); fitHeight(div); clearLegend(div); } catch (e) {}
        }, 120));
        div._arkRO.observe(div);
      }
      return div;
    });
  }
  function register(div, extra, opts) {
    if (!div) return;
    if (!REG.some(function (r) { return r.div === div; })) REG.push({ div: div, extra: extra, opts: opts });
  }
  function reThemeAll() {
    if (!window.Plotly) return;
    REG.forEach(function (r) {
      if (!DOC.body.contains(r.div)) return;
      // Plotly.react diffs against the current data — no ghost/phantom trace that relayout(full-layout) caused
      // react() re-applies the BASE layout, discarding the measured legend clearance — so
      // the solved-width marker is cleared and the clearance re-measured after the swap.
      try {
        Plotly.react(r.div, r.div.data, layout(r.extra), config(r.opts));
        r.div._arkLegW = null;
        responsiveTitle(r.div); fitHeight(r.div); clearLegend(r.div);
      } catch (e) {}
    });
  }

  function deepMerge(a, b) {
    var out = {}, k;
    for (k in a) out[k] = a[k];
    for (k in b) out[k] = (b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) && a[k]) ? deepMerge(a[k], b[k]) : b[k];
    return out;
  }

  window.ArkPlotly = { isDark: isDark, palette: palette, layout: layout, config: config, plot: plot, register: register, reThemeAll: reThemeAll, downloadCsv: downloadCsv };
  DOC.addEventListener("ark:themechange", reThemeAll);
})();
