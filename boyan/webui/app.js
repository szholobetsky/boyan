// boyan UI — vanilla JS, no build step. Interface strings come from t() (i18n.js); names, paths and
// task titles are data and are never translated.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
const errHtml = e => `<span class="err">${esc(e.message)}</span>`;
const project = () => $('project').value;

// ── tabs, theme, language ─────────────────────────────
function showTab(name) {
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
  const u = new URL(location.href); u.searchParams.set('tab', name); history.replaceState(null, '', u);
  if (name === 'map') loadMap();
}
document.querySelectorAll('.tab').forEach(b => b.onclick = () => showTab(b.dataset.tab));
const THEMES = ['boyan', 'ocean', 'dark', 'light', 'soft', 'summer', 'beach', 'mono-dark', 'mono-light'];
const themeTitle = n => n === 'boyan' ? t('theme_auto') : n.split('-').map(w => w[0].toUpperCase() + w.slice(1)).join(' ');
function setTheme(name) {
  const link = $('theme-link');
  if (name === 'boyan') { link.disabled = true; link.removeAttribute('href'); document.documentElement.removeAttribute('data-theme'); }
  else { link.href = `/ui/themes/${name}.css`; link.disabled = false; document.documentElement.setAttribute('data-theme', name); }
  try { localStorage.setItem('boyan-theme', name === 'boyan' ? '' : name); } catch (e) {}
  $('theme').value = name;
}
function fillThemes() {
  let cur = '';
  try { cur = localStorage.getItem('boyan-theme') || ''; } catch (e) {}
  $('theme').innerHTML = THEMES.map(n => `<option value="${n}">${esc(themeTitle(n))}</option>`).join('');
  $('theme').value = THEMES.includes(cur) ? cur : 'boyan';
}
$('theme').onchange = () => setTheme($('theme').value);
$('lang').innerHTML = LANGS.map(([c, l]) => `<option value="${c}">${esc(l)}</option>`).join('');
$('lang').value = LANG;
$('lang').onchange = () => setLang($('lang').value);
langHooks.push(fillThemes, showInfo, () => { if (lastSearch) renderSearch(lastSearch); if (vocab) renderTree(); if (cardName) openName(cardName); });

// ── projects ──────────────────────────────────────────
let projects = [];
async function loadProjects(keep) {
  try {
    const r = await api('/api/projects');
    projects = r.projects;
    if (!$('b-repo').value) $('b-repo').value = r.start;
  } catch (e) { $('info').innerHTML = errHtml(e); return; }
  let cur = keep || '';
  try { cur = cur || localStorage.getItem('boyan-project') || ''; } catch (e) {}
  $('project').innerHTML = projects.length
    ? projects.map(p => `<option value="${esc(p.project)}">${esc(p.project)}</option>`).join('')
    : `<option value="">${esc(t('no_projects'))}</option>`;
  if (projects.some(p => p.project === cur)) $('project').value = cur;
  showInfo();
}
function showInfo() {
  const p = projects.find(x => x.project === project());
  if (!p) { $('info').textContent = projects.length ? '' : t('no_projects_help'); return; }
  const m = p.meta;
  if (m.error) { $('info').innerHTML = `<span class="err">${esc(m.error)}</span>`; return; }
  $('info').textContent = t('info', { names: m.names, files: m.files, reach: m.files_reachable, tasks: m.tasks,
    built: m.built, masks: m.masks ? t('yes') : t('no'), nb: m.neighbours }) + (m.texts_cleaned === false ? ' · ' + t('not_cleaned') : '');
  if (m.gaps && m.gaps.error) {                     // GAP lines off: a failed build step, an older index
    const w = document.createElement('span');
    w.className = 'err';
    w.textContent = ' · ' + t('no_gaps') + ': ' + m.gaps.error;
    $('info').appendChild(w);
  }
}
$('project').onchange = () => {
  try { localStorage.setItem('boyan-project', project()); } catch (e) {}
  vocab = null; graph = null; cardName = null; $('card').innerHTML = ''; showInfo();
  if (document.querySelector('#tab-map.active')) loadMap();
};

