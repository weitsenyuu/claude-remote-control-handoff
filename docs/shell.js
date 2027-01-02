// Copyright (C) 2026-2027 weitsenyuu
// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Commercial
'use strict';
/* Shared by every page: markup, one-page-per-swipe moves, copy buttons and the light loop.
   app.js fills in `site`, then calls open(). */
const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
const root = document.documentElement, reel = $('#reel'), reduce = matchMedia('(prefers-reduced-motion: reduce)');
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const TICK = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 8.4l2.7 2.6L12 5.4"/></svg>';
const code = (c) => `<div class="code"><code>${c}</code><button type="button" data-copy>${site.words().copy}</button></div>`;
const page = () => site.pages[step]?.id;
let step = -1, size = innerHeight, LAST = 0;

/* A page's story starts when it arrives and stops when it leaves. */
let acts = [], scene = 0;
const later = (f, ms) => acts.push(setTimeout(f, ms));
const hush = () => { acts.forEach(clearTimeout); acts = []; scene++; };
function glide(ms, f, done) {
  const mine = scene; let from = 0;
  requestAnimationFrame(function run(at) { if (mine !== scene) return; from ||= at; const x = clamp((at - from) / ms); f(x); if (x < 1) requestAnimationFrame(run); else done?.(); });
}

/* Light eases toward site.aim[id] and is drawn only while it is on screen. */
const lights = [], lit = {};
function kindle() {
  lights.length = 0;
  $$('canvas[data-light]').forEach((c) => { const draw = Light.start(c, site.scene, site.uniforms), box = c.parentElement; box.classList.toggle('plain', !draw); lights.push({ id: c.dataset.light, draw, box }); });
  for (const l of lights) { lit[l.id] ||= { ...site.aim[l.id] }; site.cast?.(l.id, lit[l.id], l.box); }
}
let clock = 0;
function burn(ms) {
  const dt = Math.min(.05, (ms - clock) / 1000 || 0); clock = ms;
  for (const l of lights) {
    const r = l.box.getBoundingClientRect(), to = site.aim[l.id]; if (!to || r.bottom < 1 || r.top > innerHeight - 1) continue;
    const s = lit[l.id], ease = reduce.matches ? 1 : 1 - Math.exp(-dt * (to.rate || 8)); for (const k in to) s[k] += (to[k] - s[k]) * ease;
    site.cast?.(l.id, s, l.box); l.draw?.(s, reduce.matches ? 2 : ms / 1000 % 600);
  }
  requestAnimationFrame(burn);
}

function render() {
  const w = site.words(); root.lang = site.lang(); document.title = site.title(); LAST = site.pages.length - 1;
  reel.innerHTML = site.pages.map((p) => `<section class="page ${p.tone || ''}" id="p-${p.id}" aria-label="${p.name()}"><div class="in">${p.html()}</div></section>`).join('');
  $('#front').innerHTML = `<header><button type="button" class="brand" data-go="0"><svg viewBox="0 0 24 24" aria-hidden="true">${site.mark}</svg>${site.brand}</button><span>${w.lang}<a href="${site.repo}">GitHub</a></span></header>
    <div class="bar" role="slider" tabindex="0" aria-label="${w.drag}" aria-valuemin="1" aria-valuemax="${LAST + 1}">${'<i></i>'.repeat(LAST + 1)}</div>`;
  const keep = Math.max(step, 0); step = -1; site.show(); kindle(); arrive(keep);
}

/* #reel scrolls instead of the document, so a phone's address bar stays put and never resizes a page mid-swipe. */
function arrive(i) {
  if (i === step || !$('.page')) return; step = i; const tone = site.pages[i].tone;
  root.classList.toggle('onDark', tone === 'dark');
  $$('.page').forEach((p, k) => { p.classList.toggle('on', k === i); });
  const bar = $('.bar'); [...bar.children].forEach((x, k) => x.classList.toggle('on', k === i)); bar.setAttribute('aria-valuenow', i + 1); bar.setAttribute('aria-valuetext', site.pages[i].name());
  hush(); site.arrive(page()); rest();
}
/* Changes that make an iPhone rebuild the page wait until the finger is up and the scroll has stopped.
   Doing them in the middle of a swipe can cancel it, and snapping then pulls the old page back. */
let fingers = 0, calm = 0, scrolled = 0, stale = false;
function rest() { clearTimeout(calm); calm = setTimeout(() => { if (fingers) return void rest(); if (stale) fit(); settle(); }, 180); }
for (const n of ['touchstart', 'touchend', 'touchcancel']) addEventListener(n, (e) => { fingers = e.touches.length; }, { passive: true });
function settle() { $$('.page').forEach((p, k) => { p.inert = k !== step; }); root.style.background = $('meta[name=theme-color]').content = { dark: '#08090b', ground: '#f3f4f6' }[site.pages[step].tone] || '#ffffff'; }
const go = (i, smooth = true) => { i = clamp(i, 0, LAST); reel.scrollTo({ top: i * size, behavior: smooth && !reduce.matches ? 'smooth' : 'instant' }); return i; };
let resizing = false, goal = -1, across = innerWidth;
reel.addEventListener('scroll', () => { scrolled = performance.now(); rest(); if (!resizing) arrive(clamp(Math.round(reel.scrollTop / size), 0, LAST)); }, { passive: true });
/* Pages keep their height until the finger is up. An app that resizes its viewer in the middle of a swipe
   would otherwise move every page under the finger and undo the swipe. */
