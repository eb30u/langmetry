'use strict';
const $ = (s) => document.querySelector(s);
const main = $('main'),
  modal = $('dialog');
const esc = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const fmt = (n) => (n == null ? '—' : n.toLocaleString('en-US', { maximumSignificantDigits: 5 }));
const labels = ['Stable', 'Experimental', 'Insufficient Evidence', 'Unavailable', 'Unsupported'];
const color = (s) => `s${labels.indexOf(s)}`;
const tag = (s) => `<span class="tag ${color(s)}">${esc(s)}</span>`;
const legend = () => `<div class="legend">${labels.map(tag).join('')}</div>`;
const keys = [
  'warm_e2e_ms',
  'throughput',
  'persistent_ms',
  'cold_e2e_ms',
  'clean_ms',
  'accuracy',
  'numeric',
  'core_bytes',
  'executable_bytes',
  'cpu_ms',
  'peak_rss',
  'average_rss',
  'complexity',
];
const replay = (k) => ['peak_rss', 'average_rss', 'cpu_ms'].includes(k);
const data = window.LANGMETRY;
let all, tested, byId;
const title = (k) => data.metrics[k][0];
const unit = (k) => data.metrics[k][1].replaceAll('_', ' ');
const row = (k, x) => data.rows[k][x.id];
const options = (items, selected) =>
  items
    .map(([v, t]) => `<option value="${esc(v)}" ${v === selected ? 'selected' : ''}>${esc(t)}</option>`)
    .join('');
const human = (t) => t.replaceAll('_', ' ');
const heading = (no, name, copy) =>
  `<div class="intro"><small>Langmetry &nbsp; / &nbsp; ${no}</small><h1>${name}</h1><p>${copy}</p></div>`;
const empty = (msg) =>
  `<div class="empty"><h2>${msg}</h2><p>Try a broader search or clear the filters.</p><button id="reset">Clear filters</button></div>`;
const other = (id) => (id === 'julia' ? 'scheme' : 'julia');
function theme(value) {
  document.documentElement.dataset.theme = value;
  $('#theme').textContent = value === 'dark' ? '☼' : '☾';
  $('#theme').title = `Use ${value === 'dark' ? 'light' : 'dark'} theme`;
}
try {
  theme(localStorage.langmetry || 'dark');
} catch {
  theme('dark');
}
$('#theme').onclick = () => {
  theme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
  if ($('#chartType')) $('#chartType').dispatchEvent(new Event('input'));
  try {
    localStorage.langmetry = document.documentElement.dataset.theme;
  } catch {}
};

const checkout =
  location.protocol === 'file:' && /\/website\/langmetry\/index\.html$/i.test(location.pathname);
