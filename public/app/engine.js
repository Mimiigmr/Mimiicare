/* Stick-figure exercise animator. Poses use contact points; elbows/knees are solved with 2-bone IK. */
(function (g) {
  const L = { torso: 80, ua: 44, fa: 42, th: 55, sh: 55, neck: 27 };
  const FLOOR = 300;
  const ACTIVE = {
    chest: ['torso', 'ua'], back: ['torso', 'ua'], shoulders: ['ua'], arms: ['ua', 'fa'],
    legs: ['th', 'sh'], core: ['torso'], cardio: ['torso', 'ua', 'fa', 'th', 'sh'],
  };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const ease = t => t * t * (3 - 2 * t);

  function ik(P, T, l1, l2, side) {
    const dx = T[0] - P[0], dy = T[1] - P[1];
    const d = Math.hypot(dx, dy) || 0.001;
    const maxd = l1 + l2 - 0.01, mind = Math.abs(l1 - l2) + 0.01;
    const dd = clamp(d, mind, maxd);
    const base = Math.atan2(dy, dx);
    const A = Math.acos(clamp((l1 * l1 + dd * dd - l2 * l2) / (2 * l1 * dd), -1, 1));
    const a = base + (side || 1) * A;
    const E = [P[0] + l1 * Math.cos(a), P[1] + l1 * Math.sin(a)];
    const W = d > maxd ? [P[0] + dx / d * maxd, P[1] + dy / d * maxd] : (d < mind ? [P[0] + dx / d * mind, P[1] + dy / d * mind] : T.slice());
    return [E, W];
  }

  function mix(a, b, t) {
    if (a == null) return b == null ? null : b;
    if (b == null) return a;
    if (Array.isArray(a)) return a.map((v, i) => lerp(v, b[i], t));
    if (typeof a === 'number') return lerp(a, b, t);
    return a;
  }

  /* normalise a frame to concrete numbers: hip, sh */
  function base(f) {
    const hip = f.hip.slice();
    let sh;
    if (f.sh) sh = f.sh.slice();
    else { const t = (f.t || 0) * Math.PI / 180; sh = [hip[0] + L.torso * Math.sin(t), hip[1] - L.torso * Math.cos(t)]; }
    return { hip, sh, hand: f.hand, hand2: f.hand2 || null, foot: f.foot, foot2: f.foot2 || null,
      hs: f.hs || 1, hs2: f.hs2 || f.hs || 1, fs: f.fs || -1, fs2: f.fs2 || f.fs || -1, hd: f.hd || 0, lab: f.lab };
  }

  function blend(a, b, t) {
    const o = {};
    ['hip', 'sh', 'hand', 'hand2', 'foot', 'foot2', 'hd'].forEach(k => { o[k] = mix(a[k], b[k], t); });
    ['hs', 'hs2', 'fs', 'fs2'].forEach(k => { o[k] = t < 0.5 ? a[k] : b[k]; });
    o.lab = t < 0.5 ? a.lab : b.lab;
    return o;
  }

  function solve(p) {
    const hip = p.hip;
    let dx = p.sh[0] - hip[0], dy = p.sh[1] - hip[1];
    const dl = Math.hypot(dx, dy) || 1;
    dx /= dl; dy /= dl;
    const sh = [hip[0] + dx * L.torso, hip[1] + dy * L.torso];
    const r = (p.hd || 0) * Math.PI / 180;
    const hx = dx * Math.cos(r) - dy * Math.sin(r), hy = dx * Math.sin(r) + dy * Math.cos(r);
    const head = [sh[0] + hx * L.neck, sh[1] + hy * L.neck];
    const arm = (T, side) => { const [E, W] = ik(sh, T, L.ua, L.fa, side); return { E, W }; };
    const leg = (T, side) => { const [K, A] = ik(hip, T, L.th, L.sh, side); const toe = A[1] > 270 ? [A[0] + 16, FLOOR] : [A[0] + 8, A[1] + 14]; return { K, A, toe }; };
    return {
      hip, sh, head,
      arm: arm(p.hand, p.hs), arm2: p.hand2 ? arm(p.hand2, p.hs2) : null,
      leg: leg(p.foot, p.fs), leg2: p.foot2 ? leg(p.foot2, p.fs2) : null,
    };
  }

  const NS = 'http://www.w3.org/2000/svg';
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const pt = a => a[0].toFixed(1) + ',' + a[1].toFixed(1);

  class Player {
    constructor(svg) {
      this.svg = svg; this.speed = 1; this.playing = true; this.t = 0; this.ex = null; this.hold = 0; this.onframe = null;
      svg.setAttribute('viewBox', '0 0 400 340');
      this._raf = null; this._last = 0;
      this._tick = this._tick.bind(this);
    }
    load(ex) {
      this.ex = ex;
      this.frames = ex.frames.map(base);
      const n = this.frames.length;
      const order = [];
      for (let i = 0; i < n; i++) order.push(i);
      if (ex.loop !== 'cycle') for (let i = n - 2; i >= 1; i--) order.push(i);
      this.order = order;
      this.active = new Set(ACTIVE[ex.group] || []);
      this.t = 0;
      this.build();
      this.draw();
      if (!this._raf) this._raf = requestAnimationFrame(this._tick);
    }
    /* time -> pose. each step lasts 'seg' ms; the first frame is held a moment */
    poseAt(t) {
      const n = this.order.length, seg = 850;
      const pos = (t / seg) % n;
      const i = Math.floor(pos), f = pos - i;
      const a = this.frames[this.order[i]], b = this.frames[this.order[(i + 1) % n]];
      const hold = 0.28;
      const k = f < hold ? 0 : ease((f - hold) / (1 - hold));
      this.cur = k < 0.5 ? this.order[i] : this.order[(i + 1) % n];
      return blend(a, b, k);
    }
    seek(frameIdx) {
      this.playing = false;
      const idx = this.order.indexOf(frameIdx);
      this.t = idx * 850;
      this._pose = base(this.ex.frames[frameIdx]);
      this.cur = frameIdx;
      this.draw(this._pose);
    }
    play() { this.playing = true; this._last = 0; }
    pause() { this.playing = false; }
    _tick(ts) {
      if (this.playing && this.ex) {
        if (this._last) this.t += (ts - this._last) * this.speed;
        this.draw();
      }
      this._last = ts;
      this._raf = requestAnimationFrame(this._tick);
    }
    destroy() { cancelAnimationFrame(this._raf); this._raf = null; }

    build() {
      const s = this.svg;
      s.innerHTML = '';
      const ex = this.ex, pr = ex.props || {};
      this.defs = el('defs', {}, s);
      el('rect', { x: 0, y: 0, width: 400, height: 340, class: 'f-bg' }, s);
      for (let x = 0; x <= 400; x += 40) el('line', { x1: x, y1: 0, x2: x, y2: 340, class: 'f-grid' }, s);
      for (let y = 20; y <= 340; y += 40) el('line', { x1: 0, y1: y, x2: 400, y2: y, class: 'f-grid' }, s);
      el('rect', { x: 0, y: FLOOR + 3, width: 400, height: 40, class: 'f-floor' }, s);
      el('line', { x1: 0, y1: FLOOR + 3, x2: 400, y2: FLOOR + 3, class: 'f-floorline' }, s);
      if (pr.bench) { const b = pr.bench; el('rect', { x: b[0], y: b[1], width: b[2], height: b[3], rx: 4, class: 'f-prop' }, s);
        [b[0] + 10, b[0] + b[2] - 10].forEach(x => el('line', { x1: x, y1: b[1] + b[3], x2: x, y2: FLOOR + 3, class: 'f-propline' }, s)); }
      if (pr.pullbar) { const x = pr.pullbar[0], y = pr.pullbar[1];
        el('line', { x1: x - 90, y1: y, x2: x - 90, y2: FLOOR + 3, class: 'f-propline' }, s);
        el('line', { x1: x + 90, y1: y, x2: x + 90, y2: FLOOR + 3, class: 'f-propline' }, s);
        el('line', { x1: x - 90, y1: y, x2: x + 90, y2: y, class: 'f-prop2' }, s); }
      this.cable = pr.cable ? el('line', { class: 'f-propline' }, s) : null;
      this.cableFrom = pr.cable;
      this.g = el('g', {}, s);
      this.parts = {};
      const mk = (name, cls, w) => { this.parts[name] = el('line', { class: cls, 'stroke-width': w, 'stroke-linecap': 'round' }, this.g); };
      // far limbs first (behind)
      ['arm2a', 'arm2b', 'leg2a', 'leg2b', 'foot2'].forEach(n => mk(n, 'f-far', 8));
      mk('leg2foot', 'f-far', 6);
      ['th', 'sh', 'foot', 'torso', 'ua', 'fa'].forEach(n => mk(n, 'f-seg', n === 'torso' ? 13 : n === 'foot' ? 7 : 9));
      this.parts.head = el('circle', { r: 13.5, class: 'f-head' }, this.g);
      this.parts.eye = el('circle', { r: 2, class: 'f-eye' }, this.g);
      this.joints = [];
      for (let i = 0; i < 6; i++) this.joints.push(el('circle', { r: 3.2, class: 'f-joint' }, this.g));
      this.w1 = pr.weights ? [el('g', {}, this.g), el('g', {}, this.g)] : null;
      if (this.w1) this.w1.forEach(gp => { el('line', { x1: -9, y1: 0, x2: 9, y2: 0, class: 'f-db' }, gp); el('circle', { cx: -9, cy: 0, r: 6.5, class: 'f-db2' }, gp); el('circle', { cx: 9, cy: 0, r: 6.5, class: 'f-db2' }, gp); });
    }

    draw(forcePose) {
      if (!this.ex) return;
      const P = forcePose || this.poseAt(this.t);
      const S = solve(P), pa = this.parts;
      const seg = (name, a, b, activeKey) => {
        const e = pa[name]; e.setAttribute('x1', a[0]); e.setAttribute('y1', a[1]); e.setAttribute('x2', b[0]); e.setAttribute('y2', b[1]);
        e.setAttribute('class', (activeKey && this.active.has(activeKey)) ? 'f-seg f-on' : (e.getAttribute('class').indexOf('f-far') >= 0 ? 'f-far' : 'f-seg'));
      };
      seg('torso', S.hip, S.sh, 'torso');
      seg('ua', S.sh, S.arm.E, 'ua'); seg('fa', S.arm.E, S.arm.W, 'fa');
      seg('th', S.hip, S.leg.K, 'th'); seg('sh', S.leg.K, S.leg.A, 'sh'); seg('foot', S.leg.A, S.leg.toe, null);
      const hide = n => { pa[n].setAttribute('x1', -50); pa[n].setAttribute('x2', -50); pa[n].setAttribute('y1', -50); pa[n].setAttribute('y2', -50); };
      if (S.arm2) { seg('arm2a', S.sh, S.arm2.E); seg('arm2b', S.arm2.E, S.arm2.W); } else { hide('arm2a'); hide('arm2b'); }
      if (S.leg2) { seg('leg2a', S.hip, S.leg2.K); seg('leg2b', S.leg2.K, S.leg2.A); seg('leg2foot', S.leg2.A, S.leg2.toe); } else { hide('leg2a'); hide('leg2b'); hide('leg2foot'); }
      hide('foot2');
      pa.head.setAttribute('cx', S.head[0]); pa.head.setAttribute('cy', S.head[1]);
      const hx = S.head[0] - S.sh[0], hy = S.head[1] - S.sh[1], hl = Math.hypot(hx, hy) || 1;
      // eye on the forward side of the head
      const fx = Math.abs(hx) > 4 ? Math.sign(hx) : 1;
      pa.eye.setAttribute('cx', S.head[0] + 5 * (Math.abs(hx / hl) > 0.7 ? Math.sign(hx) : 1)); pa.eye.setAttribute('cy', S.head[1] - 2);
      [S.sh, S.arm.E, S.arm.W, S.hip, S.leg.K, S.leg.A].forEach((p, i) => { this.joints[i].setAttribute('cx', p[0]); this.joints[i].setAttribute('cy', p[1]); });
      if (this.w1) {
        const hands = [S.arm.W].concat(S.arm2 ? [S.arm2.W] : []);
        this.w1.forEach((gp, i) => { const h = hands[i]; if (h) gp.setAttribute('transform', 'translate(' + h[0] + ',' + h[1] + ')'); else gp.setAttribute('transform', 'translate(-60,-60)'); });
      }
      if (this.cable) { this.cable.setAttribute('x1', this.cableFrom[0]); this.cable.setAttribute('y1', this.cableFrom[1]); this.cable.setAttribute('x2', S.arm.W[0]); this.cable.setAttribute('y2', S.arm.W[1]); }
      if (this.onframe) this.onframe(this.cur, P.lab);
    }
  }
  g.FitPlayer = Player;
  g.FitIK = { solve, base, blend, L };
})(window);