const measure = () => { size = reel.getBoundingClientRect().height; root.style.setProperty('--h', size + 'px'); };
function fit() {
  stale = false; const at = step; resizing = true; across = innerWidth; measure(); go(at, false);
  requestAnimationFrame(() => { go(at, false); resizing = false; site.resize?.(); });
}
addEventListener('resize', () => {
  if (!$('.page') || (reel.getBoundingClientRect().height === size && innerWidth === across)) return;
  if (fingers || performance.now() - scrolled < 200) { stale = true; rest(); } else fit();
});
let wheelAt = 0, wheelBusy = 0;
addEventListener('wheel', (e) => {
  if (e.ctrlKey) return; e.preventDefault(); const t0 = performance.now(), fresh = t0 - wheelAt > 140; wheelAt = t0;
  if (Math.abs(e.deltaY) < 4 || t0 < wheelBusy || (!fresh && Math.abs(e.deltaY) < 60)) return; wheelBusy = t0 + 700; go(step + Math.sign(e.deltaY));
}, { passive: false });
addEventListener('keydown', (e) => {
  if (e.target.matches('input,select') || e.metaKey || e.altKey) return; const k = e.key;
  const d = { ArrowDown: 1, PageDown: 1, ArrowUp: -1, PageUp: -1 }[k] ?? (e.target.matches('.bar') ? { ArrowRight: 1, ArrowLeft: -1 }[k] : 0) ?? 0;
  if (d) { e.preventDefault(); go(step + d); } else if (k === 'Home' || k === 'End') { e.preventDefault(); go(k === 'End' ? LAST : 0); }
});
const barTo = (x) => { const r = $('.bar').getBoundingClientRect(); return clamp(Math.floor((x - r.left - 8) / (r.width - 16) * (LAST + 1)), 0, LAST); };
/* The bar and the header are fixed on top of the scroller, so a swipe that starts on them never reaches it.
   They read the finger themselves: sideways on the bar drags through the pages, up or down turns one page, a tap picks a dot. */
let grip = null;
addEventListener('pointerdown', (e) => { const on = e.target.closest('.bar, header button, header a'); grip = on && e.isPrimary ? { x: e.clientX, y: e.clientY, bar: on.matches('.bar'), did: '' } : null; });
addEventListener('pointermove', (e) => {
  if (!grip || !e.isPrimary) return; const dx = e.clientX - grip.x, dy = e.clientY - grip.y;
  if (!grip.did) { if (Math.abs(dy) > 14 && Math.abs(dy) > Math.abs(dx)) { grip.did = 'turn'; go(step - Math.sign(dy)); } else if (grip.bar && Math.abs(dx) > 6) grip.did = 'drag'; }
  if (grip.did === 'drag') { const i = barTo(e.clientX); if (i !== goal) { goal = i; go(i, false); } }
});
addEventListener('pointerup', (e) => { if (grip?.bar && !grip.did) go(barTo(e.clientX)); goal = -1; });
addEventListener('pointercancel', () => { grip = null; goal = -1; });
addEventListener('click', (e) => { if (grip?.did && e.target.closest('header')) { e.preventDefault(); e.stopImmediatePropagation(); } grip = null; }, true);

/* HTTP previews may lack the Clipboard API. When copying is refused, the command is left selected. */
async function copy(b) {
  const from = b.previousElementSibling, w = site.words(); let ok = false;
  try { await navigator.clipboard.writeText(from.textContent); ok = true; } catch { const s = getSelection(); s.selectAllChildren(from); try { ok = document.execCommand('copy'); } catch { /* select by hand */ } if (ok) s.removeAllRanges(); }
  b.textContent = ok ? w.copied : w.selected; clearTimeout(b.back); b.back = setTimeout(() => { b.textContent = w.copy; }, 1600);
}
function setLang(v) { const at = step; site.setLang(v); const u = new URL(location.href); v ? u.searchParams.set('lang', v) : u.searchParams.delete('lang'); try { history.replaceState(null, '', u); } catch { /* preview frame */ } render(); go(at, false); }
addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if (d.go) go(+d.go); else if ('copy' in d) copy(b); else if (b.id === 'lang') setLang(b.value); else site.press?.(b, d);
});
addEventListener('input', (e) => { if (e.target.matches('input[type=range]')) { slide(e.target); hush(); site.drag?.(e.target); } });
addEventListener('change', (e) => { if (e.target.matches('select')) e.target.id === 'lang' ? setLang(e.target.value) : site.pick?.(e.target); });
const slide = (x) => x.style.setProperty('--at', (x.value - x.min) / (x.max - x.min));

/* Safari can run this before the stylesheet arrives. Measuring then gives the wrong page height, so wait for it. */
function open() {
  if (getComputedStyle(reel).position !== 'fixed') return void setTimeout(open, 16);
  measure(); render(); requestAnimationFrame(burn);
  const id = location.hash.slice(1), at = Math.max(site.pages.findIndex((p) => p.id === id), /^\d+$/.test(id) ? clamp(id - 1, 0, LAST) : 0); if (at > 0) go(at, false);
}