function profile(x) {
  modal.innerHTML = `<form method="dialog"><button aria-label="Close">×</button></form><small>${esc(human(x.kind))} / ${esc(human(x.state))}</small><h2 id="profile">${esc(x.name)}</h2>`;
  const ref = (url, name) => `<a href="${esc(url)}" target="_blank" rel="noreferrer">${esc(name)} ↗</a>`;
  const path = `../../implementations/${x.id}/`;
  modal.innerHTML += `<dl>${[
    ['Canonical ID', x.id],
    ['Aliases', x.aliases?.join(', ')],
    ['First release¹', x.year || 'Undated'],
    [x.auditedFamily ? 'Family · classification audit' : 'Family¹', x.family],
    ['Documented lineage / parent', x.lineage],
    ['Registry tags', x.tags?.join(' · ')],
    ['Paradigms¹', x.paradigms?.join(' · ')],
    ['Runtime tokens', x.runtime?.join(', ')],
    ['Declared toolchain', x.tool && `${x.tool} · ${x.toolKind} · ${x.version || 'version unknown'}`],
  ]
    .filter(([, value]) => value)
    .map(([label, value]) => `<dt>${label}</dt><dd>${esc(value)}</dd>`)
    .join('')}</dl>
  <p>¹ Provisional discovery metadata. Missing history remains unknown.</p>
  <div class="refs">${x.citation ? ref(x.citation, 'Discovery reference') : ''}
  ${checkout ? ref('../../spec/SPEC.md', 'Specification') + ref('../../docs/v3/CLASSIFICATION_V35.md', 'Classification notes') : ''}
  ${x.sourceFile ? (checkout ? ref(path + x.sourceFile, x.sourceFile) + (x.hasReadme ? ref(path + 'README.md', 'Implementation guide') : '') : `<code>implementations/${x.id}/${esc(x.sourceFile)}</code>`) : ''}</div>`;
  if (x.tests) {
    modal.innerHTML +=
      `<p>${fmt(x.tests)} checks passed in V3.5. ${x.native ? 'Eligible for the Windows sandbox.' : 'Outside native sandbox coverage.'}</p>
    <a class="primary" href="#compare/${x.id}/${other(x.id)}">Compare ${esc(x.name)} ↗</a>
    <p>Median · one host. CPU and memory are uncalibrated replay estimates.</p>` +
      keys
        .map((k) => {
          const r = row(k, x);
          return `<details><summary>${title(k)} ${tag(r.status)}<b>${fmt(r.median)} ${r.median == null ? '' : unit(k)}</b></summary>${notes(r)}</details>`;
        })
        .join('');
  } else {
    modal.innerHTML += `<p>No implementation in this snapshot. This entry contributes no measurements or correctness passes.</p>${x.source ? `<a href="${esc(x.source)}" rel="noreferrer">Catalog source ↗</a>` : ''}`;
  }
  modal.showModal();
  modal.scrollTop = 0;
}
modal.addEventListener('click', (e) => {
  if (e.target.closest('a')) modal.close();
});
function notes(r) {
  const warning = r.warnings ? `<br>Recorded warnings · ${esc(r.warnings)}` : '';
  return `<p>${r.n} observations · ${r.sessions} sessions${r.median == null ? '' : ` · min ${fmt(r.minimum)} · p95 ${fmt(r.p95)} · max ${fmt(r.maximum)}`}<br>${esc(r.reasons || 'Passed this metric’s stability gates.')}${warning}</p>`;
}

let closeView;
function overview() {
  closeView = instrument(false);
}
function atlas() {
  closeView = instrument(true);
}

