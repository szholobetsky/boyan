// boyan — the bubbles: the vocabulary as a diagram (the Concepts tab, third view).
// A circle per name, its area ~ the name's files; the colour = the folder most of its files lie in
// (/api/graph: area); a dark line = parent -> child (the nested names), a light one = the two names
// share files (Dice). Laid out here by a small force simulation — no library (phones, no network):
// circles repel and never overlap, linked names pull together, all drift to the middle.
//
// Fewer circles, bigger circles, every name written:
//   colour: group | folder   a name's narrowest group (vocab.find_groups) or the folder most of its files lie in
//   an item of the legend    only that group's / folder's names (again = all)
//   a circle                 only it and the names it has a line with; its card opens (a neighbour
//                            then moves the focus to it — walking the map)
//   show groups (checkbox)   circle packing instead of the forces: a circle per group holding the names
//                            whose narrowest group it is and its narrower groups' circles, packed tight,
//                            never overlapping; the names of no group around them; a click = only that group;
//                            lines only of the open name (they would cross every group)
// Both layouts fill the frame's shape (wider than tall: the picture spreads sideways).
//   a group (Search, a card, its whole name typed in the filter) only the names it holds (showGroupOnMap)
// The shown names are laid out again and fill the picture. A name is written when its circle is large
// enough on the screen, so zooming (wheel / pinch) writes the small ones too. Drag = move.
const PALETTE = ['#3987e5', '#c98500', '#199e70', '#b24fc9', '#d1495b', '#00a3a3', '#7a6fd6', '#8a6d3b', '#5b8c2a', '#e07b39'];
const LABEL_PX = 9;           // a circle at least this radius on the screen gets its name
const ALL_LABELS = 60;        // this many circles or fewer: every one gets its name
let graph = null, bview = null, bdrag = null, bmoved = false;
let bshow = { area: null, focus: null }, bshown = null;      // area: [kind, value] of the legend; group: a group's names
let bwant = null;                                           // what to show once the graph is loaded (showGroupOnMap)
let btrail = [];                                            // the steps down from all names (the crumbs, as svitovyd's)
const bkey = v => v.focus ? 'f:' + v.focus : v.group ? 'g:' + v.group : v.area ? v.area.join(':') : '';

// the crumbs follow what is shown: a view seen before cuts the trail back to it, a new one is a step down
function btrailSync() {
  const k = bkey(bshow);
  if (!k) { btrail = []; return; }
  const i = btrail.findIndex(v => bkey(v) === k);
  btrail = i >= 0 ? btrail.slice(0, i + 1) : [...btrail, { ...bshow }];
}
function bback(i) {                                         // to step i (-1 = all names)
  bshow = i >= 0 ? { ...btrail[i] } : { area: null, focus: null };
  renderBubbles();
}
const bgroupsOn = () => $('bgroups').checked;
const bradius = n => 4 + 3 * Math.sqrt(n.files);

function blayout(nodes, links, aspect) {
  const N = nodes.map(n => ({ ...n })), at = {};
  N.forEach((n, i) => {                       // a spiral by rank: the same picture every time
    const a = i * 2.39996, d = 12 * Math.sqrt(i + 1);
    n.x = d * Math.cos(a) * aspect; n.y = d * Math.sin(a); n.r = bradius(n); at[n.name] = n;
  });
  const L = blinks(links, at);
  const gx = 0.05 / (aspect * aspect);         // to the middle: weaker sideways, so the picture fills the frame
  for (let it = 0, alpha = 1; it < 320; it++, alpha *= 0.985) {
    for (let i = 0; i < N.length; i++) {
      const p = N[i];
      for (let j = i + 1; j < N.length; j++) {
        const q = N[j];
        let dx = q.x - p.x, dy = q.y - p.y;
        const d2 = dx * dx + dy * dy || 0.01, d = Math.sqrt(d2), min = p.r + q.r + 3;
        let f = 10 * alpha / d2;                          // repulsion
        if (d < min) f += (min - d) / d * 0.5;            // no overlap
        dx *= f; dy *= f;
        p.x -= dx; p.y -= dy; q.x += dx; q.y += dy;
      }
    }
    for (const l of L) {                                  // springs
      const dx = l.b.x - l.a.x, dy = l.b.y - l.a.y, d = Math.sqrt(dx * dx + dy * dy) || 0.01;
      const f = (d - (l.a.r + l.b.r + 12)) / d * l.w * 0.1 * alpha;
      l.a.x += dx * f; l.a.y += dy * f; l.b.x -= dx * f; l.b.y -= dy * f;
    }
    for (const n of N) { n.x *= 1 - gx * alpha; n.y *= 1 - 0.05 * alpha; }
  }
  return { N, L, G: [] };
}

