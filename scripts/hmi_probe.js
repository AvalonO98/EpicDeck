(() => {
  const surf = document.querySelector('.ed-surface');
  if (!surf) return JSON.stringify({ err: 'no-surface' });
  const active = document.activeElement;
  const vw = window.innerWidth, vh = window.innerHeight;
  const BLUE = /74,\s*163,\s*255/;
  const R = (el) => { const r = el.getBoundingClientRect(); return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }; };
  const label = (el) => {
    let s = String(el.innerText || '').replace(/\s+/g, ' ').trim();
    if (!s) s = (el.getAttribute && el.getAttribute('role') ? el.getAttribute('role') : el.tagName.toLowerCase());
    return s.slice(0, 26);
  };
  const ringVisible = (el) => {
    const s = getComputedStyle(el);
    const outline = s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 1 && BLUE.test(s.outlineColor || '');
    const shadow = BLUE.test(s.boxShadow || '');
    const border = BLUE.test(s.borderTopColor || '');
    const bg = BLUE.test(s.backgroundColor || '');
    const transform = s.transform && s.transform !== 'none';
    return { outline, shadow, border, bg, transform, ok: outline || shadow || border || bg || transform };
  };
  const clippedBy = (el, ring) => {
    const r = el.getBoundingClientRect();
    // How far the ring is painted *outside* the border box: an outline sits
    // `offset` px out plus its own width; a spread box-shadow sits `spread` out;
    // a border/background/scale ring is inside the box (getBoundingClientRect
    // already includes the transform), so it needs no padding.
    const st = getComputedStyle(el);
    let pad = 0;
    if (ring && ring.outline) pad = (parseFloat(st.outlineWidth) || 0) + (parseFloat(st.outlineOffset) || 0);
    else if (ring && ring.shadow) {
      const m = /(?:^|\s)(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px\s+(-?[\d.]+)px/.exec(st.boxShadow || '');
      pad = m ? Math.max(0, parseFloat(m[4])) : 0;
    }
    const e = { l: r.left - pad, t: r.top - pad, r: r.right + pad, b: r.bottom + pad };
    let p = el.parentElement;
    while (p && p !== surf) {
      const s = getComputedStyle(p);
      const cx = /hidden|auto|scroll/.test(s.overflowX);
      const cy = /hidden|auto|scroll/.test(s.overflowY);
      if (cx || cy) {
        const pr = p.getBoundingClientRect();
        if (cx && (e.l < pr.left - 1 || e.r > pr.right + 1)) return 'x/' + String(p.className || p.tagName).slice(0, 22);
        if (cy && (e.t < pr.top - 1 || e.b > pr.bottom + 1)) return 'y/' + String(p.className || p.tagName).slice(0, 22);
      }
      p = p.parentElement;
    }
    return null;
  };
  const rings = [...surf.querySelectorAll('.ed-focus, .gpfocus')].map((el) => ({
    label: label(el), same: el === active, cls: String(el.className || '').slice(0, 46), rect: R(el),
    // A leftover class that paints nothing (Steam keeps `gpfocus` on a native
    // control after we moved away) is not a ring the user can see; count only
    // the ones that actually draw something.
    painted: ringVisible(el).ok,
  }));
  const paintedRings = rings.filter((r) => r.painted);
  const leaked = rings.filter((r) => !r.painted && !r.same).map((r) => r.label);
  const act = active && active !== document.body ? {
    label: label(active), tag: active.tagName, role: (active.getAttribute && active.getAttribute('role')) || '',
    cls: String(active.className || '').slice(0, 46),
    rect: R(active),
    inSurface: !!surf.contains(active),
    ring: ringVisible(active),
    clipped: clippedBy(active, ringVisible(active)),
    inView: (() => { const r = active.getBoundingClientRect(); return r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw; })(),
    leaf: (() => { try { return !active.querySelector('[tabindex]:not([tabindex="-1"]),button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href]'); } catch (e) { return true; } })(),
  } : null;
  return JSON.stringify({ active: act, ringCount: paintedRings.length, paintedRings, rings, leaked, vw, vh });
})()
