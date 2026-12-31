'use strict';
// One point per canonical ID. Track order, inclination and phase are compositional.
const tracks = [
  ['compiler', 'Compiler', 1, -0.5, 0.59],
  ['interpreter', 'Interpreter', 0.87, 0.82, 0.52],
  ['runtime', 'Runtime', 0.49, -0.96, 0.74],
  ['awaiting_runtime', 'Awaiting runtime', 0.74, -1.55, 0.47],
  ['planned', 'Planned', 0.61, 0.21, 0.55],
  ['catalog only', 'Catalog only', 1.07, -0.32, 0.85],
];
const trackOf = (x) => (x.tests ? x.toolKind : x.state);
const TAU = 2 * Math.PI;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

// Camera-space positions are shared by the renderer, label placement and picking.
// One instanced draw call. A hemisphere normal gives subpixel points the same
// directional key and rim light as larger, focused observations.
function pointRenderer(canvas) {
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: false });
  if (!gl) return null;
  const program = gl.createProgram();
  function shader(type, source) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, source);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
    gl.attachShader(program, sh);
    gl.deleteShader(sh);
  }
  shader(
    gl.VERTEX_SHADER,
    `#version 300 es
    layout(location=0) in vec4 point;
    layout(location=1) in vec4 tint;
    uniform vec2 size;
    out vec2 p; out vec4 ink;
    void main(){
      p=vec2((gl_VertexID&1)*2-1,(gl_VertexID/2)*2-1);
      vec2 pos=(point.xy+p*point.w)/size*2.-1.;
      gl_Position=vec4(pos.x,-pos.y,-point.z*.65,1.);ink=tint;
    }`,
  );
  shader(
    gl.FRAGMENT_SHADER,
    `#version 300 es
    precision highp float;
    in vec2 p; in vec4 ink; out vec4 frag;
    void main(){
      float d=dot(p,p);if(d>1.)discard;
      vec3 n=vec3(p,sqrt(1.-d));
      float key=max(0.,dot(n,normalize(vec3(-.55,-.72,.65))));
      float rim=pow(1.-n.z,2.5);
      float glint=pow(max(0.,dot(n,normalize(vec3(-.31,-.42,.87)))),24.);
      frag=vec4(ink.rgb*(.56+.56*key+.52*rim)+.55*glint,ink.a*(1.-smoothstep(.74,1.,d)));
    }`,
  );
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  for (let i = 0; i < 2; i++) {
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 32, 16 * i);
    gl.vertexAttribDivisor(i, 1);
  }
  const viewport = gl.getUniformLocation(program, 'size');
  gl.enable(gl.BLEND);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  return {
    draw(points, w, h) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform2f(viewport, w, h);
      const values = new Float32Array(points.length * 8);
      points.forEach((p, i) => values.set([p.x, p.y, p.z, p.r, ...p.rgb, p.opacity], i * 8));
      gl.bufferData(gl.ARRAY_BUFFER, values, gl.DYNAMIC_DRAW);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, points.length);
    },
    destroy() {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    },
  };
}