function matrix(group, key) {
  const xs = group.filter((x) => x.tests);
  const box = $('#map');
  if (!xs.length) {
    box.innerHTML = '';
    return;
  }
  box.innerHTML = `<div class="line"><strong>${xs.length} implementations × 13 metrics</strong><span id="readout" aria-live="polite"></span></div>
    <svg id="matrix" tabindex="0" role="group" aria-label="Evidence matrix. Navigate implementations and metrics with arrows. Press Enter for details." viewBox="0 0 ${xs.length * 10} 130" preserveAspectRatio="none">${xs.map((x, i) => keys.map((k, j) => `<rect x="${i * 10}" y="${j * 10}" width="9.3" height="9" rx="1" data-x="${i}" data-y="${j}" class="${color(row(k, x).status)}${key && key !== k ? ' dim' : ''}"/>`).join('')).join('')}</svg>
    <div class="axis"><span>${esc(xs[0].name)}</span><span>A–Z · Columns open profiles</span><span>${esc(xs.at(-1).name)}</span></div>`;
  const svg = $('#matrix');
  let i = 0,
    j = Math.max(0, keys.indexOf(key));
  function point(a, b) {
    i = Math.max(0, Math.min(xs.length - 1, a));
    j = Math.max(0, Math.min(keys.length - 1, b));
    svg.querySelector('.selected')?.classList.remove('selected');
    svg.children[i * keys.length + j].classList.add('selected');
    $('#readout').textContent = `${xs[i].name} · ${title(keys[j])} · ${row(keys[j], xs[i]).status}`;
  }
  svg.onpointerover = (e) => {
    if (e.target.matches('rect')) point(+e.target.dataset.x, +e.target.dataset.y);
  };
  svg.onclick = (e) => {
    if (e.target.matches('rect')) profile(xs[e.target.dataset.x]);
  };
  svg.onkeydown = (e) => {
    const move = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (move) {
      e.preventDefault();
      point(i + move[0], j + move[1]);
    }
    if (e.key === 'Enter') {
      e.preventDefault();
      profile(xs[i]);
    }
  };
  point(i, j);
}
function atlasList() {
  $('#view').innerHTML =
    '<p>Columns represent implementations. Rows represent metrics. Use the arrow keys and Enter to inspect a profile.</p>' +
    `<div class="tools"><label>Search<input type="search" id="query" placeholder="Name or identifier" autocomplete="off"></label>
  <label>Classification<select id="kind"><option value="">All types</option>${options([...new Set(all.map((x) => x.kind))].map((x) => [x, human(x)]))}</select></label>
  <label>Coverage<select id="stage"><option value="">All entries</option>${options([...new Set(all.map((x) => x.state))].map((x) => [x, human(x)]))}<option value="native">Native eligible</option></select></label>
  <label>Highlight metric<select id="target"><option value="">All metrics</option>${options(keys.map((k) => [k, title(k)]))}</select></label></div>
  <div id="map"></div>${legend()}<div id="letters" class="letters"></div><div class="line"><span id="count" role="status"></span><span id="hint">Point to a cell to identify its metric</span></div><div id="cards"></div><div class="actions" id="pages"></div>`;
  let page = 0,
    letter = '';
  const size = 36;
  const render = () => {
    const q = $('#query').value.toLowerCase().trim(),
      kind = $('#kind').value,
      stage = $('#stage').value,
      key = $('#target').value;
    const base = all.filter(
      (x) =>
        (!kind || x.kind === kind) &&
        (!stage || x.state === stage || (stage === 'native' && x.native)) &&
        x.search.includes(q),
    );
    const group = base.filter((x) => !letter || x.search.startsWith(letter));
    matrix(group, key);
    const first = page * size;
    $('#letters').innerHTML = ['', ...'abcdefghijklmnopqrstuvwxyz']
      .map(
        (c) =>
          `<button data-prefix="${c}" aria-pressed="${c === letter}" ${c && !base.some((x) => x.search.startsWith(c)) ? 'disabled' : ''}>${c.toUpperCase() || 'All'}</button>`,
      )
      .join('');
    $('#count').textContent =
      `${group.length ? first + 1 : 0}–${Math.min(first + size, group.length)} of ${group.length} entries`;
    $('#cards').innerHTML =
      group
        .slice(first, first + size)
        .map(
          (x) =>
            `<button data-id="${x.id}"><strong>${esc(x.name)}</strong><span class="strip">${x.tests ? keys.map((k) => `<i class="${color(row(k, x).status)} ${key && key !== k ? 'dim' : ''}" data-tip="${esc(x.name)} · ${title(k)} · ${row(k, x).status}"></i>`).join('') : esc(human(x.state))}</span><span>↗</span></button>`,
        )
        .join('') || empty('No matching entries');
    if (!group.length)
      $('#reset').onclick = () => {
        atlasList();
        $('#query').focus();
      };
    $('#pages').innerHTML =
      group.length > size
        ? `<button ${page ? '' : 'disabled'} data-step="-1">← Previous</button><button ${first + size >= group.length ? 'disabled' : ''} data-step="1">Next →</button>`
        : '';
    $('#hint').textContent = key ? title(key) : 'Point to a cell to identify its metric';
  };
  $('#cards').onpointerover = (e) => {
    if (e.target.dataset.tip) $('#hint').textContent = e.target.dataset.tip;
  };
  $('#cards').onclick = (e) => {
    const b = e.target.closest('[data-id]');
    if (b) profile(byId.get(b.dataset.id));
  };
  $('#letters').onclick = (e) => {
    if (e.target.matches('button')) {
      letter = e.target.dataset.prefix;
      page = 0;
      render();
      $('#letters [aria-pressed=true]').focus();
    }
  };
  $('#pages').onclick = (e) => {
    if (e.target.matches('button')) {
      page += Number(e.target.dataset.step);
      render();
      $('#query').focus();
    }
  };
  for (const input of document.querySelectorAll('.tools :is(input,select)'))
    input.oninput = () => {
      page = 0;
      letter = '';
      render();
    };
  render();
}

