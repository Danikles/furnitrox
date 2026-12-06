// furnitrox viewer – one room and one version at a time: rendered views (with before/after
// compare), live 3D, and the floor plan next to it. Geometry comes from the Python side as JSON.
// Read-only: versions are written by the agent (MCP server) or by hand; the page reloads by itself.
// It is also the agent's renderer: render jobs arrive by long poll (/api/jobs/next).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/addons/RoundedBoxGeometry.js';
import { EffectComposer } from 'three/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/jsm/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/jsm/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/jsm/postprocessing/OutputPass.js';

const MM = 0.001;
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ language
const STR = {
  en: {
    rooms: 'Rooms', version: 'Version', switchVersion: 'Switch version', compare: 'Compare',
    comparing: (x) => `Comparing with <b>${x}</b>`, compareTitle: 'Compare with another version of this room',
    compareOff: 'End comparison', compareWith: 'Compare with version', renders: 'Renders', day: 'Day', evening: 'Evening',
    open3d: 'Open in 3D', orbit: 'Orbit', walk: 'Walk', plan: 'Floor plan', planNote: 'The divider is shared with the image',
    planHintRenders: 'Click a number to see that view', planHint3d: 'Click a number to stand there',
    references: 'References ↗', goToView: 'Go to view…', notes: 'Notes and assumptions', chosen: 'chosen',
    hintWalk: 'W A S D to walk · drag to look around', hintOrbit: 'Drag to orbit · right-drag to pan · scroll to zoom',
    versions: (n) => (n === 1 ? '1 version' : `${n} versions`), openFailed: 'Could not open',
    agentLooks: (x) => `The agent is looking at ${x}`, agentShows: (x) => `The agent is showing you ${x}`,
    noRooms: 'No rooms yet. The agent adds them to flat.yaml – this page updates by itself.',
    noVersions: 'This room has no design version yet.', noWorkspace: 'No workspace: open a folder with a flat.yaml.',
  },
  sk: {
    rooms: 'Miestnosti', version: 'Verzia', switchVersion: 'Prepnúť verziu', compare: 'Porovnať',
    comparing: (x) => `Porovnávam s <b>${x}</b>`, compareTitle: 'Porovnať s inou verziou tej istej miestnosti',
    compareOff: 'Zrušiť porovnanie', compareWith: 'Porovnať s verziou', renders: 'Vizualizácie', day: 'Deň', evening: 'Večer',
    open3d: 'Otvoriť v 3D', orbit: 'Obiehať', walk: 'Chodiť', plan: 'Pôdorys', planNote: 'Deliaca čiara je spoločná s obrázkom',
    planHintRenders: 'Kliknite na číslo a zobrazí sa daný pohľad', planHint3d: 'Kliknite na číslo a postavíte sa tam',
    references: 'Podklady ↗', goToView: 'Prejsť na pohľad…', notes: 'Poznámky a predpoklady', chosen: 'vybraná',
    hintWalk: 'W A S D – chôdza · ťahaním sa rozhliadnete', hintOrbit: 'Ťahaním otáčate · pravým tlačidlom posúvate · kolieskom približujete',
    versions: (n) => `${n} ${n === 1 ? 'verzia' : n >= 2 && n <= 4 ? 'verzie' : 'verzií'}`, openFailed: 'Nepodarilo sa otvoriť',
    agentLooks: (x) => `Agent si prezerá ${x}`, agentShows: (x) => `Agent vám ukazuje ${x}`,
    noRooms: 'Zatiaľ žiadne miestnosti. Agent ich pridá do flat.yaml – stránka sa obnoví sama.',
    noVersions: 'Táto miestnosť ešte nemá žiadnu verziu.', noWorkspace: 'Žiadny pracovný priečinok: otvorte priečinok s flat.yaml.',
  },
};
let lang = 'en';
const T = (k, ...a) => { const v = (STR[lang] || STR.en)[k] ?? STR.en[k]; return typeof v === 'function' ? v(...a) : v; };
function applyLang() {
  document.documentElement.lang = lang;
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = T(el.dataset.t);
  for (const el of document.querySelectorAll('[data-tt]')) el.title = T(el.dataset.tt);
}

// ------------------------------------------------------------------ renderer / scene
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.AgXToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

const camera = new THREE.PerspectiveCamera(55, 16 / 9, 0.05, 300);
const orbit = new OrbitControls(camera, canvas);
orbit.enableDamping = true;
orbit.dampingFactor = 0.12;

const hemi = new THREE.HemisphereLight(0xe6eef5, 0xb89b78, 1.1);
const ambient = new THREE.AmbientLight(0xffffff, 0.45);
const sun = new THREE.DirectionalLight(0xfff1dd, 3.2);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 40 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.02;
sun.target.position.set(2.0, 0, 4.5);
sun.position.set(2.0 - 9, 7.5, 4.5 + 7); // outside the window wall (-x) and the loggia end (+y)
scene.add(hemi, ambient, sun, sun.target);

