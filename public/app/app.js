/* Mimii Fit - Telegram Mini App. Library (live animations) / Today / Me (progress) / Care. */
(function () {
  const tgw = window.Telegram && window.Telegram.WebApp;
  if (tgw) { try { tgw.ready(); tgw.expand(); tgw.setHeaderColor('#0c0e0b'); tgw.setBackgroundColor('#0c0e0b'); } catch (e) {} }
  const initData = (tgw && tgw.initData) || '';
  const Q = new URLSearchParams(location.search);
  const root = document.getElementById('root');
  let DATA = null, CARE = null, S = null, tab = Q.get('tab') || (Q.get('plan') ? 'today' : 'lib'), grp = 'all', players = [];

  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const $ = (sel, el) => (el || document).querySelector(sel);
  const hap = () => { try { tgw && tgw.HapticFeedback.impactOccurred('light'); } catch (e) {} };
  function toast(msg) { const t = document.createElement('div'); t.className = 'toast'; t.textContent = msg; document.body.appendChild(t); setTimeout(() => t.remove(), 1600); }
  function killPlayers() { players.forEach(p => p.destroy()); players = []; }

  async function api(body) {
    if (Q.get('demo')) return S;
    const r = await fetch('/api/app', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ initData }, body || {})) });
    if (!r.ok) throw new Error('auth');
    return r.json();
  }
  function demoState() {
    const w = []; let kg = 75.4;
    for (let i = 20; i >= 0; i -= 2) { const d = new Date(Date.now() - i * 86400000).toISOString().slice(0, 10); w.push([d, +(kg).toFixed(1)]); kg -= 0.35; }
    const hist = []; for (let i = 13; i >= 0; i--) hist.push({ d: new Date(Date.now() - i * 86400000).toISOString().slice(0, 10), score: [1, 3, 4, 2, 4, 3, 0, 4, 3, 4, 2, 3, 4, 3][13 - i], water: 2000, kcal: 1900, protein: 110, workouts: 1 });
    return { name: 'Bro', profile: { w: 68.5, goal: 65.5, h: 173, days: 4 }, plan: { kcal: 1900, protein: 120, water: 3000, goal: 65.5, eta: '2027-03-15', weeks: 16, bmi: 23 },
      today: { water: 1250, kcal: 980, protein: 62, meals: [], workouts: [], care: { 'skin.am.wash': true, 'skin.am.moist': true }, notes: [] }, weights: w, hist, photos: [], streak: 5,
      week: [{ wd: 0, name: 'Push', ex: ['bench_press', 'incline_pushup', 'shoulder_press', 'front_raise', 'tricep_dips'] }, { wd: 1, name: 'Pull', ex: ['lat_pulldown', 'db_row', 'pullup', 'bicep_curl', 'superman'] }, { wd: 3, name: 'Legs + Glutes', ex: ['squat', 'lunge', 'deadlift', 'glute_bridge', 'calf_raise'] }, { wd: 4, name: 'Core + Cardio', ex: ['plank', 'crunch', 'leg_raise', 'mountain_climber', 'burpee', 'high_knees'] }],
      today_idx: 0, trend: -0.55,
      products: [{ id: 1, name: 'Cetaphil Gentle Cleanser', kind: 'cleanser', when: 'both', how: 'Geele chehre pe lagao, 30 sec massage', used_today: true }, { id: 2, name: 'Minimalist 10% Niacinamide', kind: 'serum', when: 'pm', how: '2-3 boond, saaf chehre pe', used_today: false }, { id: 3, name: 'Dove Shampoo', kind: 'shampoo', when: 'wash', how: 'Scalp pe massage', used_today: false }],
      routine: { am: [{ product: 'Cetaphil Gentle Cleanser' }, { product: 'Moisturizer' }], pm: [{ product: 'Cetaphil Gentle Cleanser' }, { product: 'Minimalist 10% Niacinamide' }], hair: [{ product: 'Dove Shampoo' }], weekly: [{ day: 'Sun', what: 'hair oil', product: '' }], warnings: ['Niacinamide naya hai: hafte mein 3 baar se shuru'] },
      measures: [['2026-11-01', 'waist', 88], ['2026-11-24', 'waist', 85.5]],
      facts: [{ id: 1, x: 'Dahi se allergy hai' }, { id: 2, x: 'Subah 6 baje gym jaata hai' }],
      full_profile: { name: 'Bro', age: 19, h: 173, w: 68.5, goal: 65.5, days: 4, diet: 'veg+egg', skin: 'oily', hair: 'straight', allergy: '' } };
  }

  /* ------------------------------------------------------------ LIBRARY */
  function exCard(e) {
    return '<button class="card ex" data-ex="' + e.id + '"><svg class="mini" data-id="' + e.id + '"></svg><div><div class="n">' + esc(e.name) + '</div><div class="m">' + esc(e.sr) + '</div></div></button>';
  }
  function mountMinis() {
    root.querySelectorAll('svg.mini').forEach(svg => {
      const e = DATA.exercises.find(x => x.id === svg.dataset.id);
      const p = new FitPlayer(svg); p.load(e); p.seek(Math.min(1, e.frames.length - 1)); p.destroy();
    });
  }
  function renderLib() {
    killPlayers();
    const list = DATA.exercises.filter(e => grp === 'all' || e.group === grp);
    root.innerHTML = '<div class="top"><h1>Mimii <span>Fit</span></h1><div class="sub">' + DATA.exercises.length + ' exercises</div></div>' +
      '<div class="chips">' + ['all'].concat(DATA.groups.map(g => g.id)).map(id => {
        const g = DATA.groups.find(x => x.id === id);
        return '<button class="chip ' + (grp === id ? 'on' : '') + '" data-g="' + id + '">' + (g ? g.emoji + ' ' + esc(g.name) : 'All') + '</button>';
      }).join('') + '</div><div class="grid">' + list.map(exCard).join('') + '</div>';
    root.querySelectorAll('[data-g]').forEach(b => b.onclick = () => { grp = b.dataset.g; hap(); renderLib(); });
    root.querySelectorAll('[data-ex]').forEach(b => b.onclick = () => { hap(); openEx(b.dataset.ex); });
    mountMinis();
  }

  function openEx(id, from) {
    killPlayers();
    const e = DATA.exercises.find(x => x.id === id);
    if (!e) return renderLib();
    const grpInfo = DATA.groups.find(g => g.id === e.group);
    root.innerHTML = '<button class="back" id="bk">← Back</button>' +
      '<div class="card player"><svg id="stage"></svg><div class="ctrl"><button class="btn pri" id="pp">⏸ Pause</button>' +
      '<button class="btn sm" data-sp="0.5">0.5x</button><button class="btn sm" data-sp="1">1x</button><button class="btn sm" data-sp="1.6">1.6x</button><span class="cap" id="cap"></span></div>' +
      '<div class="ctrl" id="frames" style="padding-top:0"></div></div>' +
      '<div class="sec"><h1 style="font-size:24px">' + esc(e.name) + '</h1><div style="margin-top:6px"><span class="pill hot">' + esc(grpInfo.name) + '</span><span class="pill">' + esc(e.equip) + '</span><span class="pill">' + esc(e.level) + '</span></div>' +
      '<div class="sub" style="margin-top:8px">🎯 ' + esc(e.muscles) + '</div><div style="margin-top:4px;font-weight:700">📌 ' + esc(e.sr) + '</div></div>' +
      '<div class="sec"><h3>Kaise karein</h3><ol class="steps">' + e.steps.map(s => '<li>' + esc(s) + '</li>').join('') + '</ol></div>' +
      '<div class="sec"><h3>Tips</h3>' + e.tips.map(s => '<div class="tip">💡 ' + esc(s) + '</div>').join('') + '<h3 style="margin-top:12px">Galtiyan</h3>' + e.mistakes.map(s => '<div class="tip bad">🚫 ' + esc(s) + '</div>').join('') + '</div>' +
      '<div class="sec card"><h3>Set tracker</h3><div class="row sp"><button class="btn" id="rm">−</button><div class="big-num" id="rc">0</div><button class="btn pri" id="rp">+ rep</button></div>' +
      '<div class="tool"><button class="btn sm" data-rest="60">⏱ Rest 60s</button><button class="btn sm" data-rest="90">⏱ 90s</button><button class="btn sm" id="rt" style="display:none"></button></div>' +
      (e.hold ? '<div class="tool"><button class="btn sm" data-hold="30">⏲ Hold 30s</button><button class="btn sm" data-hold="45">45s</button><button class="btn sm" data-hold="60">60s</button></div>' : '') + '</div>' +
      '<div class="tool" style="margin-top:12px"><button class="btn pri" id="done">✅ Maine kiya</button></div>';
    const p = new FitPlayer($('#stage')); players.push(p); p.load(e);
    const cap = $('#cap'), fr = $('#frames');
    p.onframe = (i, lab) => { cap.textContent = lab || ''; };
    fr.innerHTML = e.frames.map((f, i) => '<button class="btn sm" data-f="' + i + '">' + (i + 1) + '. ' + esc(f.lab || 'Pose') + '</button>').join('');
    fr.querySelectorAll('[data-f]').forEach(b => b.onclick = () => { p.seek(+b.dataset.f); $('#pp').textContent = '▶ Play'; hap(); });
    $('#pp').onclick = () => { if (p.playing) { p.pause(); $('#pp').textContent = '▶ Play'; } else { p.play(); $('#pp').textContent = '⏸ Pause'; } hap(); };
    root.querySelectorAll('[data-sp]').forEach(b => b.onclick = () => { p.speed = +b.dataset.sp; hap(); });
    let reps = 0; const rc = $('#rc');
    $('#rp').onclick = () => { reps++; rc.textContent = reps; hap(); };
    $('#rm').onclick = () => { reps = Math.max(0, reps - 1); rc.textContent = reps; };
    let tm = null; const rt = $('#rt');
    function countdown(sec, label) {
      clearInterval(tm); rt.style.display = ''; let n = sec; rt.textContent = label + ' ' + n + 's';
      tm = setInterval(() => { n--; rt.textContent = label + ' ' + n + 's'; if (n <= 0) { clearInterval(tm); rt.textContent = '✅ Time!'; try { tgw && tgw.HapticFeedback.notificationOccurred('success'); } catch (er) {} } }, 1000);
    }
    root.querySelectorAll('[data-rest]').forEach(b => b.onclick = () => countdown(+b.dataset.rest, '⏱'));
    root.querySelectorAll('[data-hold]').forEach(b => b.onclick = () => countdown(+b.dataset.hold, '⏲'));
    $('#bk').onclick = () => { clearInterval(tm); killPlayers(); (from === 'today' ? renderToday : renderLib)(); window.scrollTo(0, 0); };
    $('#done').onclick = async () => {
      try { S = await api({ action: 'ex_done', name: e.name }); toast('Logged ✅'); hap(); } catch (er) { toast('Telegram se khol'); }
    };
    window.scrollTo(0, 0);
  }

  /* ------------------------------------------------------------ TODAY */
  const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  function renderToday() {
    killPlayers();
    const st = Q.get('demo') ? demoState() : S;
    if (!st || st.needs_setup || !st.week) {
      root.innerHTML = '<div class="top"><h1>Aaj ka <span>kaam</span></h1></div><div class="note">' + (st && st.needs_setup ? 'Pehle bot mein /start karke plan bana le, phir yahan aaj ka workout dikhega.' : 'Ye tab Telegram bot ke andar se khulna chahiye.') + '</div>';
      return;
    }
    const week = st.week;
    const ti = st.today_idx;
    let html = '<div class="top"><h1>Aaj ka <span>kaam</span></h1><div class="sub">' + (ti == null ? 'Rest day' : esc(week[ti].name)) + '</div></div>';
    html += '<div class="chips">' + week.map((w, i) => '<span class="chip ' + (i === ti ? 'on' : '') + '">' + WD[w.wd] + ' · ' + esc(w.name.split(' ')[0]) + '</span>').join('') + '</div>';
    if (ti == null) {
      html += '<div class="card hero"><div class="big">Rest <span>day</span></div><p class="sub">Bethna nahi. 8-10k steps + 5 min stretching + paani.</p></div>';
    } else {
      html += '<div class="grid">' + week[ti].ex.map(id => DATA.exercises.find(e => e.id === id)).filter(Boolean).map(exCard).join('') + '</div>';
      html += '<div class="tool"><button class="btn pri" id="alld">✅ Pura workout ho gaya</button></div>';
    }
    root.innerHTML = html;
    root.querySelectorAll('[data-ex]').forEach(b => b.onclick = () => { hap(); openEx(b.dataset.ex, 'today'); });
    const a = $('#alld'); if (a) a.onclick = async () => { try { S = await api({ action: 'workout', name: week[ti].name }); toast('Logged ✅'); hap(); } catch (e) { toast('Telegram se khol'); } };
    mountMinis();
  }

  /* ------------------------------------------------------------ ME */
  function meter(label, v, t, cls, unit) {
    const pct = Math.min(100, Math.round(v / (t || 1) * 100));
    return '<div class="card stat"><div class="sub">' + label + '</div><div class="v">' + v + '<small> / ' + t + ' ' + unit + '</small></div><div class="meter ' + cls + '"><i style="width:' + pct + '%"></i></div></div>';
  }
  function weightChart(ws, goal) {
    if (ws.length < 2) return '<div class="note">2+ weigh-ins ke baad chart dikhega.</div>';
    const W = 340, H = 150, pad = 28;
    const vals = ws.map(x => x[1]).concat(goal ? [goal] : []);
    const lo = Math.min.apply(null, vals) - 1, hi = Math.max.apply(null, vals) + 1;
    const x = i => pad + i * (W - pad - 8) / (ws.length - 1), y = v => 10 + (hi - v) / (hi - lo) * (H - 30);
    const path = ws.map((p, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' ');
    let s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '">';
    [lo + 1, (lo + hi) / 2, hi - 1].forEach(v => { s += '<line x1="' + pad + '" x2="' + (W - 8) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="#2a3023"/><text x="0" y="' + (y(v) + 4) + '">' + (hi - lo < 6 ? v.toFixed(1) : v.toFixed(0)) + '</text>'; });
    if (goal) s += '<line x1="' + pad + '" x2="' + (W - 8) + '" y1="' + y(goal) + '" y2="' + y(goal) + '" stroke="#ff6a45" stroke-dasharray="5 4"/><text x="' + (W - 60) + '" y="' + (y(goal) - 4) + '" style="fill:#ff6a45">goal ' + goal + '</text>';
    s += '<path d="' + path + '" fill="none" stroke="#c8ff3a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>';
    ws.forEach((p, i) => { s += '<circle cx="' + x(i) + '" cy="' + y(p[1]) + '" r="3.5" fill="#c8ff3a"/>'; });
    s += '<text x="' + pad + '" y="' + (H - 4) + '">' + ws[0][0].slice(5) + '</text><text x="' + (W - 40) + '" y="' + (H - 4) + '">' + ws[ws.length - 1][0].slice(5) + '</text></svg>';
    return s;
  }
  function histBars(h) {
    if (!h.length) return '';
    return '<div class="row" style="align-items:flex-end;height:70px;gap:4px">' + h.map(d => '<div title="' + d.d + '" style="flex:1;border-radius:5px;background:' + (d.score >= 3 ? '#c8ff3a' : d.score >= 2 ? '#7a9a2a' : '#2a3023') + ';height:' + (8 + d.score * 15) + 'px"></div>').join('') + '</div><div class="sub" style="margin-top:4px">Pichle 14 din - ऊँचा bar = zyada logs</div>';
  }
  function photoSrc(i) { return '/api/photo?i=' + i + '&initData=' + encodeURIComponent(initData); }

  function renderMe() {
    killPlayers();
    if (!initData && !Q.get('demo')) { root.innerHTML = '<div class="top"><h1>Mera <span>progress</span></h1></div><div class="note">Ye page Telegram bot ke andar se khulna chahiye. Bot mein 📈 Progress daba.</div>'; return; }
    if (S && S.needs_setup) { root.innerHTML = '<div class="note">Pehle bot mein /start karke plan bana le.</div>'; return; }
    const st = S, p = st.plan, t = st.today, w = st.profile.w;
    const toGo = (p.mode === 'maintain' ? 0 : Math.abs(w - p.goal)).toFixed(1);
    let html = '<div class="top"><h1>Yo <span>' + esc(st.name) + '</span></h1><div class="sub">🔥 ' + st.streak + ' din streak</div></div>';
    html += '<div class="card hero"><div class="sub">Abhi</div><div class="big">' + w + ' <span>kg</span></div><div class="sub">Goal ' + p.goal + ' kg · ' + toGo + ' kg baaki · ETA ' + esc(p.eta || '-') + (st.trend != null ? ' · trend ' + (st.trend > 0 ? '+' : '') + st.trend + ' kg/week' : '') + '</div></div>';
    html += '<div class="grid sec">' + meter('💧 Paani', t.water, p.water, 'w', 'ml') + meter('🔥 Calories', t.kcal, p.kcal, 'k', 'kcal') + meter('🥚 Protein', t.protein, p.protein, 'p', 'g') +
      '<div class="card stat"><div class="sub">Quick add</div><div class="row"><button class="btn sm" data-w="250">+250</button><button class="btn sm" data-w="500">+500</button></div></div></div>';
    html += '<div class="sec card"><h3>Weight</h3>' + weightChart(st.weights, p.goal) + '<div class="tool"><input id="kg" type="number" step="0.1" inputmode="decimal" placeholder="aaj ka weight" style="flex:1;min-width:0;background:var(--surface2);border:1px solid var(--line);border-radius:12px;padding:10px;color:var(--text);font-size:16px"><button class="btn pri" id="kgb">Log</button></div></div>';
    html += '<div class="sec card"><h3>Consistency</h3>' + histBars(st.hist) + '</div>';
    const ph = st.photos;
    html += '<div class="sec card"><h3>Photos (' + ph.length + ')</h3>';
    if (ph.length >= 2) {
      const kind = ph[ph.length - 1].kind; const same = ph.filter(x => x.kind === kind);
      if (same.length >= 2) {
        const a = same[0], b = same[same.length - 1];
        html += '<div class="ba" id="ba"><img src="' + photoSrc(b.i) + '" alt="latest"><img class="top-img" id="bimg" src="' + photoSrc(a.i) + '" alt="first"><div class="bar" id="bbar"></div><span class="tag" style="left:8px">' + a.date.slice(5) + (a.w ? ' · ' + a.w + 'kg' : '') + '</span><span class="tag" style="right:8px">' + b.date.slice(5) + (b.w ? ' · ' + b.w + 'kg' : '') + '</span></div><div class="sub" style="margin-top:6px">Slider hila ke pehli vs latest (' + kind + ') compare kar.</div>';
      }
    }
    if (ph.length) html += '<div class="photos" style="margin-top:8px">' + ph.slice(-9).reverse().map(x => '<img loading="lazy" src="' + photoSrc(x.i) + '" alt="' + esc(x.kind) + '" title="' + esc(x.note) + '">').join('') + '</div>';
    else html += '<div class="note">Bot ko photo bhej (caption: front/side/back). Yahan compare slider aayega.</div>';
    html += '</div>';
    // measurements
    const lastM = {}; (st.measures || []).forEach(m => { lastM[m[1]] = m; });
    html += '<div class="sec card"><h3>📏 Naap (cm)</h3>' + (Object.keys(lastM).length ? Object.keys(lastM).map(k => '<div class="row sp"><span>' + esc(k) + '</span><b>' + lastM[k][2] + '</b></div>').join('') : '<div class="note">Abhi koi naap nahi.</div>') +
      '<div class="tool"><select id="mpart" class="inp"><option>waist</option><option>chest</option><option>arm</option><option>hip</option><option>thigh</option><option>neck</option><option>shoulder</option></select><input id="mcm" class="inp" type="number" step="0.1" inputmode="decimal" placeholder="cm"><button class="btn pri" id="mb">Log</button></div></div>';
    // profile edit (starts empty, user fills / edits anything any time)
    const fp = st.full_profile || {};
    const sel = (id, opts, v) => '<select id="pf_' + id + '" class="inp"><option value="">—</option>' + opts.map(o => '<option ' + (String(v) === o ? 'selected' : '') + '>' + o + '</option>').join('') + '</select>';
    const inp = (id, v, type) => '<input id="pf_' + id + '" class="inp" type="' + (type || 'text') + '" value="' + esc(v == null ? '' : v) + '">';
    html += '<div class="sec card"><h3>✏ Profile edit</h3><div class="form">' +
      '<label>Naam' + inp('name', fp.name) + '</label><label>Umar' + inp('age', fp.age, 'number') + '</label>' +
      '<label>Height (cm)' + inp('h', fp.h, 'number') + '</label><label>Weight (kg)' + inp('w', fp.w, 'number') + '</label>' +
      '<label>Goal (kg)' + inp('goal', fp.goal, 'number') + '</label><label>Gym days' + sel('days', ['3', '4', '5'], fp.days) + '</label>' +
      '<label>Diet' + sel('diet', ['veg', 'veg+egg', 'non-veg'], fp.diet) + '</label><label>Skin' + sel('skin', ['oily', 'dry', 'combination', 'sensitive', 'normal'], fp.skin) + '</label>' +
      '<label>Hair' + inp('hair', fp.hair) + '</label><label>Allergy / avoid' + inp('allergy', fp.allergy) + '</label></div>' +
      '<div class="tool"><button class="btn pri" id="pfs">Save</button></div></div>';
    // memory
    html += '<div class="sec card"><h3>🧠 Mimii ko yaad hai (' + (st.facts || []).length + ')</h3>' +
      ((st.facts || []).length ? (st.facts || []).slice().reverse().map(f => '<div class="row sp todo" style="margin:4px 0"><span>' + esc(f.x) + '</span><button class="btn sm" data-fg="' + f.id + '">✕</button></div>').join('') : '<div class="note">Bot se baat kar, jo zaroori hoga main yaad rakhungi.</div>') + '</div>';
    root.innerHTML = html;
    $('#mb').onclick = async () => { const v = parseFloat($('#mcm').value); if (!(v >= 15 && v <= 200)) return toast('Sahi cm bhej'); try { S = await api({ action: 'measure', part: $('#mpart').value, cm: v }); toast('Saved 📏'); renderMe(); } catch (e) { toast('Error'); } };
    $('#pfs').onclick = async () => {
      const fields = ['name', 'age', 'h', 'w', 'goal', 'days', 'diet', 'skin', 'hair', 'allergy']; let msg = 'Saved ✅', bad = false;
      for (const f of fields) {
        const v = $('#pf_' + f).value.trim(); const old = fp[f] == null ? '' : String(fp[f]);
        if (v === old || (v === '' && f !== 'allergy')) continue;
        try { const r = await api({ action: 'profile', field: f, value: v || '-' }); S = r; if (r.ok === false) { msg = r.msg; bad = true; break; } } catch (e) { msg = 'Error'; bad = true; break; }
      }
      toast(msg); if (!bad) renderMe();
    };
    root.querySelectorAll('[data-fg]').forEach(b => b.onclick = async () => { try { S = await api({ action: 'forget', id: +b.dataset.fg }); hap(); renderMe(); } catch (e) { toast('Error'); } });
    root.querySelectorAll('[data-w]').forEach(b => b.onclick = async () => { try { S = await api({ action: 'water', ml: +b.dataset.w }); hap(); renderMe(); } catch (e) { toast('Error'); } });
    $('#kgb').onclick = async () => { const v = parseFloat($('#kg').value); if (!(v >= 35 && v <= 200)) return toast('Sahi weight bhej'); try { S = await api({ action: 'weight', kg: v }); toast('Saved ⚖'); renderMe(); } catch (e) { toast('Error'); } };
    const ba = $('#ba');
    if (ba) {
      const set = x => { const r = ba.getBoundingClientRect(); const pc = Math.max(0, Math.min(100, (x - r.left) / r.width * 100)); $('#bimg').style.clipPath = 'inset(0 ' + (100 - pc) + '% 0 0)'; $('#bbar').style.left = pc + '%'; };
      ba.addEventListener('pointerdown', e => { ba.setPointerCapture(e.pointerId); set(e.clientX); ba.onpointermove = ev => set(ev.clientX); });
      ba.addEventListener('pointerup', () => { ba.onpointermove = null; });
    }
  }

  /* ------------------------------------------------------------ CARE */
  function renderCare() {
    killPlayers();
    const t = (S && S.today && S.today.care) || {};
    let html = '<div class="top"><h1>Full body <span>care</span></h1><div class="sub">tap = tick</div></div>';
    const st = S && !S.needs_setup ? S : null;
    if (st) {
      const ps = st.products || [];
      html += '<div class="sec"><h3>🧪 Mera shelf (' + ps.length + ')</h3>';
      if (!ps.length) html += '<div class="note">Bot mein 🧪 Products daba ke naam likh ya photo bhej. Jo bhi hai: face, hair, body.</div>';
      ps.forEach(p => { html += '<button class="todo ' + (p.used_today ? 'on' : '') + '" data-pid="' + p.id + '"><span class="bx">' + (p.used_today ? '✓' : '') + '</span><span style="flex:1"><b>' + esc(p.name) + '</b><br><span class="sub">' + esc(p.kind) + ' · ' + esc(p.when) + (p.how ? ' · ' + esc(p.how) : '') + '</span></span></button>'; });
      const r = st.routine;
      if (r) {
        const seq = k => (r[k] || []).map(x => esc(x.product || x.step)).join(' → ');
        html += '<div class="card" style="margin-top:8px"><h3>🧠 Tere products se routine</h3>' + (r.am && r.am.length ? '<div>🌅 ' + seq('am') + '</div>' : '') + (r.pm && r.pm.length ? '<div style="margin-top:4px">🌙 ' + seq('pm') + '</div>' : '') +
          (r.hair && r.hair.length ? '<div style="margin-top:4px">💇 ' + seq('hair') + '</div>' : '') + (r.body && r.body.length ? '<div style="margin-top:4px">🦶 ' + seq('body') + '</div>' : '') +
          (r.weekly || []).map(x => '<div class="sub" style="margin-top:4px">📅 ' + esc(x.day) + ': ' + esc(x.what) + ' ' + esc(x.product || '') + '</div>').join('') +
          (r.warnings || []).map(w => '<div class="tip bad">⚠ ' + esc(w) + '</div>').join('') + '</div>';
      }
      html += '</div>';
    }
    Object.keys(CARE).forEach(cat => {
      const c = CARE[cat];
      html += '<div class="sec"><h3>' + esc(c.title) + '</h3>';
      Object.keys(c.slots).forEach(slot => {
        const sl = c.slots[slot];
        html += '<div class="sub" style="margin:8px 0 2px">' + esc(sl.label) + '</div>';
        sl.items.forEach(it => { const k = cat + '.' + slot + '.' + it.key; html += '<button class="todo ' + (t[k] ? 'on' : '') + '" data-k="' + k + '"><span class="bx">' + (t[k] ? '✓' : '') + '</span>' + esc(it.name) + '</button>'; });
      });
      html += '<div class="tip">💡 ' + esc(c.tips[0]) + '</div></div>';
    });
    root.innerHTML = html;
    root.querySelectorAll('[data-pid]').forEach(b => b.onclick = async () => { hap(); try { S = await api({ action: 'prod_use', id: +b.dataset.pid }); renderCare(); } catch (e) { toast('Error'); } });
    root.querySelectorAll('[data-k]').forEach(b => b.onclick = async () => {
      const k = b.dataset.k; hap();
      if (!S || S.needs_setup) { toast('Telegram se khol'); return; }
      S.today.care[k] = !S.today.care[k]; if (!S.today.care[k]) delete S.today.care[k]; renderCare();
      try { S = await api({ action: 'care', key: k }); } catch (e) { toast('Error'); }
    });
  }

  /* ------------------------------------------------------------ boot */
  function show(t) {
    tab = t; killPlayers();
    document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
    ({ lib: renderLib, today: renderToday, me: renderMe, care: renderCare })[t]();
    window.scrollTo(0, 0);
  }
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => { hap(); show(b.dataset.t); });

  async function boot() {
    try {
      const [d, c] = await Promise.all([fetch('exercises.json').then(r => r.json()), fetch('care.json').then(r => r.json())]);
      DATA = d; CARE = c;
    } catch (e) { root.innerHTML = '<div class="note">Load nahi hua. Refresh kar.</div>'; return; }
    if (Q.get('demo')) S = demoState();
    else if (initData) { try { S = await api({}); } catch (e) { S = null; } }
    const ex = Q.get('ex');
    show(tab);
    if (ex) openEx(ex);
  }
  boot();
})();
