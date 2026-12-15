/* Charts on Apache ECharts (vendored in /static/vendor, Apache-2.0; no network needed).
 *
 * One look for every chart: colors come from the page's CSS tokens (so light and dark
 * mode are each designed, not flipped), one y-axis per chart, thin marks, a recessive
 * grid, a crosshair tooltip on lines and a per-mark tooltip on bars and dots.
 * Tooltips are built from classes and SVG attributes only: the page's CSP forbids inline
 * style attributes, so ECharts' default tooltip markup is never used.
 */
(function () {
  const LIVE = new Map();   // element -> {chart, build}
  let SCOPE = document.documentElement;   // tokens are read from the chart's own element: a navy stage overrides them
  const css = (name) => getComputedStyle(SCOPE).getPropertyValue(name).trim();
  const resolve = (c) => {
    if (typeof c !== "string") return c;
    const m = c.match(/^var\((--[\w-]+)\)$/);
    return m ? css(m[1]) : c;
  };
  // Canvas text is not in the DOM, so the English layer cannot reach it: translate here.
  const T = (s) => (document.documentElement.lang === "en" && window.translateString && typeof s === "string" ? window.translateString(s) : s);
  const escHtml = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const swatch = (color, kind) => kind === "line"
    ? `<svg class="tt-key" width="14" height="8" aria-hidden="true"><line x1="1" y1="4" x2="13" y2="4" stroke="${escHtml(color)}" stroke-width="2.5" stroke-linecap="round"></line></svg>`
    : `<svg class="tt-key" width="10" height="10" aria-hidden="true"><rect width="10" height="10" rx="2" fill="${escHtml(color)}"></rect></svg>`;

  function tokens(el) {
    SCOPE = el && document.body.contains(el) ? el : document.documentElement;
    return {
      accent: css("--accent"), barMuted: css("--bar-muted"),
      ink: css("--ink"), soft: css("--ink-soft"), muted: css("--muted"), grid: css("--grid"),
      line: css("--line"), lineDark: css("--line-dark"), surface: css("--white"), paper: css("--paper"),
      series: [1, 2, 3, 4, 5].map((i) => css(`--series-${i}`)), rust: css("--rust"), font: css("--font") || "sans-serif",
    };
  }

  function base(t) {
    return {
      animationDuration: 500, animationEasing: "cubicOut",
      color: t.series,
      textStyle: { fontFamily: t.font, color: t.soft, fontSize: 11 },
      grid: { left: 52, right: 20, top: 34, bottom: 34, containLabel: false },
      tooltip: {
        trigger: "axis", confine: true, transitionDuration: 0.1,
        backgroundColor: t.surface, borderColor: t.lineDark, borderWidth: 1, padding: [8, 10],
        textStyle: { color: t.ink, fontFamily: t.font, fontSize: 12 },
        extraCssText: "box-shadow: 0 8px 24px rgba(3,34,87,.14); border-radius: 0;",
        axisPointer: { type: "line", lineStyle: { color: t.lineDark, width: 1 } },
      },
      aria: { enabled: true },
    };
  }

  function axisStyle(t) {
    return {
      axisLine: { lineStyle: { color: t.lineDark } }, axisTick: { show: false },
      axisLabel: { color: t.muted, fontSize: 11, hideOverlap: true },
      splitLine: { lineStyle: { color: t.grid } }, nameTextStyle: { color: t.muted, fontSize: 11 },
    };
  }

  function mount(el, build) {
    if (!el || !window.echarts) return null;
    const old = LIVE.get(el);
    if (old) old.chart.dispose();
    el.classList.add("echart");
    const chart = echarts.init(el, null, { renderer: "canvas" });
    LIVE.set(el, { chart, build });
    chart.setOption(build(tokens(el)), true);
    SCOPE = document.documentElement;
    return chart;
  }

  function redrawAll() {
    for (const [el, rec] of LIVE) {
      if (!document.body.contains(el)) { rec.chart.dispose(); LIVE.delete(el); continue; }
      rec.chart.setOption(rec.build(tokens(el)), true);
      SCOPE = document.documentElement;
      rec.chart.resize();
    }
  }
  let rt = null;
  window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => LIVE.forEach((r) => r.chart.resize()), 120); });
  new MutationObserver(redrawAll).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

  /* Lines over a numeric x (periods, days). series: [{name, color, dash, points: [[x, y]]}] */
  function lines(el, series, opts = {}) {
    series = series.filter((s) => s.points && s.points.length);
    if (!series.length) { el.innerHTML = `<p class="muted">${escHtml(opts.empty || "No hay puntos suficientes para trazar esta curva.")}</p>`; return null; }
    const fmtY = opts.fmtY || ((v) => `${Number(v).toFixed(1)}%`);
    return mount(el, (t) => {
      const o = base(t);
      const ax = axisStyle(t);
      o.legend = { top: 0, left: 0, icon: "roundRect", itemWidth: 14, itemHeight: 3, textStyle: { color: t.soft, fontSize: 11.5 } };
      o.grid = { ...o.grid, top: opts.markerX != null ? 52 : 38 };
      o.xAxis = { type: "value", min: "dataMin", max: "dataMax", minInterval: 1, name: T(opts.xName || ""), nameLocation: "middle", nameGap: 24, ...ax, splitLine: { show: false } };
      o.yAxis = { type: "value", min: opts.yMin != null ? opts.yMin : 0, max: opts.yMax != null ? opts.yMax : 100, ...ax, axisLabel: { ...ax.axisLabel, formatter: opts.yAxisFmt || "{value}%" } };
      o.tooltip.formatter = (ps) => {
        const x = ps.length ? ps[0].value[0] : "";
        return `<div class="tt"><strong>${escHtml(T(opts.xLabel || "Periodo") + " " + x)}</strong>${ps.map((p) => `<div class="tt-row">${swatch(p.color, "line")}<span>${escHtml(p.seriesName)}</span><b>${escHtml(fmtY(p.value[1]))}</b></div>`).join("")}</div>`;
      };
      o.series = series.map((s, i) => ({
        name: T(s.name), type: "line", data: s.points, showSymbol: false, symbolSize: 7, smooth: false,
        lineStyle: { width: 2, color: resolve(s.color) || t.series[i % 5], type: s.dash ? [6, 5] : "solid" },
        itemStyle: { color: resolve(s.color) || t.series[i % 5] },
        emphasis: { focus: "series" },
        endLabel: opts.endLabels ? { show: true, formatter: (p) => fmtY(p.value[1]), color: t.soft, fontSize: 11 } : undefined,
        markLine: i === 0 && opts.markerX != null ? { silent: true, symbol: "none", lineStyle: { color: t.muted, type: [3, 3], width: 1 }, label: { formatter: T(opts.markerLabel || ""), color: t.muted, fontSize: 11, position: "end" }, data: [{ xAxis: opts.markerX }] } : undefined,
      }));
      return o;
    });
  }

  /* Bars over categories. bars: [{label, value, color?, title?}] */
  function bars(el, bars, opts = {}) {
    const fmt = opts.fmt || ((v) => Number(v).toLocaleString("es-MX"));
    return mount(el, (t) => {
      const o = base(t);
      const ax = axisStyle(t);
      o.grid = { left: opts.left || 44, right: 16, top: opts.top || 14, bottom: opts.bottom || 28 };
      o.xAxis = { type: "category", data: bars.map((b) => T(b.label)), name: T(opts.xName || ""), nameLocation: "middle", nameGap: 30, ...ax, axisLabel: { ...ax.axisLabel, interval: 0, hideOverlap: false }, splitLine: { show: false } };
      o.yAxis = { type: "value", max: opts.yMax, minInterval: opts.minInterval || 0, ...ax, axisLabel: { ...ax.axisLabel, formatter: opts.yAxisFmt || ((v) => fmt(v)) } };
      o.tooltip = { ...o.tooltip, trigger: "item", formatter: (p) => `<div class="tt"><strong>${escHtml(p.name)}</strong><div class="tt-row">${swatch(p.color)}<span>${escHtml(opts.seriesName || "")}</span><b>${escHtml(bars[p.dataIndex].title || fmt(p.value))}</b></div></div>` };
      o.series = [{
        type: "bar", name: T(opts.seriesName || ""), barMaxWidth: opts.barMaxWidth || 26, barMinHeight: 1,
        data: bars.map((b) => ({ value: b.value, itemStyle: { color: resolve(b.color) || (opts.accentMode ? (b.accent ? t.accent : t.barMuted) : null) || resolve(opts.color) || t.series[0], borderRadius: b.value < 0 ? [0, 0, 4, 4] : [4, 4, 0, 0] } })),
        label: opts.valueLabels ? { show: true, position: "top", color: t.ink, fontSize: 13, fontWeight: 600, formatter: (p) => fmt(p.value) } : undefined,
        markLine: opts.threshold != null ? { silent: true, symbol: "none", lineStyle: { color: t.rust, type: [4, 4], width: 1 }, label: { formatter: T(opts.thresholdLabel || ""), color: t.rust, fontSize: 11, position: "insideEndTop" }, data: [{ yAxis: opts.threshold }] } : undefined,
      }];
      return o;
    });
  }

  /* Calibration: predicted vs observed, one axis for both rates, plus the diagonal. */
  function calibration(el, bins, labels) {
    return mount(el, (t) => {
      const o = base(t);
      const ax = axisStyle(t);
      o.grid = { left: 48, right: 18, top: 16, bottom: 44 };
      const pct = { ...ax.axisLabel, formatter: (v) => `${Math.round(v * 100)}%` };
      o.xAxis = { type: "value", min: 0, max: 1, name: T(labels.x), nameLocation: "middle", nameGap: 28, ...ax, axisLabel: pct };
      o.yAxis = { type: "value", min: 0, max: 1, name: T(labels.y), nameLocation: "middle", nameGap: 36, ...ax, axisLabel: pct };
      o.tooltip = { ...o.tooltip, trigger: "item", formatter: (p) => p.seriesIndex ? `<div class="tt"><strong>${escHtml(labels.group)}</strong><div class="tt-row">${swatch(p.color)}<span>${escHtml(labels.x)}</span><b>${Math.round(p.value[0] * 100)}%</b></div><div class="tt-row">${swatch(p.color)}<span>${escHtml(labels.y)}</span><b>${Math.round(p.value[1] * 100)}%</b></div><div class="tt-row"><span>${escHtml(labels.n)}</span><b>${p.value[2]}</b></div></div>` : "" };
      o.series = [
        { type: "line", data: [[0, 0], [1, 1]], symbol: "none", silent: true, lineStyle: { color: t.lineDark, type: [5, 4], width: 1 }, tooltip: { show: false } },
        { type: "scatter", data: bins.map((b) => [b.predicted, b.observed, b.n]), symbolSize: (v) => Math.max(10, Math.sqrt(v[2]) * 2.6), itemStyle: { color: t.series[0], borderColor: t.surface, borderWidth: 2, opacity: 0.92 } },
      ];
      return o;
    });
  }

  /* Cumulative net result over months, one line per option, zero line, payback markers. */
  function trajectory(el, options, labels) {
    return mount(el, (t) => {
      const o = base(t);
      const ax = axisStyle(t);
      const mxn = (v) => `${v < 0 ? "−" : "+"}${(Math.abs(v) / 1e6).toFixed(2)}M`;
      o.legend = { top: 0, left: 0, icon: "roundRect", itemWidth: 14, itemHeight: 3, textStyle: { color: t.soft, fontSize: 11.5 } };
      o.grid = { left: 64, right: 72, top: 36, bottom: 36 };
      o.xAxis = { type: "value", min: 12, max: 36, interval: 6, name: T(labels.x), nameLocation: "middle", nameGap: 24, ...ax, splitLine: { show: false } };
      o.yAxis = { type: "value", ...ax, axisLabel: { ...ax.axisLabel, formatter: (v) => mxn(v) } };
      o.tooltip.formatter = (ps) => `<div class="tt"><strong>${escHtml(T(labels.month) + " " + ps[0].value[0])}</strong>${ps.map((p) => `<div class="tt-row">${swatch(p.color, "line")}<span>${escHtml(p.seriesName)}</span><b>${escHtml(mxn(p.value[1]))}</b></div>`).join("")}</div>`;
      // op.color wins ("accent" = the stage's highlight color), then op.colorIndex, then order.
      const colorOf = (op, i) => op.color === "accent" ? t.accent : (resolve(op.color) || t.series[op.colorIndex != null ? op.colorIndex : i]);
      o.series = options.map((op, i) => ({
        name: T(op.name), type: "line", showSymbol: false, data: op.points.map((p) => [p.month, p.net]),
        lineStyle: { width: op.color === "accent" ? 3 : 2, color: colorOf(op, i) }, itemStyle: { color: colorOf(op, i) },
        endLabel: { show: true, formatter: (p) => mxn(p.value[1]), color: t.soft, fontSize: 11 },
        markLine: i === 0 ? { silent: true, symbol: "none", lineStyle: { color: t.muted, width: 1 }, label: { show: false }, data: [{ yAxis: 0 }] } : undefined,
        markPoint: op.payback ? { symbol: "circle", symbolSize: 9, itemStyle: { color: colorOf(op, i), borderColor: t.surface, borderWidth: 2 }, label: { show: true, position: "top", formatter: T(labels.payback).replace("{m}", op.payback), color: t.ink, fontSize: 11 }, data: [{ coord: [op.payback, 0] }] } : undefined,
      }));
      return o;
    });
  }

  /* Small trend line for a signal, with an optional threshold. */
  function spark(el, points, opts = {}) {
    const fmt = opts.fmt || ((v) => v);
    return mount(el, (t) => {
      const o = base(t);
      o.grid = opts.grid || { left: 4, right: 4, top: 8, bottom: 18 };
      o.xAxis = { type: "category", data: points.map((p) => p.month), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: t.muted, fontSize: opts.labelSize || 10, formatter: opts.monthFmt || ((v) => v.slice(5)), interval: 0 } };
      const vals = points.map((p) => p.value).filter((v) => v != null);
      const hi = Math.max(...vals, opts.threshold || 0) * 1.15 || 1;
      o.yAxis = { type: "value", show: false, min: 0, max: hi };
      o.tooltip = { ...o.tooltip, trigger: "axis", axisPointer: { type: "none" }, formatter: (ps) => { const p = ps[0]; const pt = points[p.dataIndex]; return `<div class="tt"><strong>${escHtml(p.name)}</strong><div class="tt-row"><b>${p.value == null ? "—" : escHtml(fmt(p.value))}</b>${pt.n != null ? `<span>n = ${pt.n}</span>` : ""}</div></div>`; } };
      o.series = [{
        type: "line", data: points.map((p) => p.value), connectNulls: false, symbol: "circle", symbolSize: 6, showSymbol: true,
        lineStyle: { width: opts.width || 2, color: resolve(opts.color) || t.series[2] }, itemStyle: { color: resolve(opts.color) || t.series[2] },
        areaStyle: { color: resolve(opts.color) || t.series[2], opacity: opts.area != null ? opts.area : 0.08 },
        label: opts.valueLabels ? { show: true, position: "top", color: t.ink, fontSize: 12, fontWeight: 600, formatter: (p) => fmt(p.value) } : undefined,
        markLine: opts.threshold != null ? { silent: true, symbol: "none", lineStyle: { color: t.rust, type: [4, 4], width: 1 }, label: { show: false }, data: [{ yAxis: opts.threshold }] } : undefined,
      }];
      return o;
    });
  }

  /* Horizontal stacked bar for a count split (e.g. state transitions, blast radius). */
  function split(el, parts, opts = {}) {
    return mount(el, (t) => {
      const o = base(t);
      o.grid = { left: 0, right: 0, top: 0, bottom: 0 };
      o.xAxis = { type: "value", show: false, max: parts.reduce((a, p) => a + p.value, 0) || 1 };
      o.yAxis = { type: "category", show: false, data: [""] };
      o.tooltip = { ...o.tooltip, trigger: "item", formatter: (p) => `<div class="tt"><div class="tt-row">${swatch(p.color)}<span>${escHtml(p.seriesName)}</span><b>${escHtml(String(p.value))}</b></div></div>` };
      o.series = parts.map((p, i) => ({ name: T(p.label), type: "bar", stack: "s", barWidth: opts.height || 22, data: [p.value], itemStyle: { color: resolve(p.color) || t.series[i % 5], borderColor: t.surface, borderWidth: 2 } }));
      return o;
    });
  }

  /* Horizontal bars with the value at the end of each bar; one accent, the rest muted. */
  function hbars(el, bars, opts = {}) {
    const fmt = opts.fmt || ((v) => Number(v).toLocaleString("es-MX"));
    return mount(el, (t) => {
      const o = base(t);
      const ax = axisStyle(t);
      o.grid = { left: opts.left || 150, right: 64, top: 6, bottom: 6 };
      o.xAxis = { type: "value", show: false, max: opts.max };
      o.yAxis = { type: "category", inverse: true, data: bars.map((b) => T(b.label)), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: t.soft, fontSize: 12.5, margin: 14 } };
      o.tooltip = { ...o.tooltip, trigger: "item", formatter: (p) => `<div class="tt"><strong>${escHtml(p.name)}</strong><div class="tt-row">${swatch(p.color)}<b>${escHtml(bars[p.dataIndex].title || fmt(p.value))}</b></div></div>` };
      o.series = [{
        type: "bar", barWidth: opts.barWidth || 18, barMinHeight: 2,
        showBackground: true, backgroundStyle: { color: t.grid, borderRadius: 4 },
        data: bars.map((b) => ({ value: b.value, itemStyle: { color: b.accent ? t.accent : t.barMuted, borderRadius: 4 } })),
        label: { show: true, position: "right", color: t.ink, fontSize: 13, fontWeight: 600, formatter: (p) => fmt(p.value) },
      }];
      return o;
    });
  }

  window.Charts = { lines, bars, hbars, calibration, trajectory, spark, split, redrawAll, resolve };
})();