// ------------------------------------------------------------------ procedural textures
const texCache = {};
function rng(seed) { return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646; }
function makeTexture(name) {
  if (texCache[name]) return texCache[name];
  const c = document.createElement('canvas');
  const S = 1024; c.width = c.height = S;
  const g = c.getContext('2d');
  const r = rng(7);
  if (name === 'oak_planks') { // rustic oak, 12 planks per 2.4 m tile, along v
    const cols = 12, cw = S / cols;
    for (let i = 0; i < cols; i++) {
      let v = -r() * S;
      while (v < S) {
        const len = S * (0.45 + r() * 0.15);
        g.fillStyle = `hsl(${33 + r() * 6},${(0.42 + r() * 0.12) * 100}%,${(0.62 + r() * 0.08) * 100}%)`;
        for (const off of [0, S]) g.fillRect(i * cw, v - off, cw, len);
        for (let k = 0; k < 26; k++) {
          const x = i * cw + r() * cw;
          g.strokeStyle = `rgba(${90 + r() * 40},${60 + r() * 30},30,${0.05 + r() * 0.09})`;
          g.lineWidth = 0.5 + r() * 1.5;
          g.beginPath();
          for (const off of [0, S]) {
            g.moveTo(x, v - off);
            g.bezierCurveTo(x + (r() - .5) * 6, v - off + len * .33, x + (r() - .5) * 6, v - off + len * .66, x + (r() - .5) * 4, v - off + len);
          }
          g.stroke();
        }
        g.fillStyle = 'rgba(60,40,20,.55)';
        for (const off of [0, S]) g.fillRect(i * cw, v - off, cw, 1.5);
        v += len;
      }
      g.fillStyle = 'rgba(60,40,20,.5)';
      g.fillRect(i * cw, 0, 1.2, S);
    }
  } else if (name === 'oak_veneer') {
    g.fillStyle = '#cfa877'; g.fillRect(0, 0, S, S);
    for (let k = 0; k < 420; k++) {
      const y = r() * S;
      g.strokeStyle = `rgba(${110 + r() * 40},${70 + r() * 30},35,${0.04 + r() * 0.1})`;
      g.lineWidth = 0.5 + r() * 2;
      g.beginPath(); g.moveTo(0, y);
      g.bezierCurveTo(S * .33, y + (r() - .5) * 10, S * .66, y + (r() - .5) * 10, S, y);
      g.stroke();
    }
  } else if (name === 'marble') {
    g.fillStyle = '#f4f2ef'; g.fillRect(0, 0, S, S);
    g.filter = 'blur(1.5px)';
    for (let k = 0; k < 18; k++) {
      let x = r() * S, y = r() * S, a = r() * Math.PI * 2;
      g.strokeStyle = `rgba(120,118,115,${0.08 + r() * 0.18})`;
      g.lineWidth = 0.6 + r() * 2.5;
      g.beginPath(); g.moveTo(x, y);
      for (let j = 0; j < 60; j++) { a += (r() - .5) * .6; x += Math.cos(a) * 12; y += Math.sin(a) * 12; g.lineTo(x, y); }
      g.stroke();
    }
    g.filter = 'none';
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return (texCache[name] = t);
}

// ------------------------------------------------------------------ materials
let MATS = {};
const matCache = new Map();
const emissiveMats = new Set();
function getMaterial(m) {
  const key = typeof m === 'string' ? m : JSON.stringify(m);
  if (matCache.has(key)) return matCache.get(key);
  const d = typeof m === 'string' ? (MATS[m] || { color: '#ff00ff' }) : m;
  const p = { color: new THREE.Color(d.color || '#ffffff'), roughness: d.roughness ?? 0.6, metalness: d.metalness ?? 0 };
  if (d.opacity !== undefined) Object.assign(p, { transparent: true, opacity: d.opacity, depthWrite: false });
  if (d.double) p.side = THREE.DoubleSide;
  if (d.tex) {
    const t = makeTexture(d.tex).clone();
    t.needsUpdate = true;
    t.repeat.set(1 / (d.tex_size || 1), 1 / (d.tex_size || 1));
    p.map = t;
  }
  if (d.emissive) { p.emissive = new THREE.Color(d.emissive); p.emissiveIntensity = d.emissive_intensity ?? 1; }
  const mat = new THREE.MeshStandardMaterial(p);
  mat.userData.def = d;
  if (d.emissive) emissiveMats.add(mat);
  matCache.set(key, mat);
  return mat;
}
function boxUV(geo, w, h, d) { // world-scale UVs so textures keep their real size
  const uv = geo.attributes.uv;
  const dims = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]];
  for (let f = 0; f < 6; f++) for (let k = 0; k < 4; k++) {
    const i = f * 4 + k;
    uv.setXY(i, uv.getX(i) * dims[f][0], uv.getY(i) * dims[f][1]);
  }
  uv.needsUpdate = true;
}

// ------------------------------------------------------------------ building a design into a THREE.Group
let lightMode = 'day';
function buildPart(p, ctx) {
  let geo;
  const s = p.size ? p.size.map((v) => v * MM) : null;
  if (p.s === 'box') { geo = new THREE.BoxGeometry(s[0], s[1], s[2]); boxUV(geo, s[0], s[1], s[2]); }
  else if (p.s === 'rbox') geo = new RoundedBoxGeometry(s[0], s[1], s[2], 3, p.r * MM);
  else if (p.s === 'cyl') geo = new THREE.CylinderGeometry(p.r_top * MM, p.r * MM, p.h * MM, p.seg || 32, 1, !!p.open);
  else if (p.s === 'sphere') geo = new THREE.SphereGeometry(p.r * MM, 18, 12);
  else return null;
  const mat = getMaterial(p.m);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(p.pos[0] * MM, p.pos[1] * MM, p.pos[2] * MM);
  if (p.rot) mesh.rotation.set(...p.rot.map((a) => THREE.MathUtils.degToRad(a)));
  if (p.scale) mesh.scale.set(...p.scale);
  const transparent = mat.transparent || mat.userData.def.light_only;
  mesh.castShadow = !transparent;
  mesh.receiveShadow = !mat.userData.def.light_only;
  mesh.userData.pick = p.pick !== false;
  if (p.wall) { mesh.userData.wallNormal = new THREE.Vector3(...p.wall); ctx.walls.push(mesh); }
  if (p.ceiling) ctx.ceilings.push(mesh);
  return mesh;
}
function buildItem(it, ctx) {
  const g = new THREE.Group();
  g.name = it.id;
  g.userData.item = it;
  for (const p of it.parts) {
    if (p.s === 'light') {
      const L = p.kind === 'spot'
        ? new THREE.SpotLight(p.color, p.intensity * 18, p.distance, THREE.MathUtils.degToRad(p.angle || 50), 0.6, 2)
        : new THREE.PointLight(p.color, p.intensity * 12, p.distance, 2);
      L.position.set(p.pos[0] * MM, p.pos[1] * MM, p.pos[2] * MM);
      if (L.isSpotLight) { L.target.position.set(L.position.x, 0, L.position.z); g.add(L.target); }
      L.visible = lightMode === 'evening';
      g.add(L);
      ctx.lights.push(L);
      continue;
    }
    const m = buildPart(p, ctx);
    if (m) g.add(m);
  }
  placeGroup(g, it);
  g.visible = !it.hidden;
  return g;
}
function placeGroup(g, it) {
  g.position.set(it.at[0] * MM, it.elev * MM, it.at[1] * MM);
  g.rotation.set(0, THREE.MathUtils.degToRad(it.rot), 0);
}
function buildCtx(data) {
  MATS = data.materials;
  const ctx = { data, root: new THREE.Group(), groups: {}, walls: [], ceilings: [], lights: [] };
  for (const it of data.items) {
    const g = buildItem(it, ctx);
    ctx.groups[it.id] = g;
    ctx.root.add(g);
  }
  return ctx;
}
function disposeCtx(ctx) {
  if (!ctx) return;
  ctx.root.traverse((o) => { if (o.geometry) o.geometry.dispose(); });
  ctx.root.removeFromParent();
}