// ── search ────────────────────────────────────────────
let lastSearch = null;
async function search() {
  const q = $('q').value.trim();
  if (!q) return;
  $('status').textContent = t('working'); $('out').innerHTML = '';
  try {
    lastSearch = await api('/api/search', { project: project(), text: q, k: +$('top').value || 20,
      words_mode: $('wmode').value, top_words: +$('nwords').value || 20 });
    $('status').textContent = '';
    renderSearch(lastSearch);
  } catch (e) { $('status').textContent = ''; $('out').innerHTML = errHtml(e); }
}
function renderSearch(r) {
  const names = r.names.length ? r.names.map(n =>
    `<span class="chip"><a class="ent" onclick='showTab("map"); openName(${JSON.stringify(n.name)})'>${esc(n.name)}</a>
     <span class="dim">${n.files} · ${n.score}</span>${n.group ? ` <span class="dim">· ${esc(t('in_group'))} <a class="ent" onclick='showTab("map"); openName(${JSON.stringify(n.group)})'>${esc(n.group)}</a></span>` : ''}</span>`).join(' ') : `<span class="dim">${esc(t('no_names'))}</span>`;
  const groups = (r.groups || []).map(g =>
    `<span class="chip"><a class="ent grp" onclick='showTab("map"); openName(${JSON.stringify(g.name)})'>${esc(g.name)}</a>
     <span class="dim">${esc(t('group_counts', { names: g.names, files: g.files }))}</span>
     <a class="ent" onclick='showGroupOnMap(${JSON.stringify(g.name)})'>${esc(t('on_map'))}</a></span>`).join(' ');
  const words = r.words.length ? r.words.map(w => `<span class="chip">${esc(w)}</span>`).join(' ')
    : `<span class="dim">${esc(r.masks ? t('no_words') : t('no_model'))}</span>`;
  const rows = r.files.map((f, i) => `<tr><td class="n">${i + 1}</td><td class="path">${esc(f.file)}</td>
    <td class="n">${f.score}</td><td>${esc(f.why)}</td></tr>`).join('');
  $('out').innerHTML = `<h2>${esc(t('names_h'))}</h2><div>${names}</div>
    ${groups ? `<h2>${esc(t('groups_h'))}</h2><p class="help">${esc(t('groups_help'))}</p><div>${groups}</div>` : ''}
    <h2>${esc(t('words_h'))}</h2><p class="help">${esc(t('words_help'))}</p><div>${words}</div>
    <h2>${esc(t('files_h'))}</h2>
    <table class="h"><tr><th class="n">#</th><th>${esc(t('file'))}</th><th class="n">${esc(t('votes'))}</th><th>${esc(t('names_col'))}</th></tr>${rows}</table>
    <p class="dim">${esc(t('neighbours', { how: r.neighbours }))}</p>`;
}
$('go').onclick = search;
$('q').addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) search(); });