// Range and median share a zero-based scale within each chart, including exports.
function scale(rows, log = false) {
  const max = Math.max(0, ...rows.map((r) => r.maximum ?? 0));
  const transform = log ? Math.log1p : (n) => n;
  return { max, pos: (n) => (100 * transform(n)) / (transform(max) || 1) };
}
function interval(r, s) {
  if (r.median == null) return '<div class="track absent"></div>';
  return `<div class="track ${color(r.status)}" aria-hidden="true"><i style="left:${s.pos(r.minimum)}%;width:${s.pos(r.maximum) - s.pos(r.minimum)}%"></i><b style="left:${s.pos(r.median)}%"></b></div>`;
}
function exportChart(k, items, log) {
  const s = scale(
      items.map((x) => row(k, x)),
      log,
    ),
    h = 165 + items.length * 54;
  const axis = items.some((x) => row(k, x).median != null)
    ? `${log ? 'log(1 + x)' : 'Linear'} scale from 0 to ${fmt(s.max)}`
    : 'No numeric range';
  const shades = ['#006d5e', '#ac3b11', '#856108', '#4c5a68', '#655090'];
  const line = (x, y, t, size = 15) => `<text x="${x}" y="${y}" font-size="${size}">${esc(t)}</text>`;
  let svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="${h}" viewBox="0 0 1160 ${h}" font-family="sans-serif" fill="#132c32"><rect width="1160" height="${h}" fill="#faf9f4"/>`;
  svg +=
    line(24, 38, `Langmetry   /   ${title(k)} · ${unit(k)}`, 24) +
    line(
      24,
      68,
      `v0.2-beta · Single Windows host · ${axis} · Observed min–max and median · ${replay(k) ? 'Uncalibrated replay estimates' : 'Descriptive only'}`,
    );
  svg +=
    line(24, 104, 'Implementation') +
    line(580, 104, 'Median') +
    line(710, 104, 'Observed range') +
    line(955, 104, 'Evidence');
  items.forEach((x, i) => {
    const y = 137 + i * 54,
      r = row(k, x),
      px = (n) => 220 + s.pos(n) * 3.2;
    svg +=
      line(24, y, x.name) +
      line(580, y, fmt(r.median)) +
      line(710, y, r.median == null ? '—' : `${fmt(r.minimum)} – ${fmt(r.maximum)}`) +
      line(955, y, r.status);
    if (r.warnings) svg += line(24, y + 19, `Recorded warnings · ${r.warnings}`, 13);
    if (r.median != null) {
      const c = shades[labels.indexOf(r.status)];
      svg += `<path d="M220 ${y - 5}H540" stroke="#d3dada"/><path d="M${px(r.minimum)} ${y - 5}H${px(r.maximum)}" stroke="${c}" stroke-width="3"/><circle cx="${px(r.median)}" cy="${y - 5}" r="5" fill="${c}"/>`;
    }
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([svg + '</svg>'], { type: 'image/svg+xml' }));
  a.download = `langmetry-${k}.svg`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function explorer() {
  main.innerHTML =
    heading(
      '03',
      'Benchmark Explorer',
      'Read each median against its observed minimum and maximum. Expand a row for sample counts, p95 and the reasons behind its status.',
    ) +
    `<div class="tools"><label>View<select id="chartType">${options([
      ['range', 'Intervals'],
      ['scatter', 'Scatter'],
      ['bars', 'Median bars'],
      ['box', 'Box plots'],
      ['distribution', 'Distributions'],
      ['heat', 'Heatmap'],
      ['validity', 'Validity matrix'],
    ])}</select></label>
  <label>Metric<select id="metric">${options(keys.map((k) => [k, title(k)]))}</select></label>
  <label>Runtime token<select id="runtime"><option value="">All runtimes</option>${options([...new Set(tested.flatMap((x) => x.runtime))].sort().map((t) => [t, t]))}</select></label>
  <label id="axisLabel" hidden>Horizontal axis<select id="horizontal">${options(
    keys.map((k) => [k, title(k)]),
    'throughput',
  )}</select></label>
  <label>Evidence<select id="grade"><option value="">All statuses</option>${options(labels.map((s) => [s, s]))}</select></label>
  <label>Implementation<input type="search" id="query" placeholder="Filter by name"></label>
  <label>Scale<select id="scale"><option value="linear">Linear</option><option value="log">Log (1 + x)</option></select></label>
  <button id="export">Export SVG ↓</button></div><div id="summary"></div><div id="graph"></div><div id="chartInfo" aria-live="polite" hidden></div><div id="plot"></div>`;
  function render() {
    const k = $('#metric').value,
      grade = $('#grade').value,
      log = $('#scale').value === 'log';
    const runtime = $('#runtime').value,
      type = $('#chartType').value;
    $('#axisLabel').hidden = type !== 'scatter';
    $('#scale').disabled = type === 'validity';
    const base = tested.filter(
      (x) =>
        (!runtime || x.runtime.includes(runtime)) &&
        x.search.includes($('#query').value.toLowerCase().trim()),
    );
    const items = base.filter((x) => !grade || row(k, x).status === grade);
    const s = scale(
      items.map((x) => row(k, x)),
      log,
    );
    $('#summary').innerHTML =
      `<div class="legend">${labels.map((t) => `<button data-grade="${t}" aria-pressed="${grade === t}">${tag(t)} ${base.filter((x) => row(k, x).status === t).length}</button>`).join('')}</div>
      <p role="status">${items.length} of ${base.length} selected · ${esc(unit(k))} · ${items.some((x) => row(k, x).median != null) ? `Interval scale 0 – ${fmt(s.max)}` : 'No numeric range'} · ${replay(k) ? 'Uncalibrated process-tree estimates from replay. Short peaks can be missed.' : 'One Windows host. Ranges are descriptive.'}</p>`;
    $('#plot').innerHTML =
      items
        .map((x) => {
          const r = row(k, x);
          return `<details><summary><strong>${esc(x.name)}</strong>${interval(r, s)}<b>${fmt(r.median)}</b>${tag(r.status)}</summary>${notes(r)}<a href="#compare/${x.id}/${other(x.id)}">Compare ${esc(x.name)} →</a></details>`;
        })
        .join('') || empty('No results for this selection');
    if (!items.length) $('#reset').onclick = explorer;
    $('#export').disabled = !items.length;
    const chart = researchPlot(type, items, k, log, $('#horizontal').value);
    if (!reduced()) $('#plot').animate([{ opacity: 0.55 }, { opacity: 1 }], { duration: 180 });
    $('#export').onclick = chart || (() => exportChart(k, items, log));
  }
  $('#summary').onclick = (e) => {
    const b = e.target.closest('button');
    if (b) {
      $('#grade').value = b.getAttribute('aria-pressed') === 'true' ? '' : b.dataset.grade;
      render();
      $('#grade').focus();
    }
  };
  document.querySelectorAll('.tools input,.tools select').forEach((el) => (el.oninput = render));
  render();
}
function compare(a = 'julia', b = 'scheme') {
  if (![0, 2].includes(arguments.length) || !byId.get(a)?.tests || !byId.get(b)?.tests) {
    main.innerHTML =
      '<h1>Unknown comparison</h1><p>Both identifiers must have implementations in this snapshot.</p><a href="#compare">Choose a pair →</a>';
    return;
  }
  const select = (id, label, value) =>
    `<label>${label}<select id="${id}">${options(
      tested.map((x) => [x.id, x.name]),
      value,
    )}</select></label>`;
  main.innerHTML =
    heading(
      '04',
      'Language Comparison',
      'Each metric has its own scale. Both implementations share that scale. Dots show medians, lines show observed ranges. A dash indicates a missing value.',
    ) +
    `<div class="tools">${select('left', 'Implementation A', a)}<button id="swap" aria-label="Swap implementations">⇄</button>${select('right', 'Implementation B', b)}<button id="share">Copy comparison link</button></div><div id="shareResult" role="status"></div><div id="toolchains"></div><div id="pairs"></div>`;
  function render() {
    const xs = [$('#left').value, $('#right').value].map((id) => byId.get(id));
    const hash = `#compare/${xs[0].id}/${xs[1].id}`;
    $('#toolchains').innerHTML = xs
      .map(
        (x) =>
          `<button data-profile="${x.id}">${esc(x.name)} ↗<span>${esc(x.tool)} · ${esc(x.version || 'version unknown')} · ${esc(x.runtime.join(', '))}</span></button>`,
      )
      .join('');
    $('#toolchains').onclick = (e) => {
      const button = e.target.closest('button');
      if (button) profile(byId.get(button.dataset.profile));
    };
    if (location.hash !== hash) history.replaceState(null, '', hash);
    $('#shareResult').textContent =
      xs[0] === xs[1] ? 'Same implementation selected. Choose another to compare.' : '';
    $('#share').onclick = async () => {
      const url = /^https?:$/.test(location.protocol) ? location.href : hash;
      const msg =
        url === hash ? 'Local view · Append this fragment to the site address' : 'Comparison link';
      try {
        await navigator.clipboard.writeText(url);
        $('#shareResult').textContent = `${msg} copied · ${url}`;
      } catch {
        $('#shareResult').textContent = `${msg} · ${url}`;
      }
    };
    $('#pairs').innerHTML = keys
      .map((k) => {
        const rows = xs.map((x) => row(k, x)),
          s = scale(rows);
        return (
          `<article><h2>${title(k)}</h2><small>${unit(k)}${replay(k) ? ' · uncalibrated replay estimate' : ''}</small>` +
          xs
            .map(
              (x, i) =>
                `<div class="pair"><strong>${esc(x.name)}</strong><b>${fmt(rows[i].median)}</b>${tag(rows[i].status)}${interval(rows[i], s)}</div>`,
            )
            .join('') +
          `<details><summary>Inspect evidence</summary>${xs.map((x, i) => `<strong>${esc(x.name)}</strong>${notes(rows[i])}`).join('')}</details><button data-export="${k}">Export SVG ↓</button></article>`
        );
      })
      .join('');
    $('#pairs').onclick = (e) => {
      if (e.target.dataset.export) exportChart(e.target.dataset.export, xs, false);
    };
  }
  $('#left').onchange = $('#right').onchange = render;
  $('#swap').onclick = () => {
    const l = $('#left'),
      r = $('#right');
    [l.value, r.value] = [r.value, l.value];
    render();
  };
  render();
}

