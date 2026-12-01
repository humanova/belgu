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
  let groups = [];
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
        h += `<a class="cl" href="#" data-i="${i}" role="button" aria-label="${gr.length} ${esc(ui.finds || '')}: ${esc(ui.zoom || 'zoom in')}">` +
          (coarse ? `<circle class="hit" cx="${x}" cy="${y}" r="${Math.max(r, 22 * k)}"/>` : '') +
          `<circle cx="${x}" cy="${y}" r="${r}" stroke-width="${k}"/><text x="${x}" y="${y + 3.5 * k}" style="font-size:${10 * k}px">${gr.length}</text></a>`;
      }
    });
    g.innerHTML = h;
    // list of finds in view
    inView.sort((a, b) => a.s.localeCompare(b.s, undefined, { numeric: true }));
    nview.textContent = inView.length;
    vlist.innerHTML = inView.slice(0, 400).map(f => `<li data-id="${f.id}"><a href="${base}${f.h}" title="${esc([place(f), f.dt].filter(Boolean).join(' · '))}">` +
      `<span class="m">${esc(f.s)}</span><span class="vn">${esc(f.n)}</span></a></li>`).join('') +
      (inView.length > 400 ? `<li class="muted">+ ${inView.length - 400}</li>` : '');
    const all = data.filter(pass).length;
    mcnt.textContent = `${all} / ${data.length}`;
    const ms = $('#mcnt-s'); if (ms) ms.textContent = mcnt.textContent;
    $$('#nopos li').forEach(li => { const f = byId.get(li.dataset.fid); li.hidden = !!f && !pass(f); });
  }

  const place = f => (/^[NS]\s?\d+°/.test(f.p || '') ? '' : f.p || '');
  /* tooltip */
  const showTip = (el, e) => {
    const i = +el.dataset.i; const gr = groups[i]; if (!gr) return;
    if (gr.length === 1) {
      const f = gr[0];
      tip.innerHTML = (f.th ? `<span class="maptip__img"><img src="${root}${f.th}" alt=""></span>` : '') +
        `<b class="m">${esc(f.s)}</b> ${esc(f.n)}<br><span class="muted">${esc(place(f))}${f.dt ? ' · ' + esc(f.dt) : ''}</span><br>` +
        `<span class="small">${f.lv === 'exact' ? '● ' + esc(ui.exact) : '○ ' + esc(ui.approx) + ': ' + esc(ui['lvl_' + f.lv] || f.lv)}</span>` +
        (f.st && f.st !== 'accepted' ? ` <span class="badge badge--rust">${esc(f.st)}</span>` : '');
    } else {
      tip.innerHTML = `<b>${gr.length}</b> ${esc(ui.finds)}: ` + gr.slice(0, 8).map(f => `<span class="m">${esc(f.s)}</span>`).join(' ') + (gr.length > 8 ? ' …' : '');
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
    if (fitW(gr) < vb.w * 0.8) { unpin(); fit(gr); return; }
    // finds sharing one (district / locality) coordinate never split: list them instead
    pinned = true; tip.classList.add('is-pin');
    tip.innerHTML = `<button type="button" class="maptip__x" aria-label="close">×</button><b>${gr.length}</b> ${esc(ui.finds)} · ` +
      `<span class="muted">${esc(gr[0].p || '')}</span><ol>` + gr.map(f => `<li><a href="${base}${f.h}"><span class="m">${esc(f.s)}</span> ${esc(f.n)}</a></li>`).join('') + '</ol>';
    tip.hidden = false; const first = tip.querySelector('ol a'); first && first.focus();
  });
  tip.addEventListener('click', e => { if (e.target.closest('.maptip__x')) { unpin(); svg.focus(); } });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && pinned) { unpin(); svg.focus(); } });
  svg.addEventListener('pointerdown', () => { if (pinned) unpin(); });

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