// ------------------------------------------------------------------ state
let info = { references: [] }; // /api/info: flat name, language, reference images
let rooms = [];               // [{id, name, code, area, default, versions: [{id, title, saved, chosen}]}]
let roomId = null, verId = null;
const setVb = () => { if (planVb) for (const el of $('plan').querySelectorAll('svg')) el.setAttribute('viewBox', planVb.join(' ')); };
let cur = null, cmp = null;   // built scenes: the version on screen and what it is compared with
let cmpPick = {};             // room -> version it is compared with (null = no comparison)
const versions = {};          // "room/version" -> file version (for live reload + render cache)
let mode = 'renders';         // 'renders' | '3d'
let nav = 'orbit';            // 3D navigation: 'orbit' | 'walk'
let shotIdx = 0;              // selected rendered view
let compareOn = false;
let entered3d = false;

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function splitTitle(t) {
  const i = t.indexOf(' – ');
  if (i < 0) return { k: '', t };
  const rest = t.slice(i + 3);
  return { k: t.slice(0, i), t: rest.charAt(0).toUpperCase() + rest.slice(1) };
}
const room = () => rooms.find((r) => r.id === roomId);
const verOf = (id) => room()?.versions.find((v) => v.id === id);
const verShort = (v) => (!v ? '' : splitTitle(v.title).k || v.title);
const short = (ctx) => (ctx ? verShort(verOf(ctx.data.version)) || ctx.data.title : '');
const fmtDate = (s) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}))?/.exec(s || '');
  return m ? `${+m[3]}. ${+m[2]}. ${m[1]}${m[4] ? ` ${m[4]}` : ''}` : '';
};
const R = () => cur.data.room;

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const ct = r.headers.get('content-type') || '';
  const j = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