const blinks = (links, at) => links.filter(l => at[l.a] && at[l.b])
  .map(l => ({ a: at[l.a], b: at[l.b], kind: l.kind, w: l.kind === 'parent' ? 0.6 : 0.15 + l.dice / 2 }));

// circles packed tight around (0, 0), biggest first: each next one touches a placed one where it lies
// nearest the middle (distance stretched by the aspect: wider than tall), never overlapping
function bpackItems(items, aspect) {
  const gap = 2, placed = [];
  items.sort((a, b) => b.r - a.r);
  for (const it of items) {
    if (!placed.length) { it.x = 0; it.y = 0; placed.push(it); continue; }
    let best = null, bs = Infinity;
    for (const p of placed) {
      const d = p.r + it.r + gap;
      for (let k = 0; k < 24; k++) {
        const a = k * Math.PI / 12, x = p.x + d * Math.cos(a), y = p.y + d * Math.sin(a);
        const sc = (x / aspect) ** 2 + y * y;
        if (sc >= bs) continue;
        let ok = true;
        for (const q of placed) {
          const m = q.r + it.r + gap - 0.01;
          if ((q.x - x) ** 2 + (q.y - y) ** 2 < m * m) { ok = false; break; }
        }
        if (ok) { best = [x, y]; bs = sc; }
      }
    }
    it.x = best[0]; it.y = best[1]; placed.push(it);
  }
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;     // the middle of what was packed
  for (const it of items) {
    x0 = Math.min(x0, it.x - it.r); y0 = Math.min(y0, it.y - it.r); x1 = Math.max(x1, it.x + it.r); y1 = Math.max(y1, it.y + it.r);
  }
  for (const it of items) { it.x -= (x0 + x1) / 2; it.y -= (y0 + y1) / 2; }
}

// show groups: the group tree of the shown names packed — a circle per group (two things or more inside)
function bpack(nodes, links, aspect) {
  const N = nodes.map(n => ({ ...n, r: bradius(n) })), at = {};
  N.forEach(n => { at[n.name] = n; });
  const root = { kids: {}, leaves: [] };
  for (const n of N) {
    let t = root;
    for (const g of bchain(n.group).reverse()) t = t.kids[g] = t.kids[g] || { name: g, kids: {}, leaves: [] };
    t.leaves.push(n);
  }
  function pack(t, asp) {                     // -> an item {r, sub: [items] | n}, x/y set by its parent
    const sub = [...Object.values(t.kids).map(k => pack(k, 1)), ...t.leaves.map(n => ({ r: n.r, n }))];
    if (t.name && sub.length < 2) return sub[0];          // a ring around one thing says nothing
    bpackItems(sub, asp);
    const r = Math.max(...sub.map(i => Math.hypot(i.x, i.y) + i.r));
    const names = sub.reduce((k, i) => k + (i.n ? 1 : i.names), 0);
    return { r: r + 5 + r * 0.06, sub, group: t.name, names };
  }
  const top = pack(root, aspect), G = [];
  function place(it, x, y) {
    if (it.n) { it.n.x = x; it.n.y = y; return; }
    if (it.group) G.push({ name: it.group, x, y, r: it.r, names: it.names, files: (graph.members[it.group] || {}).files });
    for (const c of it.sub) place(c, x + c.x, y + c.y);
  }
  top.x = top.y = 0;
  place(top, 0, 0);
  return { N, L: blinks(links, at), G: G.sort((a, b) => b.r - a.r) };
}

// a group and its broader groups, narrowest first
function bchain(g) {
  const out = [], M = graph.members || {};
  while (g && M[g] && !out.includes(g)) { out.push(g); g = M[g].parent; }
  return out;
}

// a group from Search: the bubbles, only the names it holds
async function showGroupOnMap(name) {
  showTab('map');
  document.querySelector('input[name=view][value=bubbles]').checked = true;
  await loadMap();
  cardName = name;
  bwant = { area: null, focus: null, group: name };
  if (graph && graph.project === project()) { bshow = bwant; bwant = null; }
  await renderTree();
  openName(name);
}

