'use strict';

// Type 7 quantile, using all retained observations in the final series.
function percentile(sorted, p) {
  const pos = (sorted.length - 1) * p,
    i = Math.floor(pos);
  return sorted[i] + (sorted[Math.ceil(pos)] - sorted[i]) * (pos - i);
}

function researchPlot(type, items, k, log, horizontal) {
  const graph = $('#graph'),
    info = $('#chartInfo');
  graph.replaceChildren();
  info.hidden = true;
  graph.scrollTop = 0;
  if (type === 'range' || !items.length) return null;
  const style = getComputedStyle(main),
    ink = style.getPropertyValue('--ink').trim(),
    paper = style.getPropertyValue('--paper').trim(),
    edge = style.getPropertyValue('--edge').trim();
  const colors = labels.map((_, i) =>
    getComputedStyle(document.querySelector(`#summary .s${i}`))
      .getPropertyValue('--c')
      .trim(),
  );
  const shade = (r) => colors[labels.indexOf(r.status)];
  const text = (x, y, t, size = 14, anchor = 'start') =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="${size}">${esc(t)}</text>`;
  const line = (x, y, x2, y2, c = edge, w = 1) =>
    `<path d="M${x},${y}L${x2},${y2}" stroke="${c}" stroke-width="${w}"/>`;
  const rect = (x, y, w, h, c, alpha = 1) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}" opacity="${alpha}"/>`;
  const detail = (x, key) => {
    const r = row(key, x);
    return `${title(key)} · ${fmt(r.median)} ${unit(key)} · ${r.status} · n=${r.n}${r.warnings ? ' · ' + r.warnings : ''}`;
  };
  const mark = (x, description, art) =>
    `<g data-id="${x.id}"><title>${esc(x.name + ' / ' + description)}</title>${art}</g>`;
  const names = {
    scatter: 'Median scatter',
    bars: 'Median bars',
    box: 'Observed ranges and quartiles',
    distribution: 'Sample distributions',
    heat: 'Median heatmap',
    validity: 'Validity matrix',
  };
  const matrixView = ['heat', 'validity'].includes(type);
  const numeric = items.filter(
    (x) => row(k, x).median != null && (type !== 'scatter' || row(horizontal, x).median != null),
  );
  const shown = matrixView ? items : numeric;
  const scaleName = type === 'validity' ? 'Categorical' : log ? 'log(1 + x)' : 'Linear';
  const compact = type === 'scatter' && graph.clientWidth < 750;
  const left = 195,
    right = 865,
    top = 158,
    width = compact ? 380 : 1120;
  let h = top + shown.length * 42 + 40;
  let art = text(
    20,
    31,
    `Langmetry / ${names[type]} · ${matrixView ? 'All metrics' : title(k) + ' (' + unit(k) + ')'}`,
    20,
  );
  art += text(
    20,
    57,
    `v0.2-beta · One Windows host · ${scaleName} · ${shown.length} of ${items.length} selected · ${matrixView || replay(k) || (type === 'scatter' && replay(horizontal)) ? 'CPU and memory are uncalibrated replay estimates' : 'Descriptive only'}`,
    13,
  );
  labels.forEach((s, i) => {
    const x = [20, 160, 355, 630, 840][i];
    art += rect(x, 76, 10, 10, colors[i]) + text(x + 18, 86, s, 13);
  });
  const axis = (metric, group) => {
    const max = Math.max(
      0,
      ...group.map(
        (x) => row(metric, x)[type === 'scatter' || type === 'bars' ? 'median' : 'maximum'] ?? 0,
      ),
    );
    const transform = (v) => (log ? Math.log1p(v) : v);
    return {
      pos: (v) => transform(v) / (transform(max) || 1),
      tick: (f) => fmt(log ? Math.expm1(f * transform(max)) : max * f),
    };
  };
  const s = axis(k, numeric);
  const caption = {
    box: 'Whiskers show observed extrema. The box spans Q1 to Q3. The vertical rule marks the median.',
    distribution:
      '32 shared bins. Each row scales to its own peak count. Read the row label for the sample size.',
    bars: 'Bar length shows the median. All rows share the same axis.',
    heat: 'Each column scales from zero to its largest median. Color strip shows evidence status. Blank cells have no median.',
    validity: 'Color encodes evidence status for each metric. Filters select rows using the chosen metric.',
    scatter:
      'Each dot is a pair of medians. Fill shows vertical status. Outline shows horizontal status. Coincident points can overlap.',
  }[type];
  art += text(20, 113, caption, 13);
  if (compact) {
    art =
      text(8, 20, 'Langmetry / v0.2-beta · ' + scaleName, 14) +
      text(
        8,
        42,
        `${shown.length} pairs · One Windows host · ${replay(k) || replay(horizontal) ? 'Uncalibrated replay' : 'Descriptive only'}`,
        12,
      );
    labels.forEach((status, i) => {
      const x = [8, 99, 226, 8, 160][i],
        y = i < 3 ? 63 : 84;
      art += rect(x, y - 9, 8, 8, colors[i]) + text(x + 13, y, status, 12);
    });
    art += text(8, 105, 'Fill = Y status · Outline = X status', 12);
  }
  if (!shown.length) {
    art += text(12, 166, 'No numeric range for this selection.', compact ? 14 : 18);
  } else if (matrixView) {
    const step = 69,
      cy = 240;
    h = cy + items.length * 28 + 30;
    const scales = keys.map((key) => {
      const max = Math.max(...items.map((x) => row(key, x).median ?? 0));
      return (v) => (log ? Math.log1p(v) / (Math.log1p(max) || 1) : v / (max || 1));
    });
    const short = [
      'Warm',
      'Throughput',
      'Persistent',
      'Cold',
      'Build',
      'Protocol',
      'Numeric',
      'Source',
      'Artifact',
      'CPU',
      'Peak RSS',
      'Mean RSS',
      'Complexity',
    ];
    keys.forEach((key, i) => {
      art += `<g transform="translate(${left + i * step + 18} ${cy - 12}) rotate(-50)">${text(0, 0, short[i], 13)}</g>`;
    });
    items.forEach((x, j) => {
      const y = cy + j * 28;
      art += text(20, y + 17, x.name);
      keys.forEach((key, i) => {
        const r = row(key, x),
          a = left + i * step;
        let cell = rect(a, y, step - 3, 24, shade(r));
        if (type === 'heat')
          cell =
            rect(a, y, step - 3, 24, edge, 0.18) +
            rect(a, y, 5, 24, shade(r)) +
            (r.median == null ? '' : rect(a + 6, y, step - 9, 24, ink, 0.08 + 0.92 * scales[i](r.median)));
        art += mark(x, detail(x, key), cell);
      });
    });
  } else if (type === 'scatter') {
    h = compact ? 492 : 625;
    const sx = axis(horizontal, numeric),
      x0 = compact ? 76 : 122,
      y0 = compact ? 423 : 542,
      dx = compact ? 265 : 934,
      dy = compact ? 268 : 375;
    const axisLabel = (key) => `${title(key)} · ${key === 'numeric' ? 'fraction' : unit(key)}`;
    art +=
      text(12, compact ? 133 : 145, `Y   ${axisLabel(k)}`, compact ? 13 : 15) +
      text(width / 2, h - 15, `X   ${axisLabel(horizontal)}`, compact ? 13 : 15, 'middle');
    const ticks = compact ? 3 : 5;
    for (let i = 0; i <= ticks; i++) {
      const f = i / ticks,
        x = x0 + dx * f,
        y = y0 - dy * f;
      art +=
        line(x, y0, x, y0 - dy) +
        line(x0, y, x0 + dx, y) +
        text(x, y0 + 27, sx.tick(f), 13, 'middle') +
        text(x0 - 14, y + 5, s.tick(f), 13, 'end');
    }
    numeric.forEach((x) => {
      const a = row(horizontal, x),
        b = row(k, x);
      const cx = x0 + dx * sx.pos(a.median),
        cy = y0 - dy * s.pos(b.median);
      art += mark(
        x,
        `${detail(x, horizontal)} / ${detail(x, k)}`,
        `<circle cx="${cx}" cy="${cy}" r="${compact ? 4 : 7}" fill="${shade(b)}" stroke="${shade(a)}" stroke-width="2.5" fill-opacity=".68"/>`,
      );
    });
  } else {
    const px = (v) => left + s.pos(v) * (right - left);
    for (let i = 0; i <= 5; i++) {
      const x = left + (i / 5) * (right - left);
      art += line(x, top, x, h - 30) + text(x, top - 12, s.tick(i / 5), 13, 'middle');
    }
    numeric.forEach((x, i) => {
      const y = top + i * 42 + 22,
        r = row(k, x),
        c = shade(r),
        series = data.samples[k][x.id];
      let body =
        rect(0, y - 20, width, 40, paper, 0.01) +
        text(20, y + 4, x.name) +
        text(884, y + 4, type === 'distribution' ? `n=${r.n}` : fmt(r.median), 13) +
        text(1100, y + 4, r.status, 12, 'end');
      let description = detail(x, k);
      if (type === 'bars')
        body +=
          rect(left, y - 7, Math.max(0, px(r.median) - left), 14, c) +
          line(px(r.median), y - 7, px(r.median), y + 7, c, 2);
      if (type === 'box') {
        const q1 = percentile(series, 0.25),
          q3 = percentile(series, 0.75);
        description += ` · min ${fmt(r.minimum)} · Q1 ${fmt(q1)} · Q3 ${fmt(q3)} · max ${fmt(r.maximum)}`;
        body +=
          line(px(r.minimum), y, px(r.maximum), y, c, 2) +
          rect(px(q1), y - 9, px(q3) - px(q1), 18, c, 0.8) +
          line(px(r.median), y - 11, px(r.median), y + 11, ink, 2);
        for (const value of [r.minimum, r.maximum]) body += line(px(value), y - 5, px(value), y + 5, c, 1);
      }
      if (type === 'distribution') {
        const bins = Array(32).fill(0),
          step = (right - left) / 32;
        series.forEach((v) => bins[Math.min(31, Math.floor(s.pos(v) * 32))]++);
        const peak = Math.max(...bins);
        bins.forEach((n, j) => {
          const size = (n / peak) * 28;
          if (n)
            body += `<g><title>${s.tick(j / 32)} – ${s.tick((j + 1) / 32)} · ${n} observations</title>${rect(left + j * step, y + 14 - size, step - 1, size, c)}</g>`;
        });
      }
      art += mark(x, description, body);
    });
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${names[type]}" viewBox="0 0 ${width} ${h}" width="${width}" height="${h}" font-family="Arial,sans-serif" fill="${ink}">${rect(0, 0, width, h, paper)}${art}</svg>`;
  graph.innerHTML = svg;
  if (compact) graph.firstElementChild.classList.add('compact');
  info.hidden = false;
  info.textContent = caption;
  graph.onpointerover = (e) => {
    const g = e.target.closest('[data-id]');
    if (g) info.textContent = g.querySelector('title').textContent;
  };
  graph.onclick = (e) => {
    const g = e.target.closest('[data-id]');
    if (g) profile(byId.get(g.dataset.id));
  };
  return () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
    a.download = `langmetry-${type}-${k}.svg`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
}
