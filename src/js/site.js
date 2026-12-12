/* Belgü — progressive enhancement only; every page works without JS except search and toggles. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const store = {
    get(k, d) { try { const v = localStorage.getItem('bt-' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('bt-' + k, JSON.stringify(v)); } catch (e) {} }
  };
  const HOMO = { 'а': 'a', 'е': 'e', 'о': 'o', 'р': 'p', 'с': 'c', 'у': 'y', 'х': 'x', 'і': 'i', 'ї': 'i', 'ј': 'j', 'ӏ': 'i' };
  const fold = s => (s || '').toLowerCase().replace(/[аеорсухіїјӏ]/g, c => HOMO[c]).replace(/ı/g, 'i').replace(/ŋ/g, 'n').replace(/[γɣ]/g, 'g').replace(/ä/g, 'a')
    .normalize('NFKD').replace(/[̀-ͯ]/g, '');
  const esc = s => (s || '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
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
  /* offline copy: a folder link opens a directory listing on file://, so point it at the folder's index.html */
  if (location.protocol === 'file:') {
    const fix = a => { const h = a.getAttribute('href'); if (!h || /^([a-z][a-z0-9+.-]*:|#|\/\/)/i.test(h)) return;
      const m = h.match(/^([^?#]*\/|\.\.?)([?#].*)?$/); if (m) a.setAttribute('href', m[1].replace(/\/?$/, '/') + 'index.html' + (m[2] || '')); };
    ['click', 'auxclick', 'contextmenu'].forEach(t => document.addEventListener(t, e => { const a = e.target.closest && e.target.closest('a[href]'); if (a) fix(a); }, true));
  }

  const root = document.body.dataset.root || '';

  /* theme */
  $('.theme')?.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'paper' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('bt-theme', next); } catch (e) {}
  });

  /* "/" focuses search */
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && !$('dialog[open]')) {
      const i = $('#sq') || $('#q0') || $('#hq');
      if (i) { e.preventDefault(); i.focus(); }
    }
  });

  /* map <-> region list highlight */
  $$('[data-region]').forEach(el => {
    const on = v => $$(`[data-region="${el.dataset.region}"]`).forEach(x => x.classList.toggle('is-hot', v));
    el.addEventListener('mouseenter', () => on(true)); el.addEventListener('mouseleave', () => on(false));
    el.addEventListener('focus', () => on(true)); el.addEventListener('blur', () => on(false));
  });

  /* index: filter rows of the open region, mobile drawer, keep current find in view */
  const ix = $('#ix');
  if (ix) {
    const cur = $('[aria-current]', ix); if (cur) ix.scrollTop = cur.offsetTop - ix.clientHeight / 2;
    const iq = $('#ixq'); const rows = $$('.ix__f li', ix);
    iq?.addEventListener('input', () => { const q = fold(iq.value.trim()); rows.forEach(li => li.hidden = q && !$('a', li).dataset.k.includes(q)); });
    const btn = $('.ixbtn');
    const setOpen = v => { document.body.classList.toggle('ix-open', v); btn?.setAttribute('aria-expanded', String(v)); };
    btn?.addEventListener('click', e => { e.stopPropagation(); setOpen(!document.body.classList.contains('ix-open')); });
    document.addEventListener('click', e => {
      if (document.body.classList.contains('ix-open') && !e.target.closest('#ix') && !e.target.closest('.ixbtn')) {
        e.preventDefault(); e.stopPropagation(); setOpen(false);
      }
    }, true);
    document.addEventListener('keydown', e => { if (e.key === 'Escape') setOpen(false); });
  }

  /* finds tables: filter, flag chips, source chips, sort, table/plates */
  const ft = $('#ft');
  if (ft) {
    const tb = $('tbody', ft); const rows = $$('tr', tb); const flt = $('#flt'); const cnt = $('#cnt'); const empty = $('.empty');
    const plates = $('.plates'); const plis = plates ? $$('li', plates) : [];
    const on = new Set(), srcOn = new Set();
    const apply = () => {
      const q = fold(flt.value.trim()); let n = 0; const ok = new Set();
      rows.forEach(r => {
        const f = r.dataset.f.split(' '), s = r.dataset.src.split(' ');
        const v = (!q || r.dataset.k.includes(q)) && [...on].every(x => f.includes(x)) && (!srcOn.size || s.some(x => srcOn.has(x)));
        r.hidden = !v; if (v) { n++; ok.add(r.dataset.fid); }
      });
      plis.forEach(li => li.hidden = !ok.has(li.dataset.fid));
      cnt.textContent = `${n} / ${rows.length}`; if (empty) empty.hidden = n > 0;
    };
    flt.addEventListener('input', apply);
    $$('.tbar [data-flag]').forEach(b => b.addEventListener('click', () => {
      const k = b.dataset.flag; on.has(k) ? on.delete(k) : on.add(k); b.setAttribute('aria-pressed', String(on.has(k))); apply(); }));
    $$('.tbar [data-srcf]').forEach(b => b.addEventListener('click', () => {
      const k = b.dataset.srcf; srcOn.has(k) ? srcOn.delete(k) : srcOn.add(k); b.setAttribute('aria-pressed', String(srcOn.has(k))); apply(); }));
    const ths = $$('thead th', ft);
    ths.forEach((th, i) => {
      if (th.classList.contains('nosort')) return;
      th.addEventListener('click', () => {
        const asc = th.getAttribute('aria-sort') !== 'ascending';
        ths.forEach(x => x.removeAttribute('aria-sort')); th.setAttribute('aria-sort', asc ? 'ascending' : 'descending');
        const val = r => { const c = r.children[i]; return c.dataset.v !== undefined ? c.dataset.v : c.textContent; };
        const num = rows.every(r => val(r) === '' || !isNaN(+val(r)));
        rows.sort((a, b) => { const x = val(a), y = val(b); const d = num ? (+x || 0) - (+y || 0) : String(x).localeCompare(String(y)); return asc ? d : -d; });
        rows.forEach(r => tb.appendChild(r));
      });
    });
    const setView = v => {
      $('.tview').hidden = v === 'plates'; if (plates) plates.hidden = v !== 'plates';
      $$('.tbar [data-view]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === v))); store.set('fview', v);
    };
    $$('.tbar [data-view]').forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));
    setView(store.get('fview', 'table'));
    const hq = new URLSearchParams(location.hash.replace(/^#/, '')).get('q') || new URLSearchParams(location.search).get('q');
    if (hq) { flt.value = hq; }
    apply();
    const pts = $$('.pt');
    if (pts.length) {
      const byFid = new Map(); pts.forEach(p => p.dataset.fids.split(' ').forEach(f => byFid.set(f, p)));
      tb.addEventListener('mouseover', e => { const r = e.target.closest('tr'); pts.forEach(p => p.classList.remove('is-hot')); if (r) byFid.get(r.dataset.fid)?.classList.add('is-hot'); });
      tb.addEventListener('mouseleave', () => pts.forEach(p => p.classList.remove('is-hot')));
    }
  }

  /* reader */
  const readers = $$('.reader'); const reader = readers[0];
  if (reader) {
    const bar = $('.rbar');
    const layers = { ap: true, ...store.get('layers', { rune: true, tc: true, tr: true }) };
    let tl = store.get('tl', null) || lang;
    let size = store.get('rsize', 0);
    const render = () => {
      readers.forEach(rd => ['ap', 'rune', 'tc', 'tr'].forEach(k => rd.classList.toggle('no-' + k, !layers[k])));
      $$('.chip[data-layer]').forEach(c => c.setAttribute('aria-pressed', String(!!layers[c.dataset.layer])));
      readers.forEach(rd => { if (rd.dataset.tl) rd.dataset.tl = tl; });
      $$('.rbar .seg [data-tl]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tl === tl)));
      document.documentElement.style.setProperty('--rscale', String(1 + size * 0.14));
    };
    $$('.chip[data-layer]').forEach(c => c.addEventListener('click', () => {
      const k = c.dataset.layer; const next = { ...layers, [k]: !layers[k] };
      if (!next.ap && !next.rune && !next.tc && !next.tr) return;   // keep at least one
      Object.assign(layers, next); store.set('layers', layers); render();
    }));
    $$('.rbar .seg [data-tl]').forEach(b => b.addEventListener('click', () => { tl = b.dataset.tl; store.set('tl', tl); render(); }));
    $$('.rbar .size button').forEach(b => b.addEventListener('click', () => {
      size = Math.max(-1, Math.min(3, size + +b.dataset.size)); store.set('rsize', size); render();
    }));
    render();
    /* word pairing */
    readers.forEach(rd => rd.addEventListener('mouseover', e => {
      const w = e.target.closest('.w'); $$('.w.is-pair').forEach(x => x.classList.remove('is-pair'));
      if (!w) return; const ln = w.closest('.ln'); const ed = w.closest('[data-ed]')?.dataset.ed;
      // the runic and the transcription pair only when they come from the same edition
      $$(ed ? `[data-ed="${ed}"] .w[data-w="${w.dataset.w}"]` : `.w[data-w="${w.dataset.w}"]`, ln).forEach(x => x.classList.add('is-pair'));
    }));
    /* copy transcription for legacy lines */
    reader.addEventListener('click', e => {
      const b = e.target.closest('.cp'); if (!b) return;
      navigator.clipboard?.writeText(b.dataset.copy).then(() => { const t = b.textContent; b.textContent = '✓'; setTimeout(() => b.textContent = t, 1200); });
    });
    /* keyboard: j/k move, r/t/l toggle */
    const lines = $$('.ln', reader);
    let cur = -1;
    const focusLine = i => {
      if (i < 0 || i >= lines.length) return; lines[cur]?.classList.remove('is-focus'); cur = i;
      lines[i].classList.add('is-focus'); lines[i].focus({ preventScroll: true });
      lines[i].scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    };
    document.addEventListener('keydown', e => {
      if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) || e.metaKey || e.ctrlKey || e.altKey || $('dialog[open]')) return;
      if (e.key === 'j') { focusLine(cur + 1); } else if (e.key === 'k') { focusLine(cur - 1); }
      else if (e.key === 'r' || e.key === 't' || e.key === 'l') {
        const c = $(`.chip[data-layer="${{ r: 'rune', t: 'tc', l: 'tr' }[e.key]}"]`, bar); c?.click();
      }
    });
  }

  /* footnote popovers */
  let pop = null;
  const closePop = () => { pop?.remove(); pop = null; };
  document.addEventListener('click', e => {
    const a = e.target.closest('a.fn');
    if (!a) { if (pop && !e.target.closest('.fnpop')) closePop(); return; }
    const li = document.getElementById(a.getAttribute('href').slice(1));
    if (!li) return;
    e.preventDefault(); closePop();
    pop = document.createElement('div'); pop.className = 'fnpop'; pop.setAttribute('role', 'note');
    pop.innerHTML = `<strong>${esc(a.textContent)}</strong> ${esc(li.textContent.replace('↩', '').trim())}`;
    document.body.appendChild(pop);
    const r = a.getBoundingClientRect(); const w = pop.offsetWidth;
    pop.style.left = Math.max(8, Math.min(window.scrollX + r.left - 20, window.scrollX + innerWidth - w - 8)) + 'px';
    pop.style.top = (window.scrollY + r.bottom + 8) + 'px';
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closePop(); });
  $$('.fnback').forEach(b => b.addEventListener('click', e => { e.preventDefault(); history.back(); }));

  /* section scroll-spy */
  const snav = $('.snav');
  if (snav && 'IntersectionObserver' in window) {
    const links = $$('a', snav); const map = new Map(links.map(a => [a.getAttribute('href').slice(1), a]));
    const io = new IntersectionObserver(es => {
      es.forEach(en => { if (en.isIntersecting) { links.forEach(l => l.classList.remove('is-cur')); map.get(en.target.id)?.classList.add('is-cur'); } });
    }, { rootMargin: '-30% 0px -60% 0px' });
    $$('.osec').forEach(s => io.observe(s));
  }

  /* About: keep only the drawings that fit beside the text, so none is cut in half */
  const cool = $('.cool');
  if (cool) {
    // show all, then drop images from the end until the last row ends above the bottom of the text
    const fit = () => { const b = cool.getBoundingClientRect().bottom, fs = $$('.cool__f', cool);
      fs.forEach(f => { f.hidden = false; });
      // the last image closes the wall: drop the ones before it until it fits, and only then itself
      const last = fs[fs.length - 1];
      for (let k = fs.length - 2; k >= 0 && last && last.getBoundingClientRect().bottom > b; k--) fs[k].hidden = true;
      if (last && last.getBoundingClientRect().bottom > b) last.hidden = true; };
    fit(); window.addEventListener('load', fit); window.addEventListener('resize', fit);
  }

  /* lightbox */
  const tiles = $$('a.tile[data-lb]');
  if (tiles.length) {
    const dlg = document.createElement('dialog'); dlg.className = 'lb'; dlg.setAttribute('aria-label', 'Image viewer');
    dlg.innerHTML = `<div class="lb__stage"><img alt=""></div><div class="lb__bar"><div class="lb__meta"><div class="lb__cap"></div><div class="lb__src"></div></div>
      <span class="lb__n"></span><button class="lb__btn" data-a="prev" aria-label="Previous">←</button><button class="lb__btn" data-a="next" aria-label="Next">→</button>
      <button class="lb__btn" data-a="zoom" aria-label="Zoom">+</button><a class="lb__btn" data-a="orig" target="_blank" aria-label="Open original" style="display:grid;place-items:center;text-decoration:none">↗</a>
      <button class="lb__btn" data-a="close" aria-label="Close">✕</button></div>`;
    document.body.appendChild(dlg);
    const img = $('img', dlg), stage = $('.lb__stage', dlg);
    // desktop: the gallery's other images in a side panel, in justified rows that keep each image's proportions
    const side = document.createElement('aside'); side.className = 'lb__side'; side.setAttribute('aria-label', 'Gallery');
    const glabel = a => a.closest('.cg')?.querySelector('.cg__h')?.firstChild?.textContent.trim() || '';
    let grp = null, rows = null;
    tiles.forEach((a, k) => {
      const lbl = glabel(a);
      if (!rows || lbl !== grp) {
        grp = lbl;
        const n = tiles.filter(x => glabel(x) === lbl).length;
        if (lbl) { const h = document.createElement('p'); h.className = 'lb__gh'; h.textContent = `${lbl} · ${n}`; side.appendChild(h); }
        rows = document.createElement('div'); rows.className = 'lb__rows'; side.appendChild(rows);
      }
      const ar = Math.min(2.5, Math.max(0.5, (+a.dataset.w || 4) / (+a.dataset.h || 3)));
      const b = document.createElement('button'); b.type = 'button'; b.className = 'lb__t' + (a.classList.contains('slip') ? ' paper' : '');
      b.style.setProperty('--ar', ar.toFixed(3)); b.dataset.k = k; b.setAttribute('aria-label', a.dataset.cap || `${k + 1}`);
      const t = document.createElement('img'); t.alt = ''; t.loading = 'lazy'; t.src = $('img', a)?.getAttribute('src') || a.href;
      b.appendChild(t); rows.appendChild(b);
    });
    if (tiles.length > 3) { dlg.appendChild(side); dlg.classList.add('has-side'); }
    side.addEventListener('click', e => { const b = e.target.closest('.lb__t'); if (b) show(+b.dataset.k); });
    // zoom model: the image keeps its fitted size; transform = translate(tx, ty) scale(sc), origin at its centre
    let i = 0, opener = null, sc = 1, tx = 0, ty = 0;
    const maxSc = () => Math.max(4, (img.naturalWidth || 1) / (img.offsetWidth || 1) * 2);
    const clamp = () => {
      const W = stage.clientWidth, H = stage.clientHeight, w = img.offsetWidth * sc, h = img.offsetHeight * sc;
      const mx = Math.max(0, (w - W) / 2), my = Math.max(0, (h - H) / 2);
      tx = Math.min(mx, Math.max(-mx, tx)); ty = Math.min(my, Math.max(-my, ty));
    };
    const apply = () => {
      if (sc <= 1.001) { sc = 1; tx = ty = 0; }
      clamp();
      img.style.transform = sc === 1 ? '' : `translate(${tx}px, ${ty}px) scale(${sc})`;
      stage.classList.toggle('is-zoom', sc > 1);
    };
    // zoom to s, keeping the screen point (cx, cy) (client coordinates) still
    const zoomAt = (s, cx, cy) => {
      s = Math.min(maxSc(), Math.max(1, s));
      const r = stage.getBoundingClientRect();
      const px = (cx ?? r.left + r.width / 2) - (r.left + r.width / 2), py = (cy ?? r.top + r.height / 2) - (r.top + r.height / 2);
      const k = s / sc;
      tx = px - k * (px - tx); ty = py - k * (py - ty); sc = s;
      apply();
    };
    const reset = () => { sc = 1; tx = ty = 0; apply(); };
    const toggleAt = (cx, cy) => {
      if (sc > 1) reset();
      else zoomAt(Math.max(2.5, Math.min(maxSc(), (img.naturalWidth || 1) / (img.offsetWidth || 1))), cx, cy);
    };
    const show = k => {
      i = (k + tiles.length) % tiles.length; const a = tiles[i];
      reset();
      stage.classList.toggle('paper', a.classList.contains('slip'));
      img.src = a.href; img.alt = a.dataset.cap || '';
      $('.lb__cap', dlg).textContent = a.dataset.cap || '';
      const raw = a.dataset.raw || '', srcEl = $('.lb__src', dlg);
      let loc = raw.includes(', ') ? raw.slice(raw.indexOf(', ') + 2) : decodeURIComponent(raw.split('/').pop() || '');
      loc = loc.replace(/PDF page index (\d+)(, image xref \d+)?/, (m, n) => 'PDF ' + (+n + 1));   // index is 0-based
      srcEl.textContent = `${a.dataset.src} · ${loc}`; srcEl.title = raw; srcEl.classList.remove('is-full');
      srcEl.onclick = e => { if (e.target.closest('a')) return; const f = srcEl.classList.toggle('is-full'); srcEl.textContent = `${a.dataset.src} · ${f ? raw : loc}`; addPg(); };
      // catalogue images: the printed page, linking the Turkic Academy's PDF at that page
      const addPg = () => { if (!a.dataset.pdf || srcEl.classList.contains('is-full')) return;
        srcEl.textContent = `${a.dataset.src} · `; const l = document.createElement('a'); l.className = 'ext pg'; l.href = a.dataset.pdf;
        l.target = '_blank'; l.rel = 'noopener'; l.textContent = `${a.dataset.pdfl} ↗`; l.title = 'turkicacademy.org'; srcEl.appendChild(l); };
      addPg();
      $('.lb__n', dlg).textContent = `${i + 1} / ${tiles.length}`;
      $('[data-a=orig]', dlg).href = a.dataset.orig || a.href;
      history.replaceState(history.state, '', '#' + a.id);
      $$('.lb__t', side).forEach(b => b.toggleAttribute('aria-current', +b.dataset.k === i));
      if (dlg.open) $(`.lb__t[data-k="${i}"]`, side)?.scrollIntoView({ block: 'nearest' });
    };
    // opening adds a history entry, so the browser's back button closes the viewer and stays on the page
    const open = (k, push = true) => {
      opener = document.activeElement;
      if (push) history.pushState({ lb: 1 }, '', location.pathname + location.search + '#' + tiles[(k + tiles.length) % tiles.length].id);
      show(k); dlg.showModal();
      $(`.lb__t[data-k="${i}"]`, side)?.scrollIntoView({ block: 'nearest' });
    };
    const close = () => { if (history.state && history.state.lb) history.back(); else dlg.close(); };
    window.addEventListener('popstate', () => { if (dlg.open) dlg.close(); });
    dlg.addEventListener('cancel', e => { e.preventDefault(); close(); });      // Escape
    dlg.addEventListener('close', () => { history.replaceState(null, '', location.pathname + location.search); opener?.focus(); });
    tiles.forEach((a, k) => a.addEventListener('click', e => { e.preventDefault(); open(k); }));
    $$('[data-open-href]').forEach(a => a.addEventListener('click', e => {
      const k = tiles.findIndex(x => x.getAttribute('href') === a.getAttribute('href')); if (k >= 0) { e.preventDefault(); open(k); }
    }));
    dlg.addEventListener('click', e => {
      const b = e.target.closest('[data-a]'); if (!b) return;
      const a = b.dataset.a;
      if (a === 'prev') show(i - 1); else if (a === 'next') show(i + 1); else if (a === 'close') close();
      else if (a === 'zoom') toggleAt();
    });
    window.addEventListener('resize', () => { if (dlg.open) apply(); });
    // mouse: a click on the image zooms in at the pointer / back to fit; wheel or trackpad pinch zooms around the pointer
    stage.addEventListener('wheel', e => {
      e.preventDefault();
      const d = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
      zoomAt(sc * Math.exp(-d * (e.ctrlKey ? 0.01 : 0.0025)), e.clientX, e.clientY);
    }, { passive: false });
    dlg.addEventListener('keydown', e => {
      const step = 60;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === '+' || e.key === '=') zoomAt(sc * 1.5);
      else if (e.key === '-' || e.key === '_') zoomAt(sc / 1.5);
      else if (e.key === '0') reset();
      else if (sc > 1 && e.key.startsWith('Arrow')) {
        e.preventDefault();
        if (e.key === 'ArrowLeft') tx += step; else if (e.key === 'ArrowRight') tx -= step;
        else if (e.key === 'ArrowUp') ty += step; else if (e.key === 'ArrowDown') ty -= step;
        apply();
      }
      else if (e.key === 'ArrowLeft') show(i - 1); else if (e.key === 'ArrowRight') show(i + 1);
    });
    // pointers: drag pans when zoomed, swipes left/right (previous / next) or down (close) when not; two fingers pinch;
    // a click or tap on the image zooms in / back to fit; a click or tap on the backdrop closes
    const pts = new Map();
    let g = null;
    const two = () => { const [p, q] = [...pts.values()]; return { d: Math.hypot(p.x - q.x, p.y - q.y), x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }; };
    stage.addEventListener('pointerdown', e => {
      if (e.target.closest('[data-a]')) return;
      stage.setPointerCapture(e.pointerId);
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pts.size === 1) g = { kind: 'one', x0: e.clientX, y0: e.clientY, tx0: tx, ty0: ty, moved: false, t0: Date.now(), bg: e.target === stage };
      else if (pts.size === 2) { const m = two(); g = { kind: 'pinch', d0: m.d, sc0: sc, x: m.x, y: m.y, moved: true }; }
    });
    stage.addEventListener('pointermove', e => {
      if (!pts.has(e.pointerId) || !g) return;
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (g.kind === 'pinch' && pts.size >= 2) {
        const m = two();
        tx += m.x - g.x; ty += m.y - g.y; g.x = m.x; g.y = m.y;      // two-finger pan
        zoomAt(g.sc0 * m.d / (g.d0 || 1), m.x, m.y);
      } else if (g.kind === 'one') {
        const dx = e.clientX - g.x0, dy = e.clientY - g.y0;
        if (Math.abs(dx) + Math.abs(dy) > 6) g.moved = true;
        if (sc > 1) { tx = g.tx0 + dx; ty = g.ty0 + dy; apply(); stage.classList.add('is-pan'); }
        else if (g.moved && e.pointerType !== 'mouse') img.style.transform = `translate(${dx}px, ${Math.max(0, dy)}px)`;
      }
    });
    const end = e => {
      if (!pts.has(e.pointerId)) return;
      pts.delete(e.pointerId);
      stage.classList.remove('is-pan');
      if (!g) return;
      if (g.kind === 'pinch') {
        if (pts.size === 0) g = null;
        else { const [p] = [...pts.values()]; g = { kind: 'one', x0: p.x, y0: p.y, tx0: tx, ty0: ty, moved: true, t0: Date.now(), pinched: true }; }
        return;
      }
      const dx = e.clientX - g.x0, dy = e.clientY - g.y0, fast = Date.now() - g.t0 < 600;
      if (sc === 1) img.style.transform = '';
      if (g.pinched) { /* rest of a pinch */ }
      else if (e.type === 'pointerup' && sc === 1 && g.moved) {
        if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) show(i + (dx < 0 ? 1 : -1));
        else if (dy > 80 && fast && e.pointerType !== 'mouse') close();
      } else if (e.type === 'pointerup' && !g.moved) {
        if (g.bg && sc === 1) close();
        else toggleAt(e.clientX, e.clientY);
      }
      g = null;
    };
    stage.addEventListener('pointerup', end);
    stage.addEventListener('pointercancel', end);
    const m = location.hash.match(/^#(img-[\w-]+)$/);
    if (m) { const k = tiles.findIndex(a => a.id === m[1]); if (k >= 0) open(k, false); }      // a link to one image: no extra history entry
  }

  /* dictionary */
  const dq = $('#dq');
  if (dq) {
    const main = $('.dict__main'); const ents = $$('.de', main); const groups = $$('.dgrp', main); const empty = $('.empty', main);
    dq.addEventListener('input', () => {
      const q = fold(dq.value.trim()); let n = 0;
      ents.forEach(d => { const ok = !q || d.dataset.k.includes(q); d.hidden = !ok; if (ok) n++; });
      groups.forEach(g => g.hidden = !$$('.de:not([hidden])', g).length);
      empty.hidden = n > 0;
    });
    const set = g => { main.dataset.gl = g; $$('.dict__side [data-gl]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.gl === g))); store.set('gl', g); };
    $$('.dict__side [data-gl]').forEach(b => b.addEventListener('click', () => set(b.dataset.gl)));
    set(store.get('gl', lang));
  }

  /* table filter (sources) */
  /* sortable tables (literature): header buttons; numbers sort largest first on the first click, blanks always last */
  $$('table.sortable').forEach(tbl => {
    const ths = $$('thead th', tbl), tb = $('tbody', tbl);
    ths.forEach((th, i) => {
      const b = $('.thsort', th); if (!b) return;
      b.addEventListener('click', () => {
        const num = th.classList.contains('num'), cur = th.getAttribute('aria-sort');
        const asc = cur ? cur !== 'ascending' : !num;
        ths.forEach(x => x.removeAttribute('aria-sort')); th.setAttribute('aria-sort', asc ? 'ascending' : 'descending');
        const val = r => { const c = r.children[i]; return (c.dataset.v !== undefined ? c.dataset.v : c.textContent).trim(); };
        const rows = $$(':scope > tr', tb);
        rows.sort((a, b2) => {
          const x = val(a), y = val(b2);
          if (!x || !y) return !x && !y ? 0 : (!x ? 1 : -1);
          const d = num ? (+x) - (+y) : x.localeCompare(y, lang);
          return asc ? d : -d;
        });
        rows.forEach(r => tb.appendChild(r));
      });
    });
  });

  $$('.tblfilter').forEach(inp => {
    const rows = $$(`#${inp.dataset.table} tbody tr`);
    inp.addEventListener('input', () => { const q = fold(inp.value.trim()); rows.forEach(r => r.hidden = q && !r.dataset.k.includes(q) && !fold(r.textContent).includes(q)); });
  });

  /* re-apply in-page anchors once the runic font has loaded (layout shifts after font-display: block) */
  if (location.hash && !/^#img-/.test(location.hash) && document.fonts) {
    document.fonts.ready.then(() => { const el = document.getElementById(decodeURIComponent(location.hash.slice(1))); el?.scrollIntoView(); });
  }

  /* search forms elsewhere: send the query in the fragment */
  document.querySelectorAll('form.hsearch, form.ix__q, form.bigsearch:not(#sform)').forEach(f => f.addEventListener('submit', e => {
    const q = f.querySelector('input[name=q]')?.value.trim();
    if (!q) return;
    e.preventDefault();
    location.href = f.getAttribute('action') + '#q=' + encodeURIComponent(q);
  }));

  /* search */
  const res = $('#results');
  if (res) {
    const sq = $('#sq');
    // q may come as ?q= or #q= (some servers redirect *.html and drop the query string; fragments survive)
    const params = new URLSearchParams(location.search);
    const hq = new URLSearchParams(location.hash.replace(/^#/, ''));
    sq.value = params.get('q') || hq.get('q') || '';
    let idx = null;
    const load = () => idx ? Promise.resolve(idx) : getJSON(res.dataset.index).then(j => {
      j.docs.forEach(d => { d._f = fold([d.s, d.n, d.tc, d.tr, d.g, d.x, d.w, d.r].filter(Boolean).join(' \u0001 ')); });
      return (idx = j);
    }).catch(() => {
      res.innerHTML = `<p class="warn warn--rust">${esc(({ en: 'The search index could not be loaded. Reload the page.', tr: 'Arama dizini yüklenemedi. Sayfayı yenileyin.', kk: 'Іздеу индексі жүктелмеді. Бетті жаңартыңыз.', ru: 'Не удалось загрузить поисковый индекс. Обновите страницу.' })[lang] || 'The search index could not be loaded.')}</p>`;
      return null;
    });
    const mark = (s, terms) => {
      let h = esc(s || ''); if (!terms.length) return h;
      const f = fold(s || ''); const spans = [];
      terms.forEach(t => { let p = 0; while ((p = f.indexOf(t, p)) >= 0) { spans.push([p, p + t.length]); p += t.length; } });
      if (!spans.length || f.length !== (s || '').length) return h;
      spans.sort((a, b) => a[0] - b[0]); let out = '', last = 0;
      spans.forEach(([a, b]) => { if (a < last) return; out += esc(s.slice(last, a)) + '<mark>' + esc(s.slice(a, b)) + '</mark>'; last = b; });
      return out + esc(s.slice(last));
    };
    const snippet = (s, terms, n = 220) => {
      if (!s) return ''; const f = fold(s); let p = terms.length ? f.indexOf(terms[0]) : 0; if (p < 0) p = 0;
      const a = Math.max(0, p - 80), cs = Array.from(s), ca = Array.from(s.slice(0, a)).length;   // code points: never split a runic letter
      return (ca ? '…' : '') + cs.slice(ca, ca + n).join('') + (ca + n < cs.length ? '…' : '');
    };
    const run = () => {
      const q = sq.value.trim();
      history.replaceState(null, '', q ? '#q=' + encodeURIComponent(q) : location.pathname);
      if (!q) { res.innerHTML = ''; return; }
      load().then(j => {
        if (!j) return;
        const runic = /[\u{10C00}-\u{10C4F}]/u.test(q);
        const terms = runic ? [] : fold(q).split(/\s+/).filter(Boolean);
        const hits = { o: [], l: [], d: [], p: [], r: [] };
        j.docs.forEach(d => {
          const ok = runic ? (d.u || '').includes(q) : terms.every(t => d._f.includes(t));
          if (ok) hits[d.t].push(d);
        });
        const U = j.ui; const base = root + lang + '/';
        const grp = (key, label, list, fn) => list.length ? `<section class="rgrp"><h2>${esc(label)} <span class="count">${list.length}</span></h2>
          <div class="hits" data-k="${key}">${list.slice(0, 40).map(fn).join('')}</div>${list.length > 40 ? `<button class="more" data-k="${key}">+ ${list.length - 40}</button>` : ''}</section>` : '';
        const fns = {
          o: d => `<div class="hit"><span class="hit__s">${esc(d.s)}</span><a class="hit__t" href="${base}${d.h}">${mark(d.n, terms)}</a><span class="muted small">${esc(d.r)}</span></div>`,
          l: d => `<div class="hit"><span class="hit__s">${esc(d.s)} : ${esc(d.no)}</span><a class="hit__t" href="${base}${d.h}">${esc(d.n)} · ${esc(U.line)} ${esc(d.no)}</a>
            ${d.u ? `<p class="rune" lang="otk" dir="rtl">${esc(d.u).replace(/:/g, '<span class="sep">:</span>')}</p>` : ''}
            <p class="hit__tc" lang="otk-Latn">${mark(snippet(d.tc, terms), terms)}</p><p class="hit__tr">${mark(snippet(d.tr, terms), terms)}</p></div>`,
          d: d => `<div class="hit"><span class="hit__s"></span><a class="hit__t" href="${base}dictionary/#d-${d.a}" lang="otk-Latn">${mark(d.n, terms)}</a><p class="hit__tr">${mark(snippet(d.g, terms), terms)}</p></div>`,
          p: d => `<div class="hit"><span class="hit__s">${esc(d.s)}</span><a class="hit__t" href="${base}${d.h}">${esc(d.n)}</a><p class="hit__x">${mark(snippet(d.x, terms, 260), terms)}</p></div>`,
          r: d => `<div class="hit"><span class="hit__s">${esc(d.s)}</span><a class="hit__t" href="${base}${d.h}">${esc(d.n)} · ${esc(d.w)} · ${esc(d.loc)}</a>
            <p class="hit__tc" lang="otk-Latn">${mark(snippet(d.tc, terms), terms)}</p><p class="hit__tr">${mark(snippet(d.tr, terms), terms)}</p></div>`
        };
        const html = grp('o', U.res_objects, hits.o, fns.o) + grp('l', U.res_lines, hits.l, fns.l) + grp('d', U.res_dict, hits.d, fns.d) +
          grp('r', U.res_other, hits.r, fns.r) + grp('p', U.res_desc, hits.p, fns.p);
        res.innerHTML = html || `<p class="muted">${esc(U.no_match)}</p>`;
        $$('.more', res).forEach(b => b.addEventListener('click', () => {
          const k = b.dataset.k; $(`.hits[data-k="${k}"]`, res).innerHTML = hits[k].map(fns[k]).join(''); b.remove();
        }));
      });
    };
    let tmr; sq.addEventListener('input', () => { clearTimeout(tmr); tmr = setTimeout(run, 160); });
    $('#sform').addEventListener('submit', e => { e.preventDefault(); run(); });
    if (sq.value) run();
  }
  /* runic signs: value, confidence and evidence for each sign (hover, focus or tap) */
  const SIGN = '.rune--tok b[class^="g"], .rune--tok i[class^="g"], .ap i[class^="g"], .inv i[class^="g"], .inv li.sgi';
  if (document.querySelector(SIGN)) {
    let info = null, pop = null, pinned = null;
    const root = document.body.dataset.root || '';
    const L = { en: ['value', 'confidence', 'basis', 'evidence', 'Unicode', 'no Unicode letter: shown as drawn'],
                kk: ['мәні', 'сенімділік', 'негіз', 'дәлел', 'Unicode', 'Unicode әрпі жоқ: сызылған күйінде'],
                ru: ['значение', 'надёжность', 'основание', 'обоснование', 'Unicode', 'нет буквы Unicode: показан как в издании'],
                tr: ['değer', 'güven', 'dayanak', 'kanıt', 'Unicode', 'Unicode harfi yok: basıldığı gibi'] }[lang] || [];
    const load = () => info ? Promise.resolve(info) : getJSON(root + 'idx/glyphs.json').then(j => (info = j)).catch(() => null);
    const esc = x => String(x ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    const show = (el) => load().then(j => {
      if (!j) return;
      const c = [...el.classList].find(k => /^g\d+$/.test(k)); const g = j[c]; if (!g) return;
      if (!pop) { pop = document.createElement('div'); pop.className = 'signpop'; pop.setAttribute('role', 'tooltip'); document.body.appendChild(pop); }
      const u = el.tagName === 'B' ? el.textContent : g.u;
      const lo = ['low', 'none'].includes(g.c) || el.classList.contains('lo');
      pop.innerHTML = `<span class="signpop__g"><i class="${c}"></i></span>` +
        (u && !el.classList.contains('ph') ? `<b class="signpop__u" lang="otk">${esc(u)}</b> <span class="muted small">${esc(g.name || '')}</span>` : `<span class="muted small">${esc(L[5])}</span>`) +
        `<dl><dt>${L[0]}</dt><dd class="m">${esc(g.v || '?')}</dd><dt>${L[1]}</dt><dd><span class="cfw cfw--${esc(g.c || '')}">${esc(g.c || '—')}</span></dd>` +
        (g.b ? `<dt>${L[2]}</dt><dd>${esc(g.b)}</dd>` : '') + (g.dec ? `<dt>${L[3]}</dt><dd>${esc(g.dec)}${g.fit ? ' · fit ' + esc(g.fit) : ''}</dd>` : '') +
        `</dl><span class="m small muted">${esc(g.id)}${g.n ? ' · n=' + g.n : ''}</span>`;
      pop.classList.toggle('is-lo', lo);
      pop.hidden = false;
      const r = el.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
      let x = Math.min(Math.max(8, r.left + r.width / 2 - pw / 2), innerWidth - pw - 8), y = r.top - ph - 8;
      if (y < 48) y = r.bottom + 8;
      pop.style.left = x + scrollX + 'px'; pop.style.top = y + scrollY + 'px';
    });
    const hide = () => { if (pop && !pinned) pop.hidden = true; };
    document.addEventListener('mouseover', e => { const el = e.target.closest(SIGN); if (el && !pinned) show(el); else if (!el) hide(); });
    document.addEventListener('click', e => {
      const el = e.target.closest(SIGN);
      if (el) { pinned = el; show(el); e.stopPropagation(); }
      else if (pinned && !e.target.closest('.signpop')) { pinned = null; hide(); }
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && pinned) { pinned = null; hide(); } });
  }
  /* dictionary: clamped glosses open on click */
  document.addEventListener('click', e => { const b = e.target.closest('.de__b'); if (b && !e.target.closest('a')) b.classList.toggle('is-open'); });
  /* one reader, every edition: runic / transcription source pickers and translation columns */
  const mr = document.querySelector('.reader--multi');
  if (mr) {
    const cols = document.querySelector('.trcols');
    const opts = cols ? JSON.parse(cols.dataset.opts || '[]') : [];
    const avail = new Set(opts.map(o => o[0]));
    let pick = (() => { try { return JSON.parse(localStorage.getItem('kam-trcols') || 'null'); } catch (_) { return null; } })();
    const sameKind = v => v.replace(/^[a-z]+\d*-/, '');           // "b-en" -> "en", "t1-x" -> "x"
    let cur = cols ? cols.dataset.def.split(' ').filter(Boolean) : [];
    if (pick && pick.length) {                                      // re-use the reader's last choice where this page has it
      const m = pick.map(p => avail.has(p) ? p : opts.find(o => sameKind(o[0]) === sameKind(p))?.[0]).filter(Boolean);
      if (m.length) cur = [...new Set(m)].slice(0, 4);
    }
    const showSrc = (kind, ed) => mr.querySelectorAll('.ln').forEach(li => {   // the chosen edition, else another one (marked)
      const els = [...li.querySelectorAll(kind === 'rx' ? '.rx' : '.ln-tc')]; if (!els.length) return;
      const hit = els.find(el => el.dataset.ed === ed);
      els.forEach(el => { el.hidden = true; el.classList.remove('fb'); });
      if (hit) hit.hidden = false; else { els[0].hidden = false; els[0].classList.add('fb'); }
    });
    document.querySelectorAll('select[data-pick]').forEach(s => s.addEventListener('change', () => showSrc(s.dataset.pick, s.value)));
    const renderCols = () => {
      mr.querySelectorAll('.tx').forEach(p => { p.hidden = true; p.classList.remove('c1', 'c2', 'c3', 'c4', 'fb'); });
      mr.querySelectorAll('.ln').forEach(li => {
        cur.forEach((o, j) => { const p = li.querySelector(`.tx[data-o="${o}"]`); if (p) { p.hidden = false; p.classList.add('c' + (j + 1)); } });
        if (cur.length && !li.querySelector('.tx.c1')) {                // first column: another edition's translation, marked
          const alt = [...li.querySelectorAll('.tx')].find(p => p.hidden); if (alt) { alt.hidden = false; alt.classList.add('c1', 'fb'); }
        }
      });
      (mr.closest('.mrw') || mr).style.setProperty('--ntr', String(Math.max(1, cur.length)));
      if (!cols) return;
      const esc = x => String(x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      // one header cell per translation column, in the same grid as the lines: "Language · edition", × to hide, + to add
      cols.querySelectorAll('.trc').forEach(n => n.remove());
      const more = cur.length < Math.min(4, opts.length);
      cur.forEach((o, j) => {
        const l = document.createElement('label'); l.className = 'sel trc';
        l.innerHTML = `<select data-col="${j}">${opts.map(([v, t]) => `<option value="${esc(v)}"${v === o ? ' selected' : ''}${v !== o && cur.includes(v) ? ' disabled' : ''}>${esc(t)}</option>`).join('')}</select>` +
          (cur.length > 1 ? `<button type="button" class="trc__x" title="${esc(cols.dataset.hide || '')}" aria-label="${esc(cols.dataset.hide || '×')}">×</button>` : '') +
          (more && j === cur.length - 1 ? `<button type="button" class="trc__add" title="${esc(cols.dataset.add || '')}" aria-label="${esc(cols.dataset.add || '+')}">+</button>` : '');
        cols.appendChild(l);
      });
    };
    const save = () => { try { localStorage.setItem('kam-trcols', JSON.stringify(cur)); } catch (_) { } };
    if (cols) {
      cols.addEventListener('change', e => { const s = e.target.closest('select[data-col]'); if (s) { cur[+s.dataset.col] = s.value; renderCols(); save(); } });
      cols.addEventListener('click', e => {
        if (e.target.closest('.trc__x')) { const j = +e.target.closest('.trc').querySelector('select').dataset.col; cur.splice(j, 1); renderCols(); save(); }
        else if (e.target.closest('.trc__add')) { const nx = opts.find(o => !cur.includes(o[0])); if (nx) { cur.push(nx[0]); renderCols(); save(); } }
      });
    }
    renderCols();
  }
  /* record header: "More" opens the secondary cells (phones) */
  document.querySelectorAll('.ids-more button').forEach(b => b.addEventListener('click', () => {
    const open = b.closest('.ids').classList.toggle('is-open'); b.setAttribute('aria-expanded', String(open));
  }));
  /* phones: the site bar slides away while scrolling down, back on the way up */
  {
    let lastY = scrollY, ticking = false;
    const mq = matchMedia('(max-width: 720px)');
    addEventListener('scroll', () => {
      if (ticking) return; ticking = true;
      requestAnimationFrame(() => {
        const y = scrollY, d = y - lastY;
        if (!mq.matches || y < 80 || document.body.classList.contains('ix-open')) document.body.classList.remove('hdr-hide');
        else if (d > 6) document.body.classList.add('hdr-hide');
        else if (d < -6) document.body.classList.remove('hdr-hide');
        if (Math.abs(d) > 6 || y < 80) lastY = y;
        ticking = false;
      });
    }, { passive: true });
  }
  /* home map: a card for the point under the pointer, and the "Start with" list pins its inscription on the map */
  document.querySelectorAll('.mapstrip--home').forEach(fig => {
    const wrap = fig.querySelector('.mapstrip__map'), svg = wrap && wrap.querySelector('svg.map');
    if (!svg) return;
    const NS = 'http://www.w3.org/2000/svg', k = parseFloat(svg.style.getPropertyValue('--k')) || 1;
    const pts = [...svg.querySelectorAll('a.pt')], byFid = new Map();
    pts.forEach(a => (a.dataset.fids || '').split(' ').forEach(f => byFid.set(f, a)));
    const card = document.createElement('div'); card.className = 'mapcard'; card.hidden = true; wrap.appendChild(card);
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
    const at = a => { const c = a.querySelector('circle:not(.hit)'); return [+c.getAttribute('cx'), +c.getAttribute('cy')]; };
    const px = (x, y) => { const m = svg.getScreenCTM(), p = svg.createSVGPoint(), b = wrap.getBoundingClientRect(); p.x = x; p.y = y; const q = p.matrixTransform(m); return [q.x - b.left + wrap.scrollLeft, q.y - b.top]; };
    const hover = matchMedia('(hover: hover)').matches;
    if (hover) pts.forEach(a => {
      const tt = a.querySelector('title'); if (tt && a.dataset.name) { a.setAttribute('aria-label', tt.textContent); tt.remove(); }
      const show = () => {
        if (!a.dataset.name) return;
        const n = +a.dataset.n || 1, more = n > 1 ? ' · ' + esc((wrap.dataset.more || '').replace('{n}', n - 1)) : '';
        card.innerHTML = (a.dataset.img ? `<img src="${esc(a.dataset.img)}" alt="">` : '') +
          `<div><b>${esc(a.dataset.name)}</b><div class="mapcard__m"><span class="m">${esc(a.dataset.sig)}</span>${more}</div></div>`;
        card.hidden = false;
        const [x, y] = px(...at(a)), w = card.offsetWidth, h = card.offsetHeight;
        let L = x + 14; if (L + w > wrap.scrollLeft + wrap.clientWidth - 6) L = x - w - 14;
        card.style.left = Math.max(6, L) + 'px'; card.style.top = Math.max(6, Math.min(y - h / 2, wrap.clientHeight - h - 6)) + 'px';
      };
      a.addEventListener('mouseenter', show); a.addEventListener('focus', show);
      a.addEventListener('mouseleave', () => { card.hidden = true; }); a.addEventListener('blur', () => { card.hidden = true; });
    });
    const pin = document.createElementNS(NS, 'g'); pin.setAttribute('class', 'hs-pin'); svg.appendChild(pin);
    const unpin = () => { pin.replaceChildren(); svg.classList.remove('is-focus'); pts.forEach(a => a.classList.remove('is-on')); fig.querySelectorAll('.hs a.is-hot').forEach(l => l.classList.remove('is-hot')); };
    fig.querySelectorAll('.hs a[data-fid]').forEach(l => {
      const on = () => {
        unpin(); const a = byFid.get(l.dataset.fid); l.classList.add('is-hot'); if (!a) return;
        svg.classList.add('is-focus'); a.classList.add('is-on');
        const [x, y] = at(a), left = px(x, y)[0] - wrap.scrollLeft > wrap.clientWidth * 0.6;
        const c = document.createElementNS(NS, 'circle'); c.setAttribute('cx', x); c.setAttribute('cy', y); c.setAttribute('r', 9 * k); pin.appendChild(c);
        const tx = document.createElementNS(NS, 'text'); tx.setAttribute('x', x + (left ? -14 : 14) * k); tx.setAttribute('y', y + 4 * k);
        tx.setAttribute('text-anchor', left ? 'end' : 'start'); tx.style.fontSize = (13 * k) + 'px';
        tx.textContent = l.querySelector('.hs__n').textContent; pin.appendChild(tx);
      };
      if (hover) { l.addEventListener('mouseenter', on); l.addEventListener('mouseleave', unpin); }   // a tap just opens the page
      l.addEventListener('focus', on); l.addEventListener('blur', unpin);
    });
  });
  /* home map strip on a phone: open centred on where the finds are, not on its left edge */
  document.querySelectorAll('.mapstrip__map').forEach(st => {
    if (st.scrollWidth <= st.clientWidth + 4) return;
    const r0 = st.getBoundingClientRect(), xs = [...st.querySelectorAll('.pt')].map(p => { const r = p.getBoundingClientRect(); return r.left + r.width / 2 - r0.left; });
    if (!xs.length) return;
    xs.sort((a, b) => a - b);
    st.scrollLeft = Math.max(0, xs[Math.floor(xs.length / 2)] - st.clientWidth / 2);
  });
  /* chip rows that scroll sideways show a fade at the right edge until scrolled to the end */
  document.querySelectorAll('.tbar .chips').forEach(c => {
    const upd = () => c.classList.toggle('is-more', c.scrollWidth - c.clientWidth - c.scrollLeft > 4);
    upd(); c.addEventListener('scroll', upd, { passive: true }); addEventListener('resize', upd);
  });
  /* literature without any link: library catalogue searches (built here, so the pages stay light) */
  document.querySelectorAll('.littab td.ref, .refs .ref, ol.lit .ref').forEach(el => {
    if (el.querySelector('a.ext:not(.ext--dead)')) return;
    const ti = el.querySelector('.ti')?.textContent.trim(), au = el.querySelector('.au')?.textContent.trim() || '';
    const sur = au.split(/[;,&]/)[0].trim().split(/\s+/).filter(w => w.length > 1).sort((a, b) => b.length - a.length)[0] || '';
    const q = ti || el.textContent.replace(/\b(1[789]|20)\d\d\b/g, '').replace(/\s+/g, ' ').trim().slice(0, 140);
    if (!q || q.length < 6) return;
    const enc = encodeURIComponent;
    const s = document.createElement('span'); s.className = 'lk';
    s.innerHTML = `find: <a href="https://search.worldcat.org/search?q=${enc(q + (sur ? ' ' + sur : ''))}" target="_blank" rel="noopener">WorldCat</a> · `
      + `<a href="https://scholar.google.com/scholar?q=${enc((ti ? '"' + ti + '"' : q) + (sur ? ' ' + sur : ''))}" target="_blank" rel="noopener">Scholar</a>`
      + (/[ğışİĞŞ]/.test(q) ? ` · <a href="https://dergipark.org.tr/tr/search?q=${enc(q)}" target="_blank" rel="noopener">DergiPark</a>` : '');
    el.appendChild(s);
  });
  /* catalogue page preview (desktop): the Academy's PDF in a frame under the heading, created on demand, removed on close */
  document.addEventListener('click', e => {
    const b = e.target.closest('.pgv'); if (!b) return;
    const h = b.closest('h3'), open = b.getAttribute('aria-expanded') === 'true';
    h.nextElementSibling?.classList.contains('pgframe') && h.nextElementSibling.remove();
    b.setAttribute('aria-expanded', String(!open)); b.textContent = open ? b.dataset.open : b.dataset.close;
    if (open) return;
    const f = document.createElement('div'); f.className = 'pgframe';
    const src = b.dataset.src, tab = src.replace(/&view=FitH$/, '');
    f.innerHTML = `<div class="pgframe__bar"><span>turkicacademy.org</span><a class="ext" href="${tab}" target="_blank" rel="noopener">↗</a></div>`;
    const ifr = document.createElement('iframe'); ifr.src = src; ifr.title = h.textContent.trim(); ifr.setAttribute('loading', 'lazy');
    f.appendChild(ifr); h.after(f);
    f.addEventListener('keydown', ev => { if (ev.key === 'Escape') b.click(); });
  });
})();

// catalogue data sheets on English pages: machine English ⇄ the catalogue's Turkish
document.querySelectorAll('.mtw .mtb').forEach(b => {
  const off = b.textContent;
  b.addEventListener('click', () => {
    const on = b.closest('.mtw').classList.toggle('og-on');
    b.setAttribute('aria-pressed', on);
    b.textContent = on ? b.dataset.on : off;
  });
});

/* sources differ: place the one popup (HTML popover) next to the ≠ button that opened it */
(() => {
  const p = document.getElementById('wb-pop');
  if (!p) return;
  let last;
  document.addEventListener('click', e => { const b = e.target.closest('.wb-btn'); if (b) last = b; }, true);
  p.addEventListener('toggle', e => {
    if (e.newState !== 'open' || !last) return;
    const r = last.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
    let y = r.bottom + 6;
    if (y + h > innerHeight - 8) y = Math.max(8, r.top - h - 6);
    p.style.left = Math.min(Math.max(8, r.left - 8), innerWidth - w - 8) + 'px';
    p.style.top = y + 'px';
  });
})();