// which names are shown: all, one folder's, a group's, or a name and its neighbours
function bselect() {
  const g = graph;
  if (bshow.group) {
    const keep = new Set(((g.members || {})[bshow.group] || { names: [] }).names);
    return g.nodes.filter(n => keep.has(n.name));
  }
  if (bshow.focus) {
    const keep = new Set([bshow.focus]);
    for (const l of g.links) {
      if (l.a === bshow.focus) keep.add(l.b);
      if (l.b === bshow.focus) keep.add(l.a);
    }
    return g.nodes.filter(n => keep.has(n.name));
  }
  if (bshow.area) return g.nodes.filter(n => (n[bshow.area[0]] || '') === bshow.area[1]);
  return g.nodes;
}

async function renderBubbles() {
  const svg = $('bsvg');
  if (!graph || graph.project !== project()) {
    svg.innerHTML = ''; $('legend').innerHTML = ''; $('bbar').innerHTML = ''; $('map-status').textContent = t('working');
    try { graph = await api('/api/graph?project=' + encodeURIComponent(project())); }
    catch (e) { $('map-status').textContent = ''; $('legend').innerHTML = errHtml(e); return; }
    graph.project = project(); graph.cache = {};
    bshow = { area: null, focus: null }; btrail = [];
    await new Promise(r => setTimeout(r, 0));             // let "working" show
  }
  if (bwant) { bshow = bwant; bwant = null; }
  $('map-status').textContent = t('bubbles_info', { n: graph.nodes.length, l: graph.links.length });
  const g = graph, col = {};
  const mode = $('bmode').value === 'group' && (g.groups || []).length ? 'group' : 'area';
  const cats = mode === 'group' ? g.groups : g.areas;
  cats.slice(0, PALETTE.length).forEach(([a], i) => { col[a] = PALETTE[i]; });
  const colour = n => col[n[mode]] || 'var(--k-unknown)';
  const box = svg.getBoundingClientRect(), aspect = box.width && box.height ? Math.min(3, Math.max(1, box.width / box.height)) : 1.4;
  btrailSync();
  const key = bkey(bshow) + (bgroupsOn() ? '|groups' : '') + '|' + aspect.toFixed(1);
  const nodes = bselect();
  bshown = g.cache[key] || (g.cache[key] = (bgroupsOn() ? bpack : blayout)(nodes, g.links, aspect));
  const { N, L, G } = bshown;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const n of [...N, ...G]) {
    x0 = Math.min(x0, n.x - n.r); y0 = Math.min(y0, n.y - n.r); x1 = Math.max(x1, n.x + n.r); y1 = Math.max(y1, n.y + n.r);
  }
  const pad = 14 + (x1 - x0) * 0.04;
  bview = { x: x0 - pad, y: y0 - pad, w: x1 - x0 + 2 * pad, h: y1 - y0 + 2 * pad };
  const f1 = v => v.toFixed(1);
  const lines = L.map(l => `<line class="${l.kind}" data-a="${esc(l.a.name)}" data-b="${esc(l.b.name)}"
    x1="${f1(l.a.x)}" y1="${f1(l.a.y)}" x2="${f1(l.b.x)}" y2="${f1(l.b.y)}"/>`).join('');
  const order = [...N].sort((a, b) => b.r - a.r);         // the small ones on top
  const circles = order.map(n => `<circle data-name="${esc(n.name)}" cx="${f1(n.x)}" cy="${f1(n.y)}" r="${f1(n.r)}"
    fill="${colour(n)}" fill-opacity=".75"><title>${esc(t('bubble_title',
    { name: n.name, files: n.files, explains: n.explains, area: n.area }))}</title></circle>`).join('');
  const labels = order.map(n => `<text data-name="${esc(n.name)}" data-r="${f1(n.r)}" x="${f1(n.x)}" y="${f1(n.y)}">${esc(n.name)}</text>`).join('');
  const rings = G.map(c => `<circle class="grp" data-group="${esc(c.name)}" cx="${f1(c.x)}" cy="${f1(c.y)}" r="${f1(c.r)}"><title>${esc(
    t('bubble_group_title', { name: c.name, n: c.names, files: c.files }))}</title></circle>`).join('');
  const glabels = G.map(c => `<text class="glabel" data-r="${f1(c.r)}" x="${f1(c.x)}" y="${f1(c.y - c.r)}">${esc(c.name)}</text>`).join('');
  svg.classList.toggle('packed', G.length > 0);            // packed groups: only the open name's lines
  svg.innerHTML = `<g>${rings}</g><g>${lines}</g><g>${circles}</g><g>${labels}</g><g>${glabels}</g>`;
  bsetView();
  // the crumbs: project › step › step (as svitovyd's map); a click goes back to that step, the last one says what is shown
  const what = bshow.focus ? t('bubbles_focus', { name: bshow.focus, n: N.length - 1 })
    : bshow.group ? t('bubbles_group', { group: bshow.group, n: N.length })
    : bshow.area ? t('bubbles_area', { area: bshow.area[1] || t('no_group'), n: N.length }) : '';
  const step = v => v.focus || (v.group ? t('crumb_group', { g: v.group })
    : v.area[0] === 'group' ? t('crumb_group', { g: v.area[1] || t('no_group') }) : (v.area[1] || '.') + '/');
  const parts = [`<a class="ent" data-i="-1">${esc(project())}</a>`]
    .concat(btrail.map((v, i) => i === btrail.length - 1 ? `<b>${esc(step(v))}</b>` : `<a class="ent" data-i="${i}">${esc(step(v))}</a>`));
  $('bbar').innerHTML = btrail.length ? `<span class="crumbs">${parts.join(' <span class="dim">›</span> ')}</span><span class="dim">${esc(what)}</span>` : '';
  $('bbar').querySelectorAll('a[data-i]').forEach(a => a.onclick = () => bback(+a.dataset.i));
  // the legend: the ten largest groups / folders in colour; groups: the rest grey, a click shows any of them
  const on = a => bshow.area && bshow.area[0] === mode && bshow.area[1] === a;
  let legend = cats.slice(0, PALETTE.length).map(([a, k], i) =>
    `<span class="${on(a) ? 'on' : ''}" data-area="${esc(a)}"><i style="background:${PALETTE[i]}"></i>${esc(a)} <span class="dim">${k}</span></span>`).join('');
  if (mode === 'group') {
    legend += cats.slice(PALETTE.length).map(([a, k]) =>
      `<span class="${on(a) ? 'on' : ''}" data-area="${esc(a)}"><i style="background:var(--k-unknown)"></i>${esc(a)} <span class="dim">${k}</span></span>`).join('');
    const none = g.nodes.filter(n => !n.group).length;
    if (none) legend += `<span class="${on('') ? 'on' : ''}" data-area=""><i style="background:var(--k-unknown);opacity:.4"></i>${esc(t('no_group'))} <span class="dim">${none}</span></span>`;
  } else {
    const other = cats.slice(PALETTE.length).reduce((s, [, k]) => s + k, 0);
    if (other) legend += `<span><i style="background:var(--k-unknown)"></i>${esc(t('area_other'))} <span class="dim">${other}</span></span>`;
  }
  $('legend').innerHTML = legend;
  $('legend').querySelectorAll('[data-area]').forEach(el => {
    el.onclick = () => {
      bshow = { area: on(el.dataset.area) && !bshow.focus ? null : [mode, el.dataset.area], focus: null };
      renderBubbles();
    };
  });
  svg.querySelectorAll('circle[data-name]').forEach(c => {
    c.onclick = () => { if (!bmoved) openName(c.dataset.name); };   // openName focuses (app.js)
  });
  svg.querySelectorAll('circle[data-group]').forEach(c => {
    c.onclick = () => { if (!bmoved) openName(c.dataset.group); };  // a group: only its names
  });
  markBubbles();
}