function essay(no, name, summary, sections) {
  main.innerHTML =
    heading(no, name, summary) +
    sections
      .map(([label, body]) => `<section class="spread"><h2>${label}</h2><div>${body}</div></section>`)
      .join('');
}
function dataset() {
  essay(
    '05',
    'Dataset',
    'Milestone 100 · v0.2-beta · 20,256 rows across 11 tables in CSV, JSONL and Parquet.',
    [
      [
        'Snapshot inventory',
        Object.entries(data.tables)
          .map(
            ([k, n]) =>
              `<div class="line"><code>${k}</code><strong>${fmt(n)}</strong>${checkout ? ['csv', 'jsonl', 'parquet'].map((f) => `<a href="../../datasets/v0.2-beta/${f}/${k}.${f}" download>${f} ↓</a>`).join('') : ''}</div>`,
          )
          .join('') +
          `<p>${checkout ? 'Open the frozen local files above.' : 'Raw files are available in the research checkout.'} This projection contains the final decisions, warnings and sorted sample values.</p><a href="data.js" download>Download reader data ↓</a>`,
      ],
      [
        'Evidence coverage',
        '<a href="coverage.svg"><img class="chart" src="coverage.svg" alt="Status counts across 13 metrics. Five Stable warm latency results and seven Stable throughput results."></a><a href="coverage.svg" download>Save chart as SVG ↓</a>',
      ],
      [
        'Access and citation',
        `<p>The dataset remains local while rights and distribution terms are reviewed. The reader includes selected fields only. The full bundle resides in <code>datasets/v0.2-beta/</code> in the research checkout.</p><p>Langmetry contributors. Milestone 100, v0.2-beta (2026). Measurement baseline <code>289993f</code>, export <code>f080a40</code>. Historical files use the name Polycalc.</p><p>SHA-256 of the checksum manifest</p><code>${data.checksum}</code>`,
      ],
    ],
  );
}
function methodology() {
  essay(
    '06',
    'Methodology',
    'What can one calculator workload tell us about an implementation? The answer depends on the runtime, hardware, metric and amount of evidence.',
    [
      [
        '01 / Correctness',
        '<p>Each of 102 implementations passed the V3.5 suite. The 1,159 base checks cover expressions, boundaries, 1,000 seeded random cases, command-line calls and state. Additional regressions bring the total to 118,223. Passing these inputs cannot prove general correctness.</p>',
      ],
      [
        '02 / Sampling',
        '<p>72 implementations qualified for the native Windows sandbox. Panels of 5, 15, 30 and the eligible pool used sequential rotations. The archive contains 248 completed and 11 failed sessions. Warm latency has 64 three-session records and one two-session record. The remaining 37 have no warm values.</p><p>Clean builds and cold starts had one observation per session. CPU and memory come from a separate, uncalibrated process-tree replay at 20 ms intervals, which can miss short peaks.</p>',
      ],
      [
        '03 / Reading a range',
        '<p>Plots use the median and observed extrema without removing outliers. The 95th percentile uses linear interpolation. The optional log scale transforms positions using log(1 + x). It preserves zero. No inferential confidence intervals are claimed because repeated observations can be correlated.</p>',
      ],
      [
        '04 / Evidence policy',
        labels
          .map(
            (s, i) =>
              `<p>${tag(s)} ${['Passed the applicable policy gates for this metric on this host.', 'Descriptive only. Frequency drift, background load, variability or replay can limit interpretation.', 'Too few observations or sessions for the required evidence threshold.', 'No observations available for this metric.', 'The implementation or protocol does not support this measurement.'][i]}</p>`,
          )
          .join('') +
          '<p>Policy 3.5.0 grades each metric separately. No metric is Verified or independently reproduced. Results cannot establish a general ranking of languages.</p>',
      ],
      [
        '05 / Protocol record',
        '<p>Preregistration 9c58667 precedes Standard timing. Three amendments record the environment guard, fallback commands and a restart during the final panel. See docs/v351 in the research checkout for the protocol and amendments.</p><a href="#dataset">Inspect provenance →</a>',
      ],
      [
        '06 / Reproducibility',
        `<p>Run <code>py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta</code> in the research environment to check the frozen files offline. The reader rebuilds all distributions from the exported raw values and checks each series against its sample count, extrema and median. Box edges use linear 25th and 75th percentiles. Whiskers span the observed extrema.</p>${checkout ? ['METHODOLOGY', 'LIMITATIONS', 'PRE_REGISTRATION_V351', 'REPRODUCIBILITY'].map((f) => `<p><a href="../../datasets/v0.2-beta/${f}.md">${human(f)} ↗</a></p>`).join('') : ''}`,
      ],
    ],
  );
}
function roadmap() {
  essay(
    '07',
    'Roadmap',
    'The project aims to study 1,500 distinct languages. Discovery, implementation and independent reproduction are separate milestones.',
    [
      [
        'Now / Milestone 100',
        '<p>100 distinct languages and two dialects passed the shared correctness suite. The local beta exposes per-metric evidence and limitations.</p><a href="#atlas">Explore the Atlas →</a>',
      ],
      [
        'Next / Discovery',
        '<p>A separately audited catalog of more than 2,000 languages is planned. Discovery entries will carry source links and remain separate from measured coverage. No provisional catalog is counted in this snapshot.</p>',
      ],
      [
        'Before public release',
        '<p>Resolve code and data rights, review privacy and secure explicit release authorization. Independent operators and machines are needed to assess reproducibility.</p>',
      ],
    ],
  );
}
const routes = { overview, atlas, explorer, compare, dataset, methodology, roadmap };
function navigate() {
  if (modal.open) modal.close();
  const [page, ...args] = (location.hash.slice(1) || 'overview').split('/');
  if (page === 'content' && main.dataset.page) return;
  closeView?.();
  closeView = null;
  try {
    if (!all) {
      if (data.languages.length !== 147 || keys.some((k) => Object.keys(data.rows[k]).length !== 102))
        throw Error('Snapshot incomplete');
      all = [
        ...data.languages,
        ...data.catalog.map((x) => ({ ...x, kind: 'discovery', state: 'catalog only' })),
      ]
        .map((x) => ({ ...x, search: `${x.name} ${x.id} ${(x.aliases || []).join(' ')}`.toLowerCase() }))
        .sort((a, b) => a.name.localeCompare(b.name, 'en'));
      byId = new Map(all.map((x) => [x.id, x]));
      tested = all.filter((x) => x.tests);
    }
    const valid = Object.hasOwn(routes, page);
    main.dataset.page = page;
    if (valid) routes[page](...args);
    else main.innerHTML = '<h1>Page unavailable</h1><a href="#overview">Return to overview →</a>';
    document.querySelectorAll('nav a').forEach((a) => {
      if (a.hash === '#' + page) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    $('nav [aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    document.title = `${$('h1')?.innerText.replaceAll('\n', ' ')} · Langmetry`;
    window.scrollTo(0, 0);
    main.focus({ preventScroll: true });
  } catch (error) {
    console.error(error);
    main.innerHTML =
      '<section class="empty" role="alert"><h1>Snapshot unavailable</h1><p>Restore the complete local reader, including data.js, then reload.</p><a href="coverage.svg">Open the evidence chart →</a></section>';
  }
}
$('.skip').onclick = (e) => {
  e.preventDefault();
  main.focus();
};
addEventListener('hashchange', navigate);
navigate();