function instrument(atlasMode) {
  const views = [
    ['space', '3D'],
    ['plane', '2D'],
    ['time', 'Timeline'],
    ['list', 'Index'],
  ];
  const menu = views.map(([k, v]) => `<button data-view="${k}">${v}</button>`).join('');
  const guide = `<details class="guide"><summary>How to read the instrument</summary>
    <p>Compiler, Interpreter and Runtime are the declared toolchain kinds of the 102 implementations, including two dialects. Awaiting runtime and Planned are unimplemented registry states. The optional Catalog only tracks hold researched entries without implementations. Read clockwise from noon in 2D, alphabetically within a track. Each catalog track contains at most 96 consecutive names. Track angle, radius and depth separate points visually and imply no ancestry.</p>
    <p>Family and paradigm filters combine registry tags, classification notes and provisional discovery fields. Undocumented links stay blank. Select a point or search by name, alias or canonical ID. Drag to rotate, pinch or use the zoom controls. Arrow keys move through records. Enter opens a profile.</p></details>`;
  const home = `<div class="mission"><small><i></i> Research observatory &nbsp; / &nbsp; 01</small>
    <h1>The science of<br>programming<br><em>languages.</em></h1>
    <p>One calculator. A hundred languages. Explore how each implementation behaves under a shared computational specification.</p>
    <a class="primary" href="#atlas">Enter the Atlas <span>↗</span></a></div>`;
  const panel = `<div class="apparatus">
    <div class="controls"><div class="locator"><input id="find" type="search" autocomplete="off" aria-label="Find a language" placeholder="Find a language"><div id="matches"></div></div>
    <select id="family" aria-label="Language family"><option value="">All families</option>${options([...new Set(all.map((x) => x.family).filter(Boolean))].sort().map((v) => [v, v]))}</select>
    ${atlasMode ? `<select id="paradigm" aria-label="Paradigm or registry tag"><option value="">All tags</option>${options([...new Set(all.flatMap((x) => [...(x.tags || []), ...(x.paradigms || [])]))].sort().map((v) => [v, v]))}</select>` : ''}
    <div class="modes">${menu}</div></div>
    <div id="view"></div></div>`;
  main.innerHTML = atlasMode
    ? `<div class="atlasHead"><h1>Language Atlas</h1><button id="expand">Full screen ↗</button></div>${panel}${guide}`
    : `<div class="stage">${home}${panel}</div>
    <section class="rail">${[
      ['100', 'Distinct languages'],
      ['1,500', 'Language target'],
      ['118,223', 'Correctness checks'],
      ['20,256', 'Dataset records'],
    ]
      .map(([n, l]) => `<div><strong>${n}</strong>${l}</div>`)
      .join('')}</section>${guide}
    <section class="spread"><div><small>Field notes / 01</small><h2>Stability depends on the metric.</h2></div><div><p>Of 65 implementations with warm observations, five met the stability gates for warm latency. Seven met them for throughput. These results describe a single Windows host. No metric is Verified or independently reproduced.</p><a href="#explorer">Inspect the evidence ↗</a></div></section>`;
  const view = $('#view'),
    find = $('#find'),
    matches = $('#matches');
  let scene,
    mode = 'space',
    filter = '',
    selected = null;
  const available = () =>
    all.filter(
      (x) =>
        (!$('#family').value || x.family === $('#family').value) &&
        (!$('#paradigm')?.value ||
          [...(x.tags || []), ...(x.paradigms || [])].includes($('#paradigm').value)) &&
        (!filter || trackOf(x) === filter),
    );
  function search() {
    const q = find.value.trim().toLowerCase();
    const found = available().filter((x) => x.search.includes(q));
    found.sort(
      (a, b) =>
        Number(b.id === q || b.name.toLowerCase() === q) - Number(a.id === q || a.name.toLowerCase() === q),
    );
    matches.innerHTML = !q
      ? ''
      : found
          .slice(0, 7)
          .map((x) => `<button data-slug="${x.id}">${esc(x.name)}<span>${esc(x.id)}</span></button>`)
          .join('') || '<p>No matches in this view</p>';
    return found[0];
  }
  function choose(x, open) {
    if (!x) return;
    matches.replaceChildren();
    find.value = '';
    selected = x;
    scene?.focus(x);
    if (open) profile(x);
  }
  find.oninput = search;
  find.onkeydown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      choose(search(), true);
    }
    if (e.key === 'Escape') {
      find.value = '';
      matches.replaceChildren();
    }
    if (e.key === 'ArrowDown') matches.querySelector('button')?.focus();
  };
  matches.onclick = (e) => choose(byId.get(e.target.closest('button')?.dataset.slug), true);
  $('.locator').onfocusout = (e) => {
    if (!e.currentTarget.contains(e.relatedTarget)) matches.replaceChildren();
  };
  find.onfocus = search;
  function show(next) {
    if (!atlasMode && ['list', 'time'].includes(next)) {
      location.hash = `atlas/${next}`;
      return;
    }
    mode = next;
    document
      .querySelectorAll('[data-view]')
      .forEach((b) => b.setAttribute('aria-pressed', b.dataset.view === mode));
    const list = mode === 'list',
      items = available();
    $('.controls').classList.toggle('onlyModes', list);
    if (!items.includes(selected)) selected = null;
    if (mode === 'time' || list) {
      scene?.dispose();
      scene = null;
      if (list) {
        atlasList();
        return;
      }
      const years = [...new Set(items.map((x) => x.year || null))].sort(
        (a, b) => (a ?? Infinity) - (b ?? Infinity),
      );
      view.innerHTML = `<div id="timeline"><p>First releases · provisional discovery dates. Undated entries are listed separately.</p>${
        years
          .map(
            (y) =>
              `<div><strong>${y || 'Undated'}</strong>${items
                .filter((x) => (x.year || null) === y)
                .map((x) => `<button data-id="${x.id}">${esc(x.name)}</button>`)
                .join('')}</div>`,
          )
          .join('') || 'No matching entries.'
      }</div>`;
      $('#timeline').onclick = (e) => {
        if (e.target.dataset.id) profile(byId.get(e.target.dataset.id));
      };
      return;
    }
    if (!scene) {
      view.innerHTML = `<div id="sky" tabindex="0" role="group" aria-label="Language instrument. Arrow keys select a record. Enter opens a profile.">
        <canvas id="guides"></canvas><canvas id="points"></canvas><div id="annotations"></div>
        <div class="reticle">+</div><div class="zoom"><button aria-label="Zoom in">+</button><button aria-label="Zoom out">−</button><button aria-label="Reset camera">↺</button></div>
        <button id="inspect"></button><span id="position"></span></div><div id="key"></div>`;
      scene = spatialView((record) => {
        selected = record;
      });
    }
    const subset = filter;
    filter = '';
    const groups = available();
    filter = subset;
    $('#key').innerHTML = tracks
      .map(([id, name], i) => {
        const n = groups.filter((x) => trackOf(x) === id).length;
        return n || filter === id
          ? `<button data-track="${id}" aria-pressed="${filter === id}"><i class="orbit${i}"></i>${name} <b>${n}</b></button>`
          : '';
      })
      .join('');
    $('#key').onclick = (e) => {
      const b = e.target.closest('button');
      if (b) {
        filter = filter === b.dataset.track ? '' : b.dataset.track;
        show(mode);
        search();
      }
    };
    scene.layout(items, mode === 'plane', selected);
  }
  document.querySelectorAll('[data-view]').forEach((b) => (b.onclick = () => show(b.dataset.view)));
  for (const el of document.querySelectorAll('.controls select'))
    el.onchange = () => {
      filter = '';
      show(mode);
      search();
    };
  if (atlasMode)
    $('#expand').onclick = () => {
      const active = document.body.classList.toggle('immersive');
      $('#expand').textContent = active ? 'Exit full screen ↙' : 'Full screen ↗';
      window.scrollTo(0, 0);
    };
  const exit = (e) => {
    if (e.key === 'Escape' && !modal.open && document.body.classList.contains('immersive'))
      $('#expand').click();
  };
  document.addEventListener('keydown', exit);
  const initial = location.hash.split('/')[1];
  show(atlasMode && views.some(([id]) => initial === id) ? initial : 'space');
  return () => {
    scene?.dispose();
    document.body.classList.remove('immersive');
    document.removeEventListener('keydown', exit);
  };
}