// names on the circles big enough on the screen (all of them when few are shown)
function blabels() {
  const svg = $('bsvg'), w = svg.getBoundingClientRect().width;
  if (!w || !bview) return;
  const scale = w / bview.w, few = bshown && bshown.N.length <= ALL_LABELS;
  svg.querySelectorAll('text.glabel').forEach(el => {          // a group's name on its rim, bigger for a bigger group
    el.style.fontSize = (Math.max(11, Math.min(18, +el.dataset.r * scale / 5)) / scale).toFixed(2) + 'px';
  });
  svg.querySelectorAll('text[data-name]').forEach(el => {
    const r = +el.dataset.r * scale, show = few || r >= LABEL_PX;
    el.style.display = show ? '' : 'none';
    if (show) el.style.fontSize = (Math.max(10, Math.min(15, r / 2.4)) / scale).toFixed(2) + 'px';
  });
}

function bsetView() {
  $('bsvg').setAttribute('viewBox', `${bview.x} ${bview.y} ${bview.w} ${bview.h}`);
  blabels();
}

function markBubbles() {          // the text filter fades the rest; the open name and its lines stand out
  if (!graph) return;
  const svg = $('bsvg'), typed = $('filter').value.trim().toLowerCase();
  const f = bshow.group && typed === bshow.group ? '' : typed;   // the group typed is shown: nothing to fade
  svg.querySelectorAll('line').forEach(l => {
    l.classList.toggle('hot', !!cardName && (l.dataset.a === cardName || l.dataset.b === cardName));
    l.classList.toggle('faded', !!f && !(l.dataset.a.includes(f) || l.dataset.b.includes(f)));
  });
  svg.querySelectorAll('circle[data-name], text[data-name]').forEach(c => {
    c.classList.toggle('sel', c.tagName === 'circle' && c.dataset.name === cardName);
    c.classList.toggle('faded', !!f && !c.dataset.name.includes(f));
  });
}

