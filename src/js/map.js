/* Belgü — interactive map (self-contained: no libraries, no tiles, no trackers).
   Pan (drag / arrow keys), zoom (wheel / +/− / buttons), clustering by screen distance, tooltips, filters, a list of
   the finds in view, and the "no map position" list kept in step with the filters. */
(() => {
  const app = document.querySelector('.mapapp');
  if (!app) return;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const svg = $('svg.map--app', app);
  const root = document.body.dataset.root || '';
  const lang = document.body.dataset.lang || 'en';
  // a missing data file (404 page) must not be parsed as JSON
  // opened from disk (offline copy): browsers block fetch() on file://, so each data file also ships as a .js that fills window.__J
  const getJSON = u => location.protocol === 'file:' ? new Promise((ok, no) => {
    const J = (window.__J = window.__J || {}), k = u.split('/').pop();
    if (J[k]) return ok(J[k]);
    const s = document.createElement('script'); s.src = u.replace(/\.json$/, '.js');
    s.onload = () => (J[k] ? ok(J[k]) : no(new Error(u))); s.onerror = () => no(new Error(u));
    document.head.appendChild(s);
  }) : fetch(u).then(r => { if (!r.ok) throw new Error(`${r.status} ${u}`); return r.json(); });
  const base = root + lang + '/';
  const W = +app.dataset.w, H = +app.dataset.h;
  const asp = () => { const r = svg.getBoundingClientRect(); return r.width ? r.height / r.width : H / W; };
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  let vb = { x: 0, y: 0, w: W, h: H };
  let home = null;                                   // view fitted to every positioned find
  const goHome = () => { if (home) { vb = { ...home }; clamp(); setVB(); } else { vb = { x: 0, y: 0, w: W, h: W * asp() }; setVB(); } };
  const NS = 'http://www.w3.org/2000/svg';
  $$('.pt, .rlbl', svg).forEach(el => el.remove());        // static markers are the no-JS fallback
  const g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'pts'); svg.appendChild(g);
  const tip = $('.maptip', app);
  const vlist = $('#vlist'), nview = $('#nview'), mcnt = $('#mcnt');
  const coarse = matchMedia('(pointer: coarse)').matches;      // touch: markers get a finger-sized hit area
  // filters: folded on a phone, always open on wider screens
  const mf = $('.mapfilt'), narrow = matchMedia('(max-width: 720px)');
  if (mf) { const sync = () => { if (!narrow.matches) mf.open = true; }; if (narrow.matches) mf.open = false; narrow.addEventListener('change', sync); }
  svg.setAttribute('tabindex', '0');
  svg.setAttribute('aria-label', (svg.getAttribute('aria-label') || 'Map') + ' — arrow keys pan, + and − zoom');

  const F = { region: '', sv: '', d0: null, d1: null, st: new Set(), t: false, d: false, x: false };
  let data = [], ui = {};
  const pass = f => (!F.region || f.r === F.region) && (!F.sv || f.sv === F.sv) &&
    (F.d0 == null || (f.d1 ?? f.d0 ?? 9999) >= F.d0) && (F.d1 == null || (f.d0 ?? -1) <= F.d1 && f.d0 != null) &&
    (!F.st.size || F.st.has(f.st)) && (!F.t || f.t) && (!F.d || f.d) && (!F.x || f.lv === 'exact');

  const px = () => vb.w / svg.getBoundingClientRect().width;      // user units per screen pixel
  const setVB = () => { svg.setAttribute('viewBox', `${vb.x} ${vb.y} ${vb.w} ${vb.h}`); schedule(); };
  const clamp = () => {
    vb.w = Math.min(Math.max(vb.w, 40), W * 1.2); vb.h = vb.w * asp();
    vb.x = Math.min(Math.max(vb.x, -vb.w * 0.25), W - vb.w * 0.75); vb.y = Math.min(Math.max(vb.y, -vb.h * 0.25), H - vb.h * 0.75);
  };
  const zoomAt = (f, cx, cy) => { const nw = vb.w / f; vb.x = cx - (cx - vb.x) / f; vb.y = cy - (cy - vb.y) / f; vb.w = nw; clamp(); setVB(); };
  const toUser = (e) => { const r = svg.getBoundingClientRect(); return { x: vb.x + (e.clientX - r.left) * vb.w / r.width, y: vb.y + (e.clientY - r.top) * vb.h / r.height }; };
  const fitW = (pts) => {
    const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
    let w = Math.max(Math.max(...xs) - Math.min(...xs), 16) * 1.25, h = Math.max(Math.max(...ys) - Math.min(...ys), 8) * 1.25;
    return Math.max(w / h < 1 / asp() ? h / asp() : w, 40);
  };
  const fit = (pts) => {
    if (!pts.length) return;
    const xs = pts.map(p => p.x).sort((a, b) => a - b), ys = pts.map(p => p.y).sort((a, b) => a - b);
    // a tall phone map: fit the dense middle of the finds (outliers stay a pan away) instead of letterboxing them all
    const q = asp() > 0.9 && pts.length > 20 ? 0.08 : 0, at = (a, f) => a[Math.min(a.length - 1, Math.max(0, Math.round(f * (a.length - 1))))];
    let x0 = at(xs, q), x1 = at(xs, 1 - q), y0 = at(ys, q), y1 = at(ys, 1 - q);
    let w = Math.max(x1 - x0, 16) * 1.22, h = Math.max(y1 - y0, 8) * 1.22;
    if (w / h < 1 / asp()) w = h / asp();
    vb = { x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - w * asp() / 2, w, h: w * asp() }; clamp(); setVB();
  };

  let raf = 0;
  const schedule = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; render(); }); };
  let groups = [], lastView = [];
  function render() {
    const k = px();
    if (!isFinite(k) || k <= 0) return;
    svg.style.setProperty('--k', k.toFixed(4)); svg.classList.toggle('is-far', k > 2.4); svg.classList.toggle('is-zoomed', !!home && vb.w < home.w * 0.8); svg.classList.toggle('is-near', vb.w < W / 4);
    const shown = data.filter(f => f.x != null && pass(f));
    const inView = shown.filter(f => f.x >= vb.x && f.x <= vb.x + vb.w && f.y >= vb.y && f.y <= vb.y + vb.h);
    // greedy distance clustering in screen space: a point joins the nearest cluster centre within D px, else starts one
    const D = 24 * k, D2 = D * D; const cs = [];
    [...inView].sort((a, b) => a.x - b.x || a.y - b.y).forEach(f => {
      let best = null, bd = D2;
      for (const c of cs) { const dx = c.x - f.x, dy = c.y - f.y, d = dx * dx + dy * dy; if (d < bd) { bd = d; best = c; } }
      if (best) { best.m.push(f); best.sx += f.x; best.sy += f.y; best.x = best.sx / best.m.length; best.y = best.sy / best.m.length; }
      else cs.push({ x: f.x, y: f.y, sx: f.x, sy: f.y, m: [f] });
    });
    groups = cs.map(c => c.m);
    const few = inView.length <= 50;
    let h = '';
    groups.forEach((gr, i) => {
      if (gr.length === 1) {
        const f = gr[0]; const cls = f.lv === 'exact' ? 'pt--e' : f.lv === 'site' ? 'pt--s' : 'pt--a';
        const r = (f.lv === 'exact' ? 3 : f.lv === 'site' ? 2.6 : 3.2) * (vb.w < W / 4 ? 1.35 : 1) * k;
        h += `<a class="pt ${cls}${f.st === 'disputed' || f.st === 'rejected' ? ' pt--q' : ''}" href="${base}${f.h}" data-i="${i}" data-id="${f.id}" aria-label="${esc(f.s + ' ' + f.n)}">` +
          (coarse ? `<circle class="hit" cx="${f.x}" cy="${f.y}" r="${22 * k}"/>` : '') +
          `<circle cx="${f.x}" cy="${f.y}" r="${r}" stroke-width="${k}"/>` +
          (few ? `<text class="pt__s" x="${f.x + r + 2 * k}" y="${f.y + 3.4 * k}" style="font-size:${10 * k}px">${esc(f.s)}</text>` : '') + '</a>';
      } else {
        const x = gr.reduce((a, f) => a + f.x, 0) / gr.length, y = gr.reduce((a, f) => a + f.y, 0) / gr.length;
        const r = (gr.length < 10 ? 8 : gr.length < 50 ? 10 : 13) * k;
        h += `<a class="cl" href="#" data-i="${i}" role="button" aria-label="${esc(nf(gr.length))}: ${esc(ui.zoom || 'zoom in')}">` +
          (coarse ? `<circle class="hit" cx="${x}" cy="${y}" r="${Math.max(r, 22 * k)}"/>` : '') +
          `<circle cx="${x}" cy="${y}" r="${r}" stroke-width="${k}"/><text x="${x}" y="${y + 3.5 * k}" style="font-size:${10 * k}px">${gr.length}</text></a>`;
      }
    });
    g.innerHTML = h;
    if (sel && ring && ring.isConnected) { ring.setAttribute('r', 11 * k); ring.style.display = pass(sel) ? '' : 'none'; }
    // list of finds in view
    inView.sort((a, b) => a.s.localeCompare(b.s, undefined, { numeric: true }));
    nview.textContent = inView.length; lastView = inView;
    if (cur && cur.live && !pv.hidden) { const i = inView.findIndex(x => x.id === cur.f.id), c = $('.pv__i', pv);
      if (c) c.textContent = i < 0 ? `– / ${inView.length}` : `${i + 1} / ${inView.length}`;
      const pb = $('[data-a=prev]', pv), nb = $('[data-a=next]', pv); if (pb) pb.disabled = i <= 0; if (nb) nb.disabled = i < 0 || i >= inView.length - 1; }
    vlist.innerHTML = inView.slice(0, 400).map(f => `<li data-id="${f.id}"><a href="${base}${f.h}" title="${esc([place(f), f.dt].filter(Boolean).join(' · '))}">` +
      `<span class="m">${esc(f.s)}</span><span class="vn">${esc(f.n)}</span></a></li>`).join('') +
      (inView.length > 400 ? `<li class="muted">+ ${inView.length - 400}</li>` : '');
    const all = data.filter(pass).length;
    mcnt.textContent = `${all} / ${data.length}`;
    const ms = $('#mcnt-s'); if (ms) ms.textContent = mcnt.textContent;
    $$('#nopos li').forEach(li => { const f = byId.get(li.dataset.fid); li.hidden = !!f && !pass(f); });
  }

  const place = f => (/^[NS]\s?\d+°/.test(f.p || '') ? '' : f.p || '');
  const nf = n => { const w = ui.fw || [ui.finds]; if (w.length < 3) return `${n} ${w[n === 1 ? 0 : w.length - 1]}`;   // ru: one / few / many
    return `${n} ${w[n % 10 === 1 && n % 100 !== 11 ? 0 : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 1 : 2]}`; };
  /* tooltip */
  const showTip = (el, e) => {
    const i = +el.dataset.i; const gr = groups[i]; if (!gr) return;
    if (gr.length === 1) {
      const f = gr[0];
      tip.innerHTML = (f.im ? `<span class="maptip__img"><img src="${root}${f.im}" alt=""></span>` : '') +
        `<b class="m">${esc(f.s)}</b> ${esc(f.n)}<br><span class="muted">${esc(place(f))}${f.dt ? ' · ' + esc(f.dt) : ''}</span><br>` +
        `<span class="small">${f.lv === 'exact' ? '● ' + esc(ui.exact) : '○ ' + esc(ui.approx) + ': ' + esc(ui['lvl_' + f.lv] || f.lv)}</span>` +
        (f.st && f.st !== 'accepted' ? ` <span class="badge badge--rust">${esc(f.st)}</span>` : '');
    } else {
      const ims = gr.filter(f => f.im).slice(0, 6);
      tip.innerHTML = (ims.length ? `<span class="maptip__strip">${ims.map(f => `<img src="${root}${f.im}" alt="">`).join('')}</span>` : '') +
        `${esc(nf(gr.length)).replace(/^\d+/, '<b>$&</b>')} · <span class="muted">${esc(placeOf(gr))}</span><br>` +
        gr.slice(0, 3).map(f => `<span class="m">${esc(f.s)}</span> ${esc(f.n)}`).join('<br>') +
        (gr.length > 3 ? `<br><span class="muted">+ ${gr.length - 3}${ui.all ? ' · ' + esc(ui.all) : ''}</span>` : '');
    }
    tip.hidden = false;
    const r = app.querySelector('.mapapp__map').getBoundingClientRect();
    const b = el.getBoundingClientRect();
    tip.style.left = Math.min(b.right - r.left + 8, r.width - 260) + 'px';
    tip.style.top = Math.max(b.top - r.top - 10, 0) + 'px';
  };
  let pinned = false;
  const unpin = () => { pinned = false; tip.classList.remove('is-pin'); tip.hidden = true; };
  g.addEventListener('mouseover', e => { const a = e.target.closest('a'); if (a && !pinned) showTip(a, e); });
  g.addEventListener('focusin', e => { const a = e.target.closest('a'); if (a && !pinned) showTip(a, e); });
  g.addEventListener('mouseout', e => { if (!pinned && (!e.relatedTarget || !e.relatedTarget.closest || !e.relatedTarget.closest('.pts a'))) tip.hidden = true; });
  g.addEventListener('focusout', () => { if (!pinned) tip.hidden = true; });
  g.addEventListener('click', e => {
    const a = e.target.closest('a.cl'); if (!a) return;
    e.preventDefault(); const gr = groups[+a.dataset.i]; if (!gr) return;
    unpin(); tip.hidden = true;
    if (fitW(gr) < vb.w * 0.8) fit(gr);          // finds sharing one coordinate never split: the sheet lists them
    sheet(gr);
  });
  tip.addEventListener('click', e => { if (e.target.closest('.maptip__x')) { unpin(); svg.focus(); } });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && pinned) { unpin(); svg.focus(); } });
  svg.addEventListener('pointerdown', () => { if (pinned) unpin(); });

  /* preview: a click shows a find beside the map (a sheet from the bottom on a phone) instead of leaving the page */
  const aside = $('.mapapp__list'), head = $('.h2', aside);
  const pv = document.createElement('div'); pv.className = 'pv'; pv.hidden = true; pv.setAttribute('role', 'region'); aside.appendChild(pv);
  const REG = {}; $$('#mf-region option').forEach(o => { if (o.value) REG[o.value] = o.textContent; });
  const placeOf = gr => { if (gr.length === 1) return gr[0].p || REG[gr[0].r] || ''; const c = {}; gr.forEach(f => c[f.r] = (c[f.r] || 0) + 1);
    const r = Object.keys(c).sort((a, b) => c[b] - c[a])[0]; return REG[r] || r || ''; };
  const mod = e => e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button === 1;
  let ring = null, sel = null;
  const mark = f => { sel = f; if (!ring) { ring = document.createElementNS(NS, 'circle'); ring.setAttribute('class', 'pv-ring'); }
    if (f && f.x != null) { ring.setAttribute('cx', f.x); ring.setAttribute('cy', f.y); ring.setAttribute('r', 11 * px()); svg.appendChild(ring); } else ring.remove(); };
  let trigger = null, cur = null;            // cur: what the preview shows; trigger: where focus goes back on close
  const close = () => { pv.hidden = true; pv.innerHTML = ''; vlist.hidden = false; head.hidden = false; app.classList.remove('pv-open', 'pv-full'); mark(null); cur = null;
    const t = trigger && (trigger.isConnected ? trigger : trigger.dataset && $(`#vlist li[data-id="${trigger.closest('li')?.dataset.id}"] a`)); trigger = null;
    if (t && t.isConnected && !t.closest('[hidden]')) t.focus(); else if (pv.contains(document.activeElement) || document.activeElement === document.body) svg.focus(); };
  const bar = (extra, back) => `<div class="pv__bar"><span class="pv__grip" aria-hidden="true"></span>${back ? `<button type="button" class="pv__b" data-a="back">← ${esc(back)}</button>` : ''}${extra || ''}` +
    `<button type="button" class="pv__b pv__x" data-a="close" aria-label="${esc(ui.close)}">×</button></div>`;
  const open = () => { const a = document.activeElement; if (!pv.contains(a) && a !== document.body) trigger = a;
    vlist.hidden = true; head.hidden = true; pv.hidden = false; app.classList.add('pv-open'); pv.scrollTop = 0; pv.focus({ preventScroll: true }); };
  pv.tabIndex = -1;
  function show(f, list, from) {          // from: the group it was picked from, where Back returns
    if (!f) return;
    const live = !list; list = list || lastView;
    let i = list.findIndex(x => x.id === f.id); if (i < 0) { list = [f]; i = 0; }
    cur = { f, live };
    const tr = f.t1 ? `<p class="pv__tr">${f.tl ? `<span class="tlm">${esc(f.tl.toUpperCase())}</span> <span lang="${esc(f.tl)}">${esc(f.t1)}</span>` : esc(f.t1)}</p>` : '';
    pv.innerHTML = bar(live || list.length > 1 ? `<span class="pv__nav"><button type="button" class="pv__b" data-a="prev" aria-label="${esc(ui.prev)}" ${i ? '' : 'disabled'}>‹</button>` +
        `<span class="m pv__i">${i + 1} / ${list.length}</span><button type="button" class="pv__b" data-a="next" aria-label="${esc(ui.next)}" ${i < list.length - 1 ? '' : 'disabled'}>›</button></span>` : '', from ? ui.group || ui.back : ui.back) +
      `<div class="pv__body">${f.im ? `<a class="pv__img" href="${base}${f.h}"><img src="${root}${f.im}" alt=""></a>` : ''}` +
      `<h3 class="pv__h"><span class="m">${esc(f.s)}</span> ${esc(f.n)}</h3>` +
      `<p class="pv__m">${esc([f.dt, place(f), REG[f.r]].filter(Boolean).filter((v, j, a) => a.indexOf(v) === j).join(' · '))}</p>` +
      (f.r1 ? `<p class="rune pv__ru" lang="otk" dir="rtl">${esc(f.r1)}</p>` : '') + (f.c1 ? `<p class="pv__tc" lang="otk-Latn">${esc(f.c1)}</p>` : '') + tr +
      `<a class="pv__go" href="${base}${f.h}">${esc(ui.open)} →</a></div>`;
    pv.setAttribute('aria-label', f.s + ' ' + f.n);
    pv.querySelector('[data-a=back]').onclick = from ? () => sheet(from) : close; pv.querySelector('[data-a=close]').onclick = close;
    const go = d => { if (live) { list = lastView; i = list.findIndex(x => x.id === f.id); if (i < 0) return; } const n = list[i + d]; if (n) show(n, live ? null : list, from); };
    pv.querySelector('[data-a=prev]')?.addEventListener('click', () => go(-1));
    pv.querySelector('[data-a=next]')?.addEventListener('click', () => go(1));
    pv._go = go; open(); mark(f);
  }
  function sheet(gr) {
    const withImg = gr.filter(f => f.im), rest = gr.filter(f => !f.im);
    pv.innerHTML = bar() + `<div class="pv__body"><h3 class="pv__h">${esc(nf(gr.length))} <span class="muted">· ${esc(placeOf(gr))}</span></h3>` +
      (withImg.length ? `<div class="pv__grid">${withImg.map(f => `<a href="${base}${f.h}" data-id="${f.id}"><span><img src="${root}${f.im}" alt="" loading="lazy"></span><b>${esc(f.n)}</b><i class="m">${esc(f.s)}</i></a>`).join('')}</div>` : '') +
      (rest.length ? `<ul class="pv__rest">${rest.map(f => `<li><a href="${base}${f.h}" data-id="${f.id}"><span class="m">${esc(f.s)}</span> ${esc(f.n)}</a></li>`).join('')}</ul>` : '') + '</div>';
    pv.setAttribute('aria-label', nf(gr.length));
    pv.querySelector('[data-a=close]').onclick = close; cur = null;
    const order = [...withImg, ...rest];
    pv.querySelectorAll('a[data-id]').forEach(a => a.addEventListener('click', e => { if (mod(e)) return; e.preventDefault(); show(byId.get(a.dataset.id), order, gr); }));
    pv._go = null; open(); mark(null);
  }
  g.addEventListener('click', e => { const a = e.target.closest('a.pt'); if (!a || mod(e)) return; e.preventDefault(); unpin(); tip.hidden = true; show(byId.get(a.dataset.id)); });
  vlist.addEventListener('click', e => { const a = e.target.closest('li[data-id] a'); if (!a || mod(e)) return; e.preventDefault(); show(byId.get(a.closest('li').dataset.id)); });
  document.addEventListener('keydown', e => {
    if (pv.hidden || /input|select|textarea/i.test(e.target.tagName)) return;
    if (e.key === 'Escape') close(); else if (pv._go && e.key === 'ArrowRight' && !svg.contains(e.target)) pv._go(1); else if (pv._go && e.key === 'ArrowLeft' && !svg.contains(e.target)) pv._go(-1);
  });
  // phone: the preview is a sheet from the bottom; drag its top edge up for more, down to close; swipe sideways for the next find
  let sw = null;
  pv.addEventListener('pointerdown', e => {
    if (!narrow.matches || e.target.closest('button, a')) return;
    sw = { x: e.clientX, y: e.clientY, bar: !!e.target.closest('.pv__bar') };
    if (sw.bar) try { pv.setPointerCapture(e.pointerId); } catch (_) { }
  });
  pv.addEventListener('pointerup', e => {
    if (!sw) return; const dx = e.clientX - sw.x, dy = e.clientY - sw.y, bar = sw.bar; sw = null;
    if (bar) {                                   // the top edge: drag up for the full sheet, down to shrink or close; a tap toggles
      if (Math.abs(dy) < 8 && Math.abs(dx) < 8) app.classList.toggle('pv-full');
      else if (dy < -30) app.classList.add('pv-full');
      else if (dy > 30) { if (app.classList.contains('pv-full')) app.classList.remove('pv-full'); else close(); }
    } else if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5 && pv._go) pv._go(dx < 0 ? 1 : -1);
  });
  pv.addEventListener('pointercancel', () => { sw = null; });

  /* list <-> marker highlight */
  vlist.addEventListener('mouseover', e => {
    const li = e.target.closest('li[data-id]'); $$('.is-hot', g).forEach(x => x.classList.remove('is-hot'));
    if (!li) return; const id = li.dataset.id;
    const i = groups.findIndex(gr => gr.some(f => f.id === id)); if (i >= 0) $(`[data-i="${i}"]`, g)?.classList.add('is-hot');
  });
  vlist.addEventListener('mouseleave', () => $$('.is-hot', g).forEach(x => x.classList.remove('is-hot')));

  /* pan / zoom */
  // one pointer drags; two pointers (touch) pinch-zoom about their midpoint
  let drag = null, pinch = null; const ptrs = new Map();
  const mid = () => { const [a, b] = [...ptrs.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1 }; };
  svg.addEventListener('pointerdown', e => {
    if (e.target.closest('.pts a')) return;     // taps on markers stay clicks
    ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY }); try { svg.setPointerCapture(e.pointerId); } catch (_) { }
    if (ptrs.size === 2) { drag = null; const m = mid(); pinch = { ...m, vb: { ...vb } }; }
    else if (ptrs.size === 1) { drag = { x: e.clientX, y: e.clientY, vb: { ...vb } }; svg.classList.add('is-drag'); }
  });
  svg.addEventListener('pointermove', e => {
    if (!ptrs.has(e.pointerId)) return; ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const r = svg.getBoundingClientRect();
    if (pinch && ptrs.size === 2) {
      const m = mid(), f = m.d / pinch.d, o = pinch.vb;
      const ux = o.x + (pinch.x - r.left) * o.w / r.width, uy = o.y + (pinch.y - r.top) * o.h / r.height;   // user point under the start midpoint
      vb.w = o.w / f; vb.h = vb.w * asp();
      vb.x = ux - (m.x - r.left) * vb.w / r.width; vb.y = uy - (m.y - r.top) * vb.h / r.height; clamp(); setVB(); return;
    }
    if (!drag) return; const dx = (e.clientX - drag.x) * vb.w / r.width, dy = (e.clientY - drag.y) * vb.h / r.height;
    vb.x = drag.vb.x - dx; vb.y = drag.vb.y - dy; clamp(); setVB();
  });
  const end = e => { ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = null; if (!ptrs.size) drag = null; svg.classList.remove('is-drag'); };
  svg.addEventListener('pointerup', end); svg.addEventListener('pointercancel', end);
  svg.addEventListener('wheel', e => { e.preventDefault(); const p = toUser(e); zoomAt(e.deltaY < 0 ? 1.25 : 0.8, p.x, p.y); }, { passive: false });
  svg.addEventListener('dblclick', e => { if (e.target.closest('.pts a')) return; const p = toUser(e); zoomAt(2, p.x, p.y); });
  $$('.mapctl button', app).forEach(b => b.addEventListener('click', () => {
    const z = +b.dataset.z; if (z === 0) goHome(); else zoomAt(z > 0 ? 1.5 : 1 / 1.5, vb.x + vb.w / 2, vb.y + vb.h / 2);
  }));
  svg.addEventListener('keydown', e => {
    const s = vb.w * 0.12;
    if (e.key === 'ArrowLeft') vb.x -= s; else if (e.key === 'ArrowRight') vb.x += s;
    else if (e.key === 'ArrowUp') vb.y -= s; else if (e.key === 'ArrowDown') vb.y += s;
    else if (e.key === '+' || e.key === '=') { zoomAt(1.4, vb.x + vb.w / 2, vb.y + vb.h / 2); e.preventDefault(); return; }
    else if (e.key === '-' || e.key === '_') { zoomAt(1 / 1.4, vb.x + vb.w / 2, vb.y + vb.h / 2); e.preventDefault(); return; }
    else if (e.key === '0') { goHome(); return; }
    else return;
    e.preventDefault(); clamp(); setVB();
  });
  window.addEventListener('resize', () => { vb.h = vb.w * asp(); setVB(); });

  /* filters */
  const regionSel = $('#mf-region'), svSel = $('#mf-sv'), d0 = $('#mf-d0'), d1 = $('#mf-d1');
  regionSel.addEventListener('change', () => { F.region = regionSel.value; schedule(); fit(data.filter(f => f.x != null && pass(f))); writeHash(); });
  svSel.addEventListener('change', () => { F.sv = svSel.value; schedule(); });
  [d0, d1].forEach(inp => inp.addEventListener('input', () => { F.d0 = d0.value ? +d0.value : null; F.d1 = d1.value ? +d1.value : null; schedule(); }));
  $$('[data-st]', app).forEach(b => b.addEventListener('click', () => {
    const k = b.dataset.st; F.st.has(k) ? F.st.delete(k) : F.st.add(k); b.setAttribute('aria-pressed', String(F.st.has(k))); schedule(); }));
  $$('[data-mf]', app).forEach(b => b.addEventListener('click', () => {
    const k = b.dataset.mf; F[k] = !F[k]; b.setAttribute('aria-pressed', String(F[k])); schedule(); }));
  $('#mf-reset').addEventListener('click', () => {
    Object.assign(F, { region: '', sv: '', d0: null, d1: null, t: false, d: false, x: false }); F.st.clear();
    regionSel.value = svSel.value = d0.value = d1.value = ''; $$('[data-st],[data-mf]', app).forEach(b => b.setAttribute('aria-pressed', 'false'));
    goHome(); writeHash();
  });
  const writeHash = () => history.replaceState(null, '', F.region ? '#region=' + F.region : location.pathname);

  let byId = new Map();
  getJSON(app.dataset.src).then(j => {
    data = j.finds; ui = j.ui; byId = new Map(data.map(f => [f.id, f]));
    const m = location.hash.match(/region=(\w+)/);
    fit(data.filter(f => f.x != null)); home = { ...vb };
    if (m) { F.region = m[1]; regionSel.value = m[1]; fit(data.filter(f => f.x != null && pass(f))); }
    setVB();
  }).catch(() => {
    const p = document.createElement('p'); p.className = 'warn warn--rust';
    p.textContent = ({ en: 'The map data could not be loaded. Reload the page.', tr: 'Harita verisi yüklenemedi. Sayfayı yenileyin.', kk: 'Карта деректері жүктелмеді. Бетті жаңартыңыз.', ru: 'Не удалось загрузить данные карты. Обновите страницу.' })[lang] || 'The map data could not be loaded.';
    app.prepend(p);
  });
})();