function spatialView(onSelect) {
  const host = $('#sky'),
    canvas = $('#guides'),
    front = $('#points'),
    ctx = canvas.getContext('2d'),
    names = $('#annotations');
  let gpu;
  try {
    gpu = pointRenderer(front);
  } catch (e) {
    console.warn('Using canvas projection', e);
  }
  host.dataset.renderer = gpu ? 'webgl2' : 'canvas';
  let width,
    height,
    items = [],
    rings = [],
    visible = [],
    hot,
    locked,
    flat = false,
    frame = 0,
    motion = null;
  const camera = { yaw: 0, pitch: 0, zoom: 1, flat: 0 };
  const rgb = (hex) =>
    hex
      .slice(1)
      .match(/../g)
      .map((n) => parseInt(n, 16) / 255);
  function resize() {
    width = host.clientWidth;
    height = host.clientHeight;
    const dpr = Math.min(2, devicePixelRatio);
    for (const c of [canvas, front]) {
      c.width = width * dpr;
      c.height = height * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }
  function project(ring, a, offset = 0) {
    const f = camera.flat;
    const angle = a - (f * Math.PI) / 2;
    const radius = ring.radius * (1 - f) + ring.planar * f + offset;
    const slope = ring.tilt * (1 - f),
      twist = ring.twist * (1 - f);
    const u = Math.cos(angle) * radius,
      v = Math.sin(angle) * Math.cos(slope) * radius,
      z = Math.sin(angle) * Math.sin(slope) * radius;
    const x = u * Math.cos(twist) - v * Math.sin(twist),
      y = u * Math.sin(twist) + v * Math.cos(twist);
    const X = x * Math.cos(camera.yaw) + z * Math.sin(camera.yaw),
      Z = z * Math.cos(camera.yaw) - x * Math.sin(camera.yaw);
    const Y = y * Math.cos(camera.pitch) - Z * Math.sin(camera.pitch),
      D = y * Math.sin(camera.pitch) + Z * Math.cos(camera.pitch);
    const scale = (Math.min(width * 0.445, height * 0.445) * camera.zoom) / (1 - D * 0.18);
    return { x: width / 2 + X * scale, y: height / 2 + Y * scale, z: D, scale };
  }
  function draw() {
    if (!width || !height) return;
    const css = getComputedStyle(host),
      ink = css.getPropertyValue('--ink').trim();
    ctx.clearRect(0, 0, width, height);
    ctx.lineWidth = 1;
    // Calibrations follow each data plane. Long ticks identify the first item.
    visible = [];
    const current = hot || locked;
    for (const ring of rings) {
      const focused = current && ring.entries.includes(current);
      const distant = ring.index === 5 && items.length > 500 && !focused;
      const hex = css.getPropertyValue(`--orbit${ring.index}`).trim(),
        tone = rgb(hex);
      ctx.strokeStyle = hex;
      ctx.lineWidth = focused ? 1.6 : 1;
      for (let i = 0; i < 120; i++) {
        const a = (TAU * i) / 120,
          p = project(ring, a),
          q = project(ring, a + TAU / 120);
        ctx.globalAlpha = focused ? 0.93 : (0.51 + p.z * 0.34) * (distant ? 0.23 : 1);
        ctx.beginPath();
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(q.x, q.y);
        ctx.stroke();
        if (rings.length < 10) {
          const b = project(ring, a, 0.014),
            tip = project(ring, a, i === 0 ? 0.081 : i % 10 ? 0.022 : 0.043);
          ctx.globalAlpha *= 0.76;
          ctx.beginPath();
          ctx.moveTo(b.x, b.y);
          ctx.lineTo(tip.x, tip.y);
          ctx.stroke();
        }
      }
      ring.entries.forEach((record, index) => {
        const a = (TAU * index) / ring.entries.length,
          p = project(ring, a);
        const active = record === hot || record === locked;
        const lod = ring.index === 5 && items.length > 500 ? 0.43 : 1;
        const base = clamp(Math.min(width, height) / 100, 3.5, 7.4);
        const r = (active ? base * 1.85 : base * lod * (1 + p.z * 0.38)) * Math.sqrt(camera.zoom);
        const opacity = active
          ? 1
          : clamp(0.8 + p.z * 0.36, 0.32, 1) * (distant ? 0.46 : current && !focused ? 0.64 : 1);
        visible.push({ ...p, record, r, ring, a, hex, rgb: tone, opacity });
      });
    }
    visible.sort((a, b) => a.z - b.z);
    if (gpu) gpu.draw(visible, width, height);
    else
      for (const p of visible) {
        ctx.globalAlpha = p.opacity;
        ctx.fillStyle = p.hex;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r * 0.9, 0, TAU);
        ctx.fill();
      }
    ctx.globalAlpha = 1;
    ctx.lineWidth = 1;
    const point = visible.find((p) => p.record === current);
    if (point) {
      ctx.strokeStyle = point.hex;
      ctx.beginPath();
      ctx.arc(point.x, point.y, point.r + 5, 0, TAU);
      ctx.stroke();
    }
    $('#inspect').hidden = !current;
    $('#inspect').textContent = current ? `${current.name}  ↗` : '';
    $('#inspect').title = current
      ? `${current.name} · ${tracks.find((t) => t[0] === trackOf(current))[1]}`
      : '';
    $('#position').textContent = items.length
      ? `${Math.round(camera.zoom * 100)}%  /  ${items.length} records`
      : 'No matches · clear a filter';
    // Greedy screen-space label packing. Reserve instrument controls and all foreground marks.
    const blocked = [
      [0, height - 53, Math.max(width * 0.43, 174), height],
      [width - 60, height - 150, width, height],
      [width - 166, height - 38, width, height],
      [width / 2 - 9, height / 2 - 9, width / 2 + 9, height / 2 + 9],
    ];
    const prominent = [
      'python',
      'rust',
      'julia',
      'go',
      'haskell',
      'javascript',
      'ruby',
      'swift',
      'c',
      'scheme',
      'lua',
      'zig',
    ];
    const priority = (p) => (p.record === current ? 100 : prominent.includes(p.record.id) ? 5 + p.z : p.z);
    const buttons = [];
    ctx.font = '12px "Plex",monospace';
    for (const p of [...visible].sort((a, b) => priority(b) - priority(a))) {
      if (buttons.length >= (width < 490 ? 5 : 10)) break;
      const w = Math.ceil(ctx.measureText(p.record.name).width) + 18;
      if (w > width * 0.44) continue;
      for (const dir of [p.x > width / 2 ? 1 : -1, p.x > width / 2 ? -1 : 1]) {
        const x = Math.round(p.x + dir * (p.r + 18) - (dir < 0 ? w : 0)),
          y = Math.round(p.y - 14);
        if (x < 2 || x + w > width - 2 || y < 3 || y + 28 > height - 3) continue;
        if (blocked.some(([l, t, r, b]) => x < r + 6 && x + w > l - 6 && y < b + 3 && y + 28 > t - 3))
          continue;
        if (
          p.record !== current &&
          visible.some(
            (q) => q.r > 2 && q.x > x - q.r && q.x < x + w + q.r && q.y > y - q.r && q.y < y + 28 + q.r,
          )
        )
          continue;
        blocked.push([x, y, x + w, y + 28]);
        ctx.strokeStyle = ink;
        ctx.globalAlpha = 0.5;
        ctx.beginPath();
        ctx.moveTo(p.x + dir * (p.r + 1), p.y);
        ctx.lineTo(x + (dir < 0 ? w : 0), y + 14);
        ctx.stroke();
        ctx.globalAlpha = 1;
        buttons.push(
          `<button tabindex="-1" data-slug="${p.record.id}" style="left:${x}px;top:${y}px;width:${w}px">${esc(p.record.name)}</button>`,
        );
        break;
      }
    }
    if (names.innerHTML !== buttons.join('')) names.innerHTML = buttons.join('');
  }
  let destination = null;
  function interrupt() {
    cancelAnimationFrame(frame);
    if (camera.flat !== Number(flat) || flat) {
      Object.assign(camera, { flat: Number(flat), yaw: 0, pitch: 0 });
    }
    destination = null;
  }
  function animate(target) {
    cancelAnimationFrame(frame);
    destination = target;
    const from = { ...camera },
      start = performance.now();
    motion = (now) => {
      const t = reduced() ? 1 : clamp((now - start) / 740, 0, 1),
        e = t * t * (3 - 2 * t);
      for (const key in target)
        camera[key] = t === 1 ? target[key] : from[key] + e * (target[key] - from[key]);
      draw();
      if (t < 1) frame = requestAnimationFrame(motion);
      else destination = null;
    };
    motion(Object.keys(target).every((k) => target[k] === from[k]) ? start + 740 : start);
  }
  function focus(x) {
    locked = x;
    onSelect(x);
    hot = null;
    const p = visible.find((p) => p.record === x);
    if (!p || flat) {
      draw();
      return;
    }
    const previous = { ...camera };
    Object.assign(camera, { yaw: 0, pitch: 0, flat: 0 });
    const v = project(p.ring, p.a);
    Object.assign(camera, previous);
    const X = (v.x - width / 2) / v.scale,
      Y = (v.y - height / 2) / v.scale;
    const yaw = -Math.atan2(X, v.z),
      delta = yaw - camera.yaw;
    animate({
      yaw: camera.yaw + Math.atan2(Math.sin(delta), Math.cos(delta)),
      pitch: Math.atan2(Y, Math.hypot(X, v.z)),
      zoom: 1.15,
      flat: 0,
    });
  }
  function layout(list, plane, selection) {
    const changed = items.length !== list.length;
    items = list;
    flat = plane;
    hot = null;
    locked = selection;
    onSelect(selection);
    host.dataset.count = items.length;
    rings = [];
    tracks.forEach(([id, , radius, twist, cosine], index) => {
      const entries = items.filter((x) => trackOf(x) === id);
      for (let i = 0; i < entries.length; i += 96) {
        rings.push({
          entries: entries.slice(i, i + 96),
          radius,
          twist: twist + (i / 96) * 2.4,
          tilt: Math.acos(cosine),
          index,
        });
      }
    });
    rings.forEach((r, i) => (r.planar = 1 - (0.74 * i) / Math.max(1, rings.length - 1)));
    if (changed && !reduced())
      host.animate([{ opacity: 0.42 }, { opacity: 1 }], { duration: 300, easing: 'ease-out' });
    animate({ yaw: 0, pitch: 0, zoom: 1, flat: plane ? 1 : 0 });
  }
  function hit(e) {
    const rect = host.getBoundingClientRect(),
      x = e.clientX - rect.left,
      y = e.clientY - rect.top;
    let best = null,
      dist = e.pointerType === 'touch' ? 20 : 13;
    for (const p of visible) {
      const d = Math.hypot(p.x - x, p.y - y);
      if (d <= dist) {
        dist = d;
        best = p.record;
      }
    }
    return best;
  }
  const pointers = new Map();
  let moved = false,
    span = 0;
  const distance = () => {
    const [a, b] = pointers.values();
    return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
  };
  host.onpointerdown = (e) => {
    if (e.target.closest('button')) return;
    host.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, e);
    moved = pointers.size > 1;
    if (moved) span = distance();
  };
  host.onpointermove = (e) => {
    const old = pointers.get(e.pointerId);
    if (!old) {
      if (e.target.closest('button') || e.pointerType === 'touch') return;
      const next = hit(e);
      if (hot !== next) {
        hot = next;
        host.style.cursor = hot ? 'pointer' : 'grab';
        draw();
      }
      return;
    }
    const dx = e.clientX - old.clientX,
      dy = e.clientY - old.clientY;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    if (destination) interrupt();
    moved = true;
    hot = null;
    pointers.set(e.pointerId, e);
    if (pointers.size === 2) {
      const next = distance();
      camera.zoom = clamp((camera.zoom * next) / Math.max(span, 1), 0.55, 3);
      span = next;
    } else if (!flat) {
      camera.yaw += dx * 0.009;
      camera.pitch -= dy * 0.009;
    }
    draw();
  };
  host.onpointerleave = () => {
    if (!pointers.size && hot) {
      hot = null;
      draw();
    }
  };
  host.onpointerup = (e) => {
    if (!pointers.delete(e.pointerId)) return;
    const x = hit(e);
    if (!moved && x) {
      focus(x);
      profile(x);
    }
  };
  host.onpointercancel = (e) => pointers.delete(e.pointerId);
  host.onkeydown = (e) => {
    if (e.target !== host || !items.length) return;
    if (e.key.startsWith('Arrow')) {
      e.preventDefault();
      const d = ['ArrowRight', 'ArrowDown'].includes(e.key) ? 1 : -1;
      focus(items[(items.indexOf(locked) + d + items.length) % items.length]);
    }
    if (e.key === 'Enter') {
      e.preventDefault();
      profile(locked || items[0]);
    }
  };
  names.onclick = (e) => {
    const x = byId.get(e.target.dataset.slug);
    if (x) {
      focus(x);
      profile(x);
    }
  };
  $('#inspect').onclick = () => {
    const record = hot || locked;
    if (record) {
      focus(record);
      profile(record);
    }
  };
  const zoom = (ratio) =>
    animate({ ...destination, zoom: clamp((destination?.zoom ?? camera.zoom) * ratio, 0.55, 3) });
  const controls = host.querySelectorAll('.zoom button');
  controls[0].onclick = () => zoom(1.25);
  controls[1].onclick = () => zoom(0.8);
  controls[2].onclick = () => layout(items, flat, null);
  host.addEventListener(
    'wheel',
    (e) => {
      if (e.ctrlKey) {
        e.preventDefault();
        interrupt();
        camera.zoom = clamp(camera.zoom * Math.exp(-e.deltaY * 0.006), 0.55, 3);
        draw();
      }
    },
    { passive: false },
  );
  const size = new ResizeObserver(resize);
  size.observe(host);
  const themeWatch = new MutationObserver(draw);
  themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  front.onwebglcontextlost = () => {
    gpu = null;
    host.dataset.renderer = 'canvas';
    draw();
  };
  return {
    layout,
    focus,
    dispose() {
      cancelAnimationFrame(frame);
      size.disconnect();
      themeWatch.disconnect();
      front.onwebglcontextlost = null;
      gpu?.destroy();
    },
  };
}