// zoom and move (mouse, touch, pinch)
const bpoint = ev => {
  const b = $('bsvg').getBoundingClientRect();
  return { x: bview.x + (ev.clientX - b.left) / b.width * bview.w, y: bview.y + (ev.clientY - b.top) / b.height * bview.h };
};
function bzoom(c, k) {
  bview = { x: c.x - (c.x - bview.x) * k, y: c.y - (c.y - bview.y) * k, w: bview.w * k, h: bview.h * k };
  bsetView();
}
const bpointers = new Map();
$('bsvg').addEventListener('wheel', ev => {
  if (!bview) return;
  ev.preventDefault();
  bzoom(bpoint(ev), ev.deltaY > 0 ? 1.15 : 1 / 1.15);
}, { passive: false });
$('bsvg').addEventListener('pointerdown', ev => {
  bpointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
  bdrag = { x: ev.clientX, y: ev.clientY, v: { ...bview } }; bmoved = false;
  $('bsvg').classList.add('drag');
});
$('bsvg').addEventListener('pointermove', ev => {
  if (!bdrag || !bview || !bpointers.has(ev.pointerId)) return;
  if (bpointers.size === 2) {                             // pinch
    const [p, q] = [...bpointers.values()], d0 = Math.hypot(p.x - q.x, p.y - q.y);
    bpointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    const [p2, q2] = [...bpointers.values()], d1 = Math.hypot(p2.x - q2.x, p2.y - q2.y);
    if (d0 && d1) bzoom(bpoint({ clientX: (p2.x + q2.x) / 2, clientY: (p2.y + q2.y) / 2 }), d0 / d1);
    bmoved = true;
    return;
  }
  const b = $('bsvg').getBoundingClientRect(), dx = ev.clientX - bdrag.x, dy = ev.clientY - bdrag.y;
  if (Math.abs(dx) + Math.abs(dy) > 4) bmoved = true;
  if (!bmoved) return;
  bview = { ...bdrag.v, x: bdrag.v.x - dx / b.width * bdrag.v.w, y: bdrag.v.y - dy / b.height * bdrag.v.h };
  bsetView();
});
const bend = ev => {
  bpointers.delete(ev.pointerId);
  if (!bpointers.size) { bdrag = null; $('bsvg').classList.remove('drag'); }
};
['pointerup', 'pointercancel', 'pointerleave'].forEach(e => $('bsvg').addEventListener(e, bend));
document.addEventListener('keydown', ev => {               // Esc = one step back
  if (ev.key === 'Escape' && graph && btrail.length && !$('bubbles').hidden) bback(btrail.length - 2);
});
window.addEventListener('resize', () => { if (graph && !$('bubbles').hidden) blabels(); });
$('bmode').onchange = () => {
  try { localStorage.setItem('boyan-bmode', $('bmode').value); } catch (e) {}
  if (bshow.area) bshow = { area: null, focus: bshow.focus };
  if (graph) renderBubbles();
};
try { const m = localStorage.getItem('boyan-bmode'); if (m) $('bmode').value = m; } catch (e) {}
$('bgroups').onchange = () => {
  try { localStorage.setItem('boyan-bgroups', $('bgroups').checked ? '1' : ''); } catch (e) {}
  if (graph) renderBubbles();
};
try { $('bgroups').checked = localStorage.getItem('boyan-bgroups') === '1'; } catch (e) {}