let toastTimer = 0;
function toast(msg) {
  $('toast').textContent = msg;
  $('toast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('toast').classList.remove('show'), 3500);
}

// ------------------------------------------------------------------ sidebar: rooms
async function loadRooms() {
  rooms = await api('/api/rooms');
  renderRooms();
  renderVersionBar();
  if (!rooms.length) showEmpty(T('noRooms'));
}
function showEmpty(msg) {
  $('empty').textContent = msg || '';
  $('empty').classList.toggle('hidden', !msg);
}
function renderRooms() {
  $('list').replaceChildren(...rooms.map((r) => {
    const b = document.createElement('button');
    const on = r.id === roomId;
    b.className = 'card' + (on ? ' on' : '');
    const n = r.versions.length;
    const area = r.area ? `${lang === 'sk' ? String(r.area).replace('.', ',') : r.area} m²` : '';
    b.innerHTML = `<div class="t">${esc(r.name)}</div>
      <div class="k">${[area, n ? T('versions', n) : ''].filter(Boolean).join(' · ')}</div>`;
    if (on && cur) {
      const D = cur.data;
      const { k, t } = splitTitle(D.title);
      b.innerHTML += `<div class="more">
        <div class="vt">${k ? `<b>${esc(k)}</b> – ` : ''}${esc(t)}</div>
        ${D.summary ? `<p>${esc(D.summary)}</p>` : ''}
        ${(D.rationale || []).length ? `<ul>${D.rationale.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        ${D.notes ? `<details class="notes"><summary>${T('notes')}</summary><div>${esc(D.notes)}</div></details>` : ''}
        ${(D.errors || []).length ? `<div class="err">${esc(D.errors.join('\n'))}</div>` : ''}
      </div>`;
    }
    b.onclick = (e) => { if (!on) openRoom(r.id); else if (e.target.closest('summary')) e.stopPropagation(); };
    return b;
  }));
}

// ------------------------------------------------------------------ version bar
function renderVersionBar() {
  const r = room(); if (!r) return;
  const v = verOf(verId);
  $('ver-name').textContent = v ? v.title : '';
  $('ver').disabled = !r.versions.length;
  $('ver-menu').innerHTML = r.versions.map((x) => verRow(x, x.id === verId)).join('');
  renderCompare();
}
function verRow(x, on) {
  return `<div class="mrow${on ? ' on' : ''}" data-v="${esc(x.id)}">
      <div class="mt">${esc(x.title)}${x.chosen ? ` <span class="pill">★ ${T('chosen')}</span>` : ''}</div>
      <div class="ms">${esc(fmtDate(x.saved))}</div>
    </div>`;
}

// ------------------------------------------------------------------ compare
function renderCompare() {
  const r = room(); if (!r) return;
  const others = r.versions.filter((x) => x.id !== verId);
  $('cmp-wrap').classList.toggle('hidden', !others.length || mode !== 'renders');
  $('cmp-btn').classList.toggle('on', !!cmp);
  $('cmp-text').innerHTML = cmp ? T('comparing', esc(short(cmp))) : T('compare');
  $('cmp-off').classList.toggle('hidden', !cmp);
  $('cmp-menu').innerHTML = `<div class="mlabel">${T('compareWith')}</div>`
    + others.map((x) => verRow(x, cmp?.data.version === x.id)).join('');
}
async function setCompare(id) {
  cmpPick[roomId] = id;
  $('cmp-menu').classList.add('hidden');
  setSplitPct(50);
  await openDesign(roomId, verId, { keep: true });
}
$('cmp-btn').onclick = (e) => { e.stopPropagation(); closePops('cmp-menu'); $('cmp-menu').classList.toggle('hidden'); };
$('cmp-off').onclick = (e) => { e.stopPropagation(); setCompare(null); };
$('cmp-menu').addEventListener('click', (e) => {
  e.stopPropagation();
  const rowEl = e.target.closest('.mrow');
  if (rowEl) setCompare(rowEl.dataset.v);
});
function setSplitPct(p) {
  document.documentElement.style.setProperty('--split', `${Math.max(0, Math.min(100, p))}%`);
}
$('ver').onclick = (e) => { e.stopPropagation(); closePops('ver-menu'); $('ver-menu').classList.toggle('hidden'); };
$('ver-menu').addEventListener('click', (e) => {
  e.stopPropagation();
  const rowEl = e.target.closest('.mrow'); if (!rowEl) return;
  $('ver-menu').classList.add('hidden');
  if (rowEl.dataset.v !== verId) openDesign(roomId, rowEl.dataset.v);
});
function closePops(except) {
  for (const id of ['ver-menu', 'cmp-menu']) if (id !== except) $(id).classList.add('hidden');
}
addEventListener('click', () => closePops());

// ------------------------------------------------------------------ loading
async function fetchDesign(rid, ver) {
  const [data, v] = await Promise.all([api(`/api/scene/${rid}/${ver}`), api(`/api/version/${rid}/${ver}`)]);
  versions[data.name] = v.v;
  return buildCtx(data);
}
function compareTarget(rid, ver, data) {
  const r = rooms.find((x) => x.id === rid);
  const ok = (id) => id && id !== ver && r.versions.some((v) => v.id === id);
  return ok(cmpPick[rid]) ? cmpPick[rid] : null;
}
function openRoom(rid) {
  const v = localStorage.getItem(KEY(`ver.${rid}`));
  const r = rooms.find((x) => x.id === rid);
  const ver = r.versions.some((x) => x.id === v) ? v : r.default;
  if (ver) return openDesign(rid, ver);
  // a room without versions: show it in the list, nothing to render
  disposeCtx(cur); disposeCtx(cmp); cur = cmp = null; compareOn = false;
  roomId = rid; verId = null;
  localStorage.setItem(KEY('room'), rid);
  renderRooms(); renderVersionBar();
  $('plan-a').innerHTML = ''; $('plan-b').innerHTML = ''; $('strip').innerHTML = '';
  $('img-a').style.visibility = 'hidden'; $('busy').classList.add('hidden'); $('shot-name').textContent = '';
  showEmpty(T('noVersions'));
}
async function openDesign(rid, ver, { keep = false } = {}) {
  const sameRoom = rid === roomId;
  const prevView = sameRoom ? allViews()[shotIdx]?.name : null;
  let next, nextCmp = null;
  try {
    next = await fetchDesign(rid, ver);
    const want = compareTarget(rid, ver, next.data);
    if (want) nextCmp = await fetchDesign(rid, want);
  } catch (e) {
    console.error(e);
    toast(`${T('openFailed')}: ${e.message}`);
    return;
  }
  disposeCtx(cur); disposeCtx(cmp);
  cur = next; cmp = nextCmp;
  showEmpty('');
  compareOn = !!cmp;
  roomId = rid; verId = ver;
  MATS = cur.data.materials;
  scene.add(cur.root);
  const [bx0, by0, bx1, by1] = R().bbox;
  const cx = ((bx0 + bx1) / 2) * MM, cy = ((by0 + by1) / 2) * MM;
  sun.target.position.set(cx, 0, cy + 0.5);
  sun.position.set(cx - 9, 7.5, cy + 7.5);
  localStorage.setItem(KEY('room'), rid);
  localStorage.setItem(KEY(`ver.${rid}`), ver);
  setLight(lightMode);
  renderRooms();
  renderVersionBar();

  const views = allViews();
  const i = views.findIndex((v) => v.name === prevView);
  shotIdx = i >= 0 ? i : 0;
  $('views').innerHTML = `<option value="" disabled>${T('goToView')}</option>` + views.map((v, k) => `<option value="${k}">${k ? `${k} · ` : ''}${esc(v.name)}</option>`).join('');

  await loadPlan();
  drawStrip();
  showShot();
  ensureStills();
  if (mode === '3d' && (!keep || !sameRoom)) gotoView(R().overview);
}

// live reload when a version file, flat.yaml or the Python builders change; new versions show up too
let roomsSig = '';
setInterval(async () => {
  try {
    // the viewer was restarted (or its page code changed in --dev): start over with a fresh page
    const now = (await api('/api/info')).boot;
    if (info.boot && now && now !== info.boot) { location.reload(); return; }
    if (!cur) { const sig = JSON.stringify(await api('/api/rooms')); if (sig !== roomsSig) { roomsSig = sig; await loadRooms(); if (roomId && room()?.versions.length) openRoom(roomId); } return; }
    for (const ctx of [cur, cmp]) {
      if (!ctx) continue;
      const { v } = await api(`/api/version/${ctx.data.name}`);
      if (v !== versions[ctx.data.name]) {
        await loadRooms();
        await openDesign(roomId, verId, { keep: true });
        return;
      }
    }
    const sig = JSON.stringify(await api('/api/rooms'));
    if (roomsSig && sig !== roomsSig) await loadRooms();
    roomsSig = sig;
  } catch { /* server restarting */ }
}, 2000);

// ------------------------------------------------------------------ views / cameras
function allViews() { return cur ? [R().overview, ...(cur.data.views || [])] : []; }
function placeCamera(cam, v) {
  cam.position.set(v.pos[0] * MM, v.pos[2] * MM, v.pos[1] * MM);
  const look = new THREE.Vector3(v.look[0] * MM, v.look[2] * MM, v.look[1] * MM);
  cam.lookAt(look);
  cam.fov = v.fov || 55;
  cam.updateProjectionMatrix();
  return look;
}
function clipPlanes(c) {
  const planes = [];
  if (c?.x_min !== undefined) planes.push(new THREE.Plane(new THREE.Vector3(1, 0, 0), -c.x_min * MM));
  if (c?.x_max !== undefined) planes.push(new THREE.Plane(new THREE.Vector3(-1, 0, 0), c.x_max * MM));
  if (c?.y_min !== undefined) planes.push(new THREE.Plane(new THREE.Vector3(0, 0, 1), -c.y_min * MM));
  if (c?.y_max !== undefined) planes.push(new THREE.Plane(new THREE.Vector3(0, 0, -1), c.y_max * MM));
  return planes;
}
function insideRoom(x, y, margin = 200, P = cur?.data.room.poly) {
  if (!P) return false;
  const pts = [[x - margin, y - margin], [x + margin, y - margin], [x - margin, y + margin], [x + margin, y + margin]];
  return pts.every(([px, py]) => {
    let inside = false;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const [xi, yi] = P[i], [xj, yj] = P[j];
      if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  });
}

// ------------------------------------------------------------------ mode switch (renders / 3D)
function setMode(m, view) {
  mode = m;
  for (const b of $('mode').children) b.classList.toggle('on', b.dataset.mode === m);
  $('renders').classList.toggle('hidden', m !== 'renders');
  $('live').classList.toggle('hidden', m !== '3d');
  renderCompare();
  if (cmp) loadPlan();
  $('plan-hint').textContent = m === '3d' ? T('planHint3d') : T('planHintRenders');
  if (m === '3d') {
    resize();
    if (view) gotoView(view);
    else if (!entered3d) gotoView(R().overview);
    entered3d = true;
  }
  markPlan();
}
$('mode').addEventListener('click', (e) => { const m = e.target.dataset.mode; if (m && m !== mode) setMode(m); });
$('to3d').onclick = () => setMode('3d', allViews()[shotIdx]);

// ------------------------------------------------------------------ 3D navigation
let activeClip = [];
function gotoView(v) {
  if (!v) return;
  const look = placeCamera(camera, v);
  const vi = allViews().findIndex((x) => x.name === v.name);
  $('views').value = vi >= 0 ? String(vi) : '';
  activeClip = clipPlanes(v.clip);
  const inside = v.pos[2] < 2600 && insideRoom(v.pos[0], v.pos[1], 0);
  setNav(inside ? 'walk' : 'orbit');
  orbit.target.copy(look);
  if (!inside) orbit.update();
}
function setNav(n) {
  nav = n;
  orbit.enabled = n === 'orbit';
  for (const b of $('nav').children) b.classList.toggle('on', b.dataset.nav === n);
  $('hint').textContent = n === 'walk' ? T('hintWalk') : T('hintOrbit');
}
$('nav').addEventListener('click', (e) => {
  const n = e.target.dataset.nav; if (!n || n === nav) return;
  activeClip = [];
  if (n === 'walk') {
    if (camera.position.y > 2.4 || !insideRoom(camera.position.x / MM, camera.position.z / MM, 0)) gotoView(R().walk);
    else { camera.position.y = 1.65; setNav('walk'); }
  } else gotoView(R().overview);
});
$('views').addEventListener('change', (e) => { gotoView(allViews()[+e.target.value]); e.target.blur(); });

// walk: drag to look (street-view style), WASD / arrows to move
const euler = new THREE.Euler(0, 0, 0, 'YXZ');
let lookDrag = null;
canvas.addEventListener('pointerdown', (e) => {
  if (nav !== 'walk') return;
  lookDrag = [e.clientX, e.clientY];
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', (e) => {
  if (!lookDrag) return;
  const dx = e.clientX - lookDrag[0], dy = e.clientY - lookDrag[1];
  lookDrag = [e.clientX, e.clientY];
  euler.setFromQuaternion(camera.quaternion);
  euler.y += dx * 0.004;
  euler.x = Math.max(-1.4, Math.min(1.4, euler.x + dy * 0.004));
  camera.quaternion.setFromEuler(euler);
  $('views').value = '';
});
canvas.addEventListener('pointerup', () => { lookDrag = null; });
canvas.addEventListener('wheel', (e) => { // walk: wheel = lens
  if (nav !== 'walk') return;
  e.preventDefault();
  camera.fov = Math.max(35, Math.min(85, camera.fov + Math.sign(e.deltaY) * 3));
  camera.updateProjectionMatrix();
}, { passive: false });

const keys = {};
addEventListener('keydown', (e) => {
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
  if (e.code === 'Escape') { $('modal').classList.add('hidden'); return; }
  if (mode === 'renders') {
    const n = allViews().length;
    if (e.code === 'ArrowRight') { shotIdx = (shotIdx + 1) % n; showShot(); e.preventDefault(); }
    if (e.code === 'ArrowLeft') { shotIdx = (shotIdx - 1 + n) % n; showShot(); e.preventDefault(); }
    return;
  }
  if (nav === 'walk') { keys[e.code] = true; if (e.code.startsWith('Arrow')) e.preventDefault(); }
});
addEventListener('keyup', (e) => { keys[e.code] = false; });
addEventListener('blur', () => { for (const k in keys) keys[k] = false; });

// ------------------------------------------------------------------ light
function setLight(m) {
  lightMode = m;
  for (const b of $('light').children) b.classList.toggle('on', b.dataset.light === m);
  const ev = m === 'evening';
  sun.visible = !ev;
  hemi.intensity = ev ? 0.06 : 1.1;
  ambient.intensity = ev ? 0.02 : 0.45;
  scene.environmentIntensity = ev ? 0.12 : 1.0;
  scene.background = new THREE.Color(ev ? 0x1d2433 : 0xcfe0ee);
  renderer.toneMappingExposure = ev ? 1.0 : 1.35;
  for (const ctx of [cur, cmp]) if (ctx) for (const L of ctx.lights) L.visible = ev;
  for (const mt of emissiveMats) mt.emissiveIntensity = ev ? (mt.userData.def.emissive_intensity ?? 1) : 0.05;
}
$('light').addEventListener('click', (e) => {
  const m = e.target.dataset.light;
  if (m && m !== lightMode) { setLight(m); showShot(); ensureStills(); }
});

// walls between an outside camera and the room are cut away
const tmp = new THREE.Vector3();
function applyCutaway(ctx, cam) {
  const H = ctx.data.room.height * MM;
  const outside = !insideRoom(cam.position.x / MM, cam.position.z / MM, 0, ctx.data.room.poly) || cam.position.y > H;
  for (const w of ctx.walls) {
    if (!outside) { w.visible = true; continue; }
    w.getWorldPosition(tmp);
    w.visible = tmp.sub(cam.position).dot(w.userData.wallNormal) > 0;
  }
  for (const c of ctx.ceilings) c.visible = cam.position.y < H;
}

// ------------------------------------------------------------------ rendered views
const STILL_W = 1920, STILL_H = 1080;
const stillCam = new THREE.PerspectiveCamera(55, STILL_W / STILL_H, 0.05, 300);
let composer = null;
function ensureComposer() {
  if (composer) return;
  composer = new EffectComposer(renderer);
  composer.setPixelRatio(1);
  composer.setSize(STILL_W, STILL_H);
  composer.addPass(new RenderPass(scene, stillCam));
  const gtao = new GTAOPass(scene, stillCam, STILL_W, STILL_H);
  gtao.updateGtaoMaterial({ radius: 0.35, distanceExponent: 1.5, thickness: 1, scale: 1.2, samples: 16 });
  gtao.blendIntensity = 0.9;
  composer.addPass(gtao);
  composer.addPass(new OutputPass());
}
function renderStill(ctx, v, outW = STILL_W) {
  ensureComposer();
  placeCamera(stillCam, v);
  stillCam.aspect = STILL_W / STILL_H; stillCam.updateProjectionMatrix();
  const onScreen = cur?.root;
  if (ctx !== cur) { onScreen?.removeFromParent(); scene.add(ctx.root); }
  applyCutaway(ctx, stillCam);
  renderer.clippingPlanes = clipPlanes(v.clip);
  const pr = renderer.getPixelRatio();
  const size = renderer.getSize(new THREE.Vector2());
  renderer.setPixelRatio(1);
  renderer.setSize(STILL_W, STILL_H, false);
  composer.render();
  // read the frame in the same task (no preserveDrawingBuffer needed); scale down here, synchronously:
  // an <img>.decode() round trip can stall in a background tab
  let url;
  if (outW < STILL_W) {
    const c = document.createElement('canvas');
    c.width = outW; c.height = Math.round(outW * STILL_H / STILL_W);
    const g = c.getContext('2d');
    g.imageSmoothingQuality = 'high';
    g.drawImage(canvas, 0, 0, STILL_W, STILL_H, 0, 0, c.width, c.height);
    url = c.toDataURL('image/jpeg', 0.85);
  } else url = canvas.toDataURL('image/jpeg', 0.9);
  renderer.setPixelRatio(pr);
  renderer.setSize(size.x, size.y, false);
  renderer.clippingPlanes = [];
  if (ctx !== cur) { ctx.root.removeFromParent(); if (onScreen) scene.add(onScreen); }
  return url;
}

const stillCache = new Map();
const stillKey = (ctx, v) => `${ctx.data.name}@${versions[ctx.data.name]}|${lightMode}|${JSON.stringify([v.pos, v.look, v.fov, v.clip])}`;
const still = (ctx, v) => (ctx ? stillCache.get(stillKey(ctx, v)) : undefined);
let stillsJob = 0;
async function ensureStills() {
  const job = ++stillsJob;
  const views = allViews();
  const order = [shotIdx, ...views.keys()].filter((v, i, a) => a.indexOf(v) === i);
  for (const i of order) {
    for (const ctx of [cur, compareOn ? cmp : null]) {
      if (!ctx || still(ctx, views[i])) continue;
      await new Promise(requestAnimationFrame);
      if (job !== stillsJob) return;
      stillCache.set(stillKey(ctx, views[i]), renderStill(ctx, views[i]));
      updateStrip();
      if (i === shotIdx) showShot();
    }
  }
}

function drawStrip() {
  $('strip').innerHTML = allViews().map((v, i) => `
    <button class="thumb" data-i="${i}" title="${esc(v.name)}">
      <div class="im"><img alt=""><span class="n">${i || '◆'}</span></div>
      <div class="cap">${esc(v.name)}</div>
    </button>`).join('');
  updateStrip();
}
function updateStrip() {
  const views = allViews();
  for (const b of $('strip').children) {
    const i = +b.dataset.i;
    const src = still(cur, views[i]);
    const img = b.querySelector('img');
    if (src && img.getAttribute('src') !== src) img.src = src;
    b.classList.toggle('on', i === shotIdx);
  }
}
$('strip').addEventListener('click', (e) => {
  const b = e.target.closest('.thumb'); if (!b) return;
  shotIdx = +b.dataset.i; showShot(); ensureStills();
});

function showShot() {
  const v = allViews()[shotIdx]; if (!v) return;
  const a = still(cur, v), b = compareOn ? still(cmp, v) : null;
  $('img-a').src = a || '';
  $('img-a').style.visibility = a ? 'visible' : 'hidden';
  $('img-b').src = b || '';
  $('img-b').classList.toggle('hidden', !(compareOn && b));
  $('divider').classList.toggle('hidden', !(compareOn && b));
  $('tag-a').classList.toggle('hidden', !(compareOn && b));
  $('tag-b').classList.toggle('hidden', !(compareOn && b));
  $('tag-a').textContent = short(cur);
  $('tag-b').textContent = short(cmp);
  $('busy').classList.toggle('hidden', !!a && (!compareOn || !!b));
  $('shot-name').textContent = `${shotIdx ? `${shotIdx} · ` : ''}${v.name}`;
  updateStrip();
  const t = $('strip').children[shotIdx];
  t?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  markPlan();
}

// before / after divider
const frame = $('shot-frame');
let splitDrag = false;
function setSplit(e) {
  const r = frame.getBoundingClientRect();
  setSplitPct(((e.clientX - r.left) / r.width) * 100);
}
frame.addEventListener('pointerdown', (e) => {
  if (!cmp || e.target.closest('button')) return;
  splitDrag = true; frame.setPointerCapture(e.pointerId); setSplit(e);
});
frame.addEventListener('pointermove', (e) => { if (splitDrag) setSplit(e); });
frame.addEventListener('pointerup', () => { splitDrag = false; });

// ------------------------------------------------------------------ floor plan
// with a comparison the compared version's plan lies on top, cut at the same divider as the image
let planSvg = null, planVb0 = null, planVb = null, planRoom = null;
let planJob = 0;
async function loadPlan() {
  const job = ++planJob;
  const withB = !!cmp && mode === 'renders';
  const [a, b] = await Promise.all([api(`/api/plan/${cur.data.name}`), withB ? api(`/api/plan/${cmp.data.name}`) : null]);
  if (job !== planJob) return;
  $('plan-a').innerHTML = a;
  planSvg = $('plan-a').querySelector('svg');
  $('plan-b').innerHTML = b || '';
  const svgB = $('plan-b').querySelector('svg');
  if (svgB) {
    svgB.querySelector('#cams')?.replaceWith(planSvg.querySelector('#cams').cloneNode(true));
    svgB.querySelector('#livecam')?.remove();
  }
  planVb0 = planSvg.getAttribute('viewBox').split(' ').map(Number);
  if (planRoom !== roomId || !planVb) planVb = [...planVb0];
  planRoom = roomId;
  setVb();
  $('plan').querySelectorAll('.cam').forEach((g) => g.addEventListener('click', (e) => {
    if (planMoved) return;
    e.stopPropagation();
    const i = allViews().findIndex((v) => v.name === g.dataset.cam);
    if (i < 0) return;
    if (mode === '3d') gotoView(allViews()[i]);
    else { shotIdx = i; showShot(); ensureStills(); }
  }));
  const on = !!svgB;
  for (const id of ['plan-b', 'plan-divider', 'plan-tag-a', 'plan-tag-b', 'plan-note']) $(id).classList.toggle('hidden', !on);
  $('plan-tag-a').textContent = short(cur);
  $('plan-tag-b').textContent = on ? short(cmp) : '';
  markPlan();
}
function markPlan() {
  const name = mode === 'renders' ? allViews()[shotIdx]?.name : null;
  $('plan').querySelectorAll('.cam').forEach((g) => g.classList.toggle('active', g.dataset.cam === name));
}
const planDiv = $('plan-divider');
let planSplitDrag = false;
planDiv.addEventListener('pointerdown', (e) => { e.stopPropagation(); planSplitDrag = true; planDiv.setPointerCapture(e.pointerId); });
planDiv.addEventListener('pointermove', (e) => {
  if (!planSplitDrag) return;
  const r = $('plan').getBoundingClientRect();
  setSplitPct(((e.clientX - r.left) / r.width) * 100);
});
planDiv.addEventListener('pointerup', () => { planSplitDrag = false; });
function updateLiveCam() {
  const g = planSvg?.querySelector('#livecam');
  if (!g) return;
  const show = mode === '3d' && camera.position.y < 4;
  g.style.display = show ? '' : 'none';
  if (!show) return;
  const dir = camera.getWorldDirection(tmp);
  const ang = THREE.MathUtils.radToDeg(Math.atan2(dir.z, dir.x));
  g.setAttribute('transform', `translate(${camera.position.x / MM} ${camera.position.z / MM}) rotate(${ang})`);
}
// pan / zoom
const planBox = $('plan');
planBox.addEventListener('wheel', (e) => {
  if (!planSvg) return;
  e.preventDefault();
  const r = planSvg.getBoundingClientRect();
  const s = Math.max(planVb[2] / r.width, planVb[3] / r.height);
  const ox = (r.width * s - planVb[2]) / 2, oy = (r.height * s - planVb[3]) / 2;
  const px = planVb[0] - ox + (e.clientX - r.left) * s, py = planVb[1] - oy + (e.clientY - r.top) * s;
  const k = e.deltaY > 0 ? 1.15 : 1 / 1.15;
  planVb = [px - (px - planVb[0]) * k, py - (py - planVb[1]) * k, planVb[2] * k, planVb[3] * k];
  setVb();
}, { passive: false });
let planDrag = null, planMoved = false;
planBox.addEventListener('pointerdown', (e) => { planDrag = [e.clientX, e.clientY, planVb[0], planVb[1]]; planMoved = false; });
addEventListener('pointerup', () => { planDrag = null; });
planBox.addEventListener('pointermove', (e) => {
  if (!planDrag || !(e.buttons & 1) || !planSvg) return;
  if (Math.hypot(e.clientX - planDrag[0], e.clientY - planDrag[1]) > 4) planMoved = true;
  if (!planMoved) return;
  const r = planSvg.getBoundingClientRect();
  const s = Math.max(planVb[2] / r.width, planVb[3] / r.height);
  planVb[0] = planDrag[2] - (e.clientX - planDrag[0]) * s;
  planVb[1] = planDrag[3] - (e.clientY - planDrag[1]) * s;
  setVb();
});
planBox.addEventListener('dblclick', () => { planVb = [...planVb0]; setVb(); });

let refIdx = 0;
function showRef(i) {
  const refs = info.references || [];
  if (!refs.length) return;
  refIdx = (i + refs.length) % refs.length;
  $('modal-img').src = `/ref/${refIdx}`;
  $('modal-cap').textContent = refs[refIdx].title;
  $('modal-nav').classList.toggle('hidden', refs.length < 2);
  $('modal').classList.remove('hidden');
}
$('refs').onclick = () => showRef(refIdx);
$('modal-prev').onclick = (e) => { e.stopPropagation(); showRef(refIdx - 1); };
$('modal-next').onclick = (e) => { e.stopPropagation(); showRef(refIdx + 1); };
$('modal').onclick = () => $('modal').classList.add('hidden');

// ------------------------------------------------------------------ loop
function resize() {
  const el = $('live');
  const w = el.clientWidth, h = el.clientHeight;
  if (!w || !h) return; // hidden
  renderer.setSize(w, h, false);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe($('live'));

const clock = new THREE.Clock();
const up = new THREE.Vector3(0, 1, 0);
function tick() {
  const dt = Math.min(clock.getDelta(), 0.05);
  if (mode === '3d' && cur) {
    if (nav === 'walk') {
      const fwd = (keys.KeyW || keys.ArrowUp ? 1 : 0) - (keys.KeyS || keys.ArrowDown ? 1 : 0);
      const side = (keys.KeyD || keys.ArrowRight ? 1 : 0) - (keys.KeyA || keys.ArrowLeft ? 1 : 0);
      if (fwd || side) {
        const sp = (keys.ShiftLeft || keys.ShiftRight ? 2.8 : 1.3) * dt;
        const f = camera.getWorldDirection(new THREE.Vector3()).setY(0).normalize();
        const r = new THREE.Vector3().crossVectors(f, up);
        for (const step of [f.multiplyScalar(fwd * sp), r.multiplyScalar(side * sp)]) {
          const before = camera.position.clone();
          camera.position.add(step);
          if (!insideRoom(camera.position.x / MM, camera.position.z / MM)) camera.position.copy(before);
        }
      }
    } else orbit.update();
    applyCutaway(cur, camera);
    renderer.clippingPlanes = activeClip;
    renderer.render(scene, camera);
    renderer.clippingPlanes = [];
    updateLiveCam();
  }
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ agent: render / show jobs
// Long poll instead of timers: works in a background tab too (no requestAnimationFrame needed).
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function renderJob(job) {
  const data = await api(`/api/scene/${job.room}/${job.version}`);
  const ctx = buildCtx(data);
  const prevLight = lightMode;
  const sunT = sun.target.position.clone(), sunP = sun.position.clone();
  try {
    if (job.light && job.light !== lightMode) setLight(job.light);
    for (const L of ctx.lights) L.visible = lightMode === 'evening';
    const [bx0, by0, bx1, by1] = data.room.bbox;
    const cx = ((bx0 + bx1) / 2) * MM, cy = ((by0 + by1) / 2) * MM;
    sun.target.position.set(cx, 0, cy + 0.5); sun.position.set(cx - 9, 7.5, cy + 7.5);
    return renderStill(ctx, job.camera, Math.max(320, Math.min(job.width || 1024, STILL_W)));
  } finally {
    sun.target.position.copy(sunT); sun.position.copy(sunP);
    if (lightMode !== prevLight) setLight(prevLight);
    disposeCtx(ctx);
  }
}
async function jobLoop() {
  for (;;) {
    let job = null;
    try {
      const r = await fetch('/api/jobs/next', { cache: 'no-store' });
      if (r.status === 200) job = await r.json();
      else if (r.status !== 204) await sleep(2000);
    } catch { await sleep(3000); continue; }
    if (!job) continue;
    const what = (rid, ver) => { const r = rooms.find((x) => x.id === rid); const v = r?.versions.find((x) => x.id === ver); return `${r?.name || rid}${v ? ` – ${verShort(v)}` : ''}`; };
    if (job.type === 'show') {
      toast(T('agentShows', what(job.room, job.version)));
      await loadRooms();
      if (rooms.some((r) => r.id === job.room)) await (job.version ? openDesign(job.room, job.version) : openRoom(job.room));
      continue;
    }
    let result;
    try {
      if (!document.hidden) toast(T('agentLooks', `${what(job.room, job.version)} · ${job.camera?.name || ''}`));
      const stuck = sleep(45000).then(() => { throw new Error('the render did not finish in the page within 45 s'); });
      result = { image: await Promise.race([renderJob(job), stuck]) };   // never block the job loop
    } catch (e) { console.error(e); result = { error: String(e.message || e) }; }
    try { await api(`/api/jobs/${job.id}`, result); } catch (e) { console.error(e); }
  }
}

// ------------------------------------------------------------------ boot
let KEY = (k) => `furnitrox.${k}`;
try { info = await api('/api/info'); } catch { /* keep defaults */ }
lang = STR[info.lang] ? info.lang : 'en';
KEY = (k) => `furnitrox.${info.workspace || ''}.${k}`;   // remember per flat
document.title = info.name ? `${info.name} · furnitrox` : 'furnitrox';
$('flat-name').textContent = info.name || '';
$('refs').classList.toggle('hidden', !(info.references || []).length);
applyLang();
$('plan-hint').textContent = T('planHintRenders');
setNav('orbit');
jobLoop();
tick();
if (!info.workspace) showEmpty(T('noWorkspace'));
else {
  await loadRooms();
  roomsSig = JSON.stringify(rooms);
  const remembered = localStorage.getItem(KEY('room'));
  if (rooms.length) openRoom(rooms.some((r) => r.id === remembered) ? remembered : rooms[0].id);
}
window.furnitrox = { camera, scene, gotoView, setLight, renderer, setMode, openDesign, get cur() { return cur; }, get cmp() { return cmp; }, allViews };