// ── the map of concepts ───────────────────────────────
let vocab = null, cardName = null;
async function loadMap() {
  if (!project()) { $('tree').innerHTML = `<span class="dim">${esc(t('no_projects_help'))}</span>`; return; }
  if (vocab && vocab.project === project()) return;
  $('map-status').textContent = t('working');
  try {
    vocab = await api('/api/vocabulary?project=' + encodeURIComponent(project()));
    vocab.project = project();
    $('map-status').textContent = t('map_info', { n: vocab.names.length, c: vocab.candidates, p: vocab.past_tasks });
    renderTree();
  } catch (e) { $('map-status').textContent = ''; $('tree').innerHTML = errHtml(e); }
}
function renderTree() {
  if (!vocab) return;
  const f = $('filter').value.trim().toLowerCase();
  const view = document.querySelector('input[name=view]:checked').value;
  const bub = view === 'bubbles';                       // the diagram: bubbles.js
  $('tree').hidden = bub; $('bubbles').hidden = !bub; $('bubbles-help').hidden = !bub; $('bmode').hidden = !bub; $('bgroups-l').hidden = !bub;
  $('map-split').classList.toggle('wide', bub);
  if (bub) return renderBubbles();
  const label = n => n.kind === 'group'
    ? `<span data-name="${esc(n.name)}" class="grp ${n.name === cardName ? 'sel' : ''}">${esc(n.name)}</span><span class="n">${esc(t('group_counts', { names: n.names, files: n.files }))}</span>`
    : `<span data-name="${esc(n.name)}" class="${n.name === cardName ? 'sel' : ''}">${esc(n.name)}</span><span class="n">${n.files} · ${n.explains}</span>`;
  const node = (n, open) => n.children.length
    ? `<details${open ? ' open' : ''}><summary>${label(n)}</summary>${n.children.map(c => node(c)).join('')}</details>`
    : `<span class="leaf">${label(n)}</span>`;
  if (view === 'rank' || f) {
    // nested + a filter: the groups it matches stay, open, with what they hold; then the matching names
    const groups = [];
    const walk = n => { if (n.kind === 'group' && n.name.includes(f)) groups.push(n); n.children.forEach(walk); };
    if (view === 'tree' && f) vocab.tree.forEach(walk);
    const list = vocab.names.filter(n => !f || n.name.includes(f));
    $('tree').innerHTML = (groups.map(g => node(g, true)).join('')
      + list.map(n => `<span class="leaf">${n.rank}. ${label(n)}</span>`).join('')) || `<span class="dim">—</span>`;
  } else {
    $('tree').innerHTML = vocab.tree.map(n => node(n)).join('');
  }
  $('tree').querySelectorAll('[data-name]').forEach(el => el.onclick = ev => { ev.preventDefault(); openName(el.dataset.name); });
}
async function openName(name) {
  cardName = name;
  await loadMap();
  if (document.querySelector('input[name=view]:checked').value !== 'bubbles') renderTree();
  else if (graph && graph.members && graph.members[name]) {                  // a group: the names it holds
    if (bshow.group !== name) { bshow = { area: null, focus: null, group: name }; renderBubbles(); } else markBubbles();
  }
  else if (graph && bshow.focus !== name) { bshow = { area: null, focus: name }; renderBubbles(); }   // it and its neighbours
  else markBubbles();
  try {
    const n = await api(`/api/name?project=${encodeURIComponent(project())}&name=${encodeURIComponent(name)}`);
    const link = x => `<a class="ent" onclick='openName(${JSON.stringify(x)})'>${esc(x)}</a>`;
    if (n.kind === 'group') {
      $('card').innerHTML = `<div class="card2"><h2 style="margin-top:0"><span class="grp">${esc(n.name)}</span></h2>
        <p class="dim">${esc(t('group_info', { names: n.names.length, files: n.files.length, titles: n.titles }))}</p>
        <p class="help">${esc(t('group_help'))}</p>
        ${n.chain.length ? `<p>${esc(t('inside'))} ${n.chain.map(link).join(' / ')} / <b>${esc(n.name)}</b></p>` : ''}
        ${n.groups.length ? `<p>${esc(t('narrower_groups'))} ${n.groups.map(link).join(', ')}</p>` : ''}
        <h2>${esc(t('group_names_h', { n: n.names.length }))}</h2><p>${n.names.map(link).join(', ')}</p>
        <h2>${esc(t('files_of_name', { n: n.files.length }))}</h2>
        <div class="files mono">${n.files.map(esc).join('<br>')}</div></div>`;
      return;
    }
    const ex = n.examples.map(e => `<tr><td class="mono">${esc(e.task)}</td><td>${esc(e.title)}</td><td class="n">${e.dice}</td></tr>`).join('');
    $('card').innerHTML = `<div class="card2"><h2 style="margin-top:0">${esc(n.name)}</h2>
      <p class="dim">${esc(t('card_info', { rank: n.rank, files: n.files.length, explains: n.explains }))}${n.group ? ` · ${esc(t('in_group'))} ${link(n.group)}` : ''}</p>
      ${n.chain.length ? `<p>${esc(t('inside'))} ${n.chain.map(link).join(' / ')} / <b>${esc(n.name)}</b></p>` : ''}
      ${n.children.length ? `<p>${esc(t('narrower'))} ${n.children.map(link).join(', ')}</p>` : ''}
      ${ex ? `<h2>${esc(t('examples_h'))}</h2><table class="h"><tr><th>${esc(t('task'))}</th><th>${esc(t('title'))}</th><th class="n">Dice</th></tr>${ex}</table>` : ''}
      <h2>${esc(t('files_of_name', { n: n.files.length }))}</h2>
      <div class="files mono">${n.files.map(esc).join('<br>')}</div></div>`;
  } catch (e) { $('card').innerHTML = errHtml(e); }
}
$('filter').oninput = () => {
  if (document.querySelector('input[name=view]:checked').value !== 'bubbles') return renderTree();
  const f = $('filter').value.trim().toLowerCase();       // bubbles: a group's whole name = only that group, as from Search
  if (graph && graph.members && graph.members[f] && bshow.group !== f) return openName(f);
  markBubbles();
};
document.querySelectorAll('input[name=view]').forEach(r => r.onchange = renderTree);

// ── build ─────────────────────────────────────────────
$('b-go').onclick = async () => {
  $('b-log').textContent = ''; $('b-status').textContent = t('working');
  try {
    const { job } = await api('/api/index', { repo: $('b-repo').value, db: $('b-db').value, project: $('b-project').value,
      map: $('b-map').value, simargl: $('b-simargl').value, no_masks: $('b-nomasks').checked });
    let since = 0;
    const poll = async () => {
      const j = await api(`/api/job/${job}?since=${since}`);
      since = j.next;
      if (j.lines.length) $('b-log').textContent += j.lines.join('\n') + '\n';
      if (j.running) return setTimeout(poll, 1500);
      $('b-status').textContent = j.ok ? t('built') : t('failed');
      if (j.ok) { vocab = null; graph = null; loadProjects($('b-project').value || undefined); }
    };
    poll();
  } catch (e) { $('b-status').innerHTML = errHtml(e); }
};

// ── start ─────────────────────────────────────────────
fillThemes();
applyLang();
loadProjects().then(() => {
  const tab = new URLSearchParams(location.search).get('tab');
  if (tab && $('tab-' + tab)) showTab(tab);
});
