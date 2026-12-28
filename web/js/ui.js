// The operator dashboard.
import { C } from './textures.js';
import { Mic } from './mic.js';
import { Voice } from './voice.js';
const $ = (s, r = document) => r.querySelector(s), esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const nice = (s) => { const t = String(s).replace(/_/g, ' '); return t[0].toUpperCase() + t.slice(1); };
const TROUBLE = [['wifi', 'Cut the Wi-Fi (5 s)'], ['battery', 'Low battery'], ['child', 'Child runs across'], ['push', 'Push the robot'], ['hand', 'Someone raises a hand'], ['block', 'Block the corridor', 1], ['low_box', 'Low box', 1], ['glass', 'Glass door', 1], ['wet', 'Wet patch', 1], ['sensor', 'LiDAR fault', 1], ['low_sensor', 'Low sensor fault', 1], ['estop', 'Red button', 1], ['bag', 'Forgotten suitcase', 1], ['voice', 'Someone calls out'], ['queue', 'Food court queue', 1], ['exit', 'Block an exit', 1]];

export class UI {
  constructor(app) {
    this.app = app; this.sel = 0; this.pin = sessionStorage.pin ?? ''; this.local = true; this.on = {}; this.spoken = '';
    this.prefs = { quality: 'high', voice: true, ...JSON.parse(localStorage.unison ?? '{}') }; const q = new URLSearchParams(location.search).get('q'); if (['low', 'medium', 'high', 'ultra'].includes(q)) this.prefs.quality = q;
    document.addEventListener('click', (e) => { const b = e.target.closest('[data-do]'); if (b) this.act(b.dataset.do, b); });
    document.querySelectorAll('.tabs button').forEach((b) => b.addEventListener('click', () => this.tab(b.dataset.tab)));
    $('#quality').value = this.prefs.quality; $('#quality').onchange = (e) => { this.prefs.quality = e.target.value; this.store(); app.shadows(); };
    $('#ask').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#q').value.trim(); if (t) { app.send('ask', { text: t, robot: this.sel }); this.say('you', t); $('#q').value = ''; } });
    $('#findform').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#thing').value.trim(); if (t) app.send('find', { thing: t }); });
    this.voice = new Voice((m, bad) => this.toast(m, bad)); this.voice.on = this.prefs.voice; this.mic = new Mic((m) => this.toast(m, true)); this.mic.deaf = () => this.voice.busy; const talk = $('#talk'), up = async () => { if (!talk.classList.contains('on')) return; talk.classList.remove('on'); this.heard(await this.mic.stop()); };
    talk.addEventListener('pointerdown', async () => { this.voice.stop(); if (await this.mic.start()) talk.classList.add('on'); }); for (const k of ['pointerup', 'pointerleave']) talk.addEventListener(k, up);
    $('#spellform').addEventListener('submit', (e) => { e.preventDefault(); app.send('spell', { text: $('#word').value }); });
    $('#sayform').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#saytext').value.trim(), m = +$('#saywhen').value; if (!t) return; if (m) { setTimeout(() => app.send('announce', { text: t }), m * 1000); this.toast(`Will be announced in ${m} s`); } else app.send('announce', { text: t }); });
    const bind = (id, cmd, key, f = Number) => { $(id).addEventListener('change', (e) => app.send(cmd, { [key]: f(e.target.value) })); };
    bind('#people', 'people', 'n'); bind('#speed', 'speed', 'x'); bind('#rate', 'clock_rate', 'x'); bind('#ff', 'battery_ff', 'x'); bind('#light', 'daylight', 'mode', String); bind('#role', 'role', 'role', String); bind('#nrobots', 'setup', 'robots'); bind('#hall', 'setup', 'site', String); bind('#hour', 'clock', 'hour');
    $('#map').addEventListener('click', (e) => { const r = e.target.getBoundingClientRect(), [W, D] = app.site.size; app.send('goto', { robot: this.sel, x: (e.clientX - r.left) / r.width * W, y: (1 - (e.clientY - r.top) / r.height) * D }); });
    addEventListener('keydown', (e) => { if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return; const d = { ArrowUp: [.4, 0], ArrowDown: [-.12, 0], ArrowLeft: [0, 1], ArrowRight: [0, -1] }[e.key]; if (d) { e.preventDefault(); this.drive = d; } if (e.key === ' ') { e.preventDefault(); this.act('stopall'); } });
    addEventListener('keyup', () => { this.drive = null; }); setInterval(() => this.drive && app.send('drive', { robot: this.sel, v: this.drive[0], w: this.drive[1] }), 80);
    $('#trouble').innerHTML = TROUBLE.map(([k, t, s]) => `<button data-do="trouble" data-k="${k}" ${s ? 'data-s="1"' : ''}>${t}</button>`).join('');
    fetch('/results.json').then((r) => r.json()).then((r) => this.results(r)).catch(() => {});
  }
  store() { localStorage.unison = JSON.stringify(this.prefs); }
  tab(t) { document.querySelectorAll('.tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === t)); document.querySelectorAll('.pane').forEach((p) => { p.hidden = p.id !== 'tab-' + t; }); }
  act(k, b) {
    const s = this.app.send, d = b?.dataset ?? {}, stop = $('#stop')?.value, start = $('#start')?.value, i = this.app.info;
    if (d.cam) { this.app.cam.mode = d.cam; if (d.cam === 'free') this.app.home(); document.querySelectorAll('[data-cam]').forEach((q) => q.classList.toggle('on', q === b)); return; }
    if (d.over) { const o = this.app.over(); o.on[d.over] = !o.on[d.over]; b.classList.toggle('on', o.on[d.over]); this.prefs.over = { ...o.on }; this.store(); return; }
    ({
      stopall: () => { s('stop'); this.toast('All robots stop'); }, release: () => s('release', d.r ? { robot: +d.r } : {}), emergency: () => s('emergency', { on: !i?.emergency }), stop1: () => s(i.robots[+d.r].latched ? 'release' : 'stop', { robot: +d.r }),
      pick: () => { this.sel = +d.r; this.app.cam.robot = this.sel; this.update(i); }, guide: () => s('guest', { stop, start }), tour: () => s('guest', { tour: 1, start: 'welcome' }), deliver: () => s('deliver', { stop }), rounds: () => { s('daylight', { mode: 'night' }); s('rounds'); }, survey: () => s('survey', { kind: $('#kind').value }), billboard: () => s('billboard'),
      listen: () => this.listen(b), autopilot: () => s('autopilot', { on: !i.autopilot }), charge: () => s('charge'), lost: () => s('lost'), qr: () => s('qr', { robot: this.sel }), rate: () => s('rate', { robot: this.rater, happy: !!d.h }), report: () => open('/report'), charge1: () => s('charge', { robot: this.sel }), wave: () => s('wave', { robot: this.sel }), host: () => s('host', { stop }), queue: () => s('queue'), cancel: () => s('cancel', { robot: this.sel }), module: () => s('module', { robot: this.sel, kind: $('#module').value }),
      trouble: () => { let on = true; if (d.s) { on = !this.on[d.k]; this.on[d.k] = on; b.classList.toggle('on', on); } s('trouble', { kind: d.k, robot: this.sel, on }); }, unknown: () => s('unknown', { robot: this.sel, on: !i.robots[this.sel].own }), quiet: () => s('quiet', { on: !i.quiet }), auto: () => s('auto', { on: !i.auto }), pause: () => s('pause', { on: !i.paused }),
      day: () => { s('day', { action: 'start' }); this.cinema(); }, daypause: () => s('day', { action: i.day?.paused ? 'go' : 'pause' }), daystop: () => s('day', { action: 'stop' }), policy: () => s('policy', { name: d.k, on: !b.classList.contains('on') }), photo: () => this.app.photo(), record: () => { const on = this.app.record(); b.classList.toggle('on', on); b.textContent = on ? 'Stop video' : 'Video'; },
      sound: () => { this.prefs.voice = this.voice.on = !this.prefs.voice; this.store(); b.classList.toggle('on', this.prefs.voice); if (!this.voice.on) this.voice.stop(); }, panel: () => document.body.classList.toggle('nopanel'), pin: () => { this.pin = prompt('PIN for controls') ?? ''; sessionStorage.pin = this.pin; },
    }[k] ?? (() => {}))();
  }
  cinema() { this.app.cam.mode = 'cinema'; document.querySelectorAll('[data-cam]').forEach((q) => q.classList.toggle('on', q.dataset.cam === 'cinema')); }
  hello(local) { this.local = local; $('#pinbtn').hidden = local; }
  online() { $('#net').hidden = true; } offline() { $('#net').hidden = false; }
  fps(f) { $('#fps').textContent = `${Math.round(f)} fps`; }
  toast(t, bad) { const q = $('#toast'); q.textContent = t; q.className = bad ? 'bad show' : 'show'; clearTimeout(this.tt); this.tt = setTimeout(() => { q.className = ''; }, 3800); }
  reply(m) { if (m.cmd === 'ask') this.say('bot', m.text); else if (m.text !== 'OK' && m.text !== 'None') this.toast(m.text, m.bad || /not work|wrong|unknown/i.test(m.text)); }
  say(who, t) { const q = $('#chat'); q.insertAdjacentHTML('beforeend', `<p class="${who}">${esc(t)}</p>`); while (q.children.length > 6) q.firstChild.remove(); q.scrollTop = 9999; }
  heard(r) { if (!r) return; if (r.error) this.toast(r.error, true); else if (!r.text) this.toast('I did not hear any words'); else { this.say('you', r.text); this.app.send('ask', { text: r.text, robot: this.sel }); } }
  async listen(b) { const on = !b.classList.contains('on'); b.classList.toggle('on', on && await this.mic.listen((r) => { if (r.awake) this.heard(r); })); if (!on) this.mic.off(); }
  setSite(d) {
    const opt = (l, v) => l.map((k) => `<option value="${k}" ${k === v ? 'selected' : ''}>${nice(k)}</option>`).join(''), S = Object.keys(d.stops);
    $('#stop').innerHTML = opt(S.filter((k) => k !== 'welcome'), S.includes('auditorium') ? 'auditorium' : S[2]); $('#start').innerHTML = opt(S, 'welcome'); $('#role').innerHTML = Object.entries(d.roles).map(([k, n]) => `<option value="${k}" ${k === d.role ? 'selected' : ''}>${esc(n)}</option>`).join('');
    $('#word').value = d.word; $('#nrobots').value = d.robots.length; $('#hall').value = d.site; this.on = {}; document.querySelectorAll('#trouble .on').forEach((b) => b.classList.remove('on')); this.sel = Math.min(this.sel, d.robots.length - 1);
    $('#cards').innerHTML = d.robots.map((n, i) => `<div class="card" data-do="pick" data-r="${i}" tabindex="0"><i class="dot"></i><b>${esc(n)}</b><span class="job"></span><span class="bat"><u></u></span><em></em><span class="st"></span><button data-do="stop1" data-r="${i}">Stop</button></div>`).join('');
    $('#ai').innerHTML = d.policies.length ? d.policies.map((p) => `<button data-do="policy" data-k="${p.replace('policy_', '')}">${nice(p.replace('policy_', ''))}: trained AI</button>`).join('') : '<small>No trained models yet. Run ./unison.sh train</small>';
    document.querySelectorAll('[data-over]').forEach((b) => b.classList.toggle('on', !!this.app.over()?.on[b.dataset.over])); $('[data-do=sound]').classList.toggle('on', this.prefs.voice); this.drawPlan(d);
  }
  update(i) {
    if (!i) return; const s = this.app.site; $('#clock').textContent = i.clock; $('#duty').textContent = `${i.on_duty} on duty`; $('#duty').className = i.on_duty < Math.min(4, i.robots.length) ? 'pill warn' : 'pill'; $('#voice').textContent = i.voice ? (i.chat ? 'Voice app on' : 'Voice app on, facts only') : 'Voice app off'; $('#voice').className = i.voice ? 'pill' : 'pill warn'; $('#ros').hidden = !i.ros; $('#lag').hidden = !(i.lag > this.lag0 + 2); this.lag0 ??= i.lag;
    document.querySelectorAll('.card').forEach((c, k) => { const r = i.robots[k]; if (!r) return; c.classList.toggle('on', k === this.sel); $('.dot', c).style.background = { green: C.green, amber: C.amber, red: C.red, blue: '#4aa3ff' }[r.light]; $('.job', c).textContent = nice(r.job) + (r.to && r.job !== 'idle' ? ` · ${nice(r.to)}` : ''); $('u', c).style.width = r.battery * 100 + '%'; $('u', c).style.background = r.battery < .2 ? C.red : r.charging ? '#4aa3ff' : C.green; $('em', c).textContent = `${Math.round(r.battery * 100)}% · ${Math.abs(r.v).toFixed(2)} m/s`; $('.st', c).textContent = r.state ? nice(r.state) : r.charging ? 'Charging' : 'OK'; $('.st', c).className = 'st' + (r.latched ? ' bad' : r.state ? ' warn' : ''); const b = $('button', c); b.textContent = r.latched ? 'Release' : 'Stop'; b.classList.toggle('go', r.latched); });
    const r = i.robots[this.sel]; if (r) { $('#camname').textContent = `${r.name}'s camera`; if (r.pic !== this.pic || this.picr !== this.sel) { this.pic = r.pic; this.picr = this.sel; if (r.pic) $('#cam').src = `/cam/${this.sel}.jpg?${r.pic}`; } $('#boxes').innerHTML = r.seen.map((f) => `<rect x="${f.box[0]}" y="${f.box[1]}" width="${f.box[2]}" height="${f.box[3]}" class="${f.hand ? 'hand' : ''}"/>`).join(''); $('#count').textContent = `${r.seen.length} people seen`; if (document.activeElement !== $('#module')) $('#module').value = r.module ?? ''; $('[data-do=unknown]').classList.toggle('on', !!r.own); $('#own').hidden = !r.own; if (r.own) $('#ownmap').src = `/cam/map${this.sel}.jpg?${r.own}`; }
    $('#alerts').innerHTML = i.alerts.slice().reverse().map((a) => `<li class="${a.level}"><time>${a.clock}</time>${esc(a.text)}</li>`).join('') || '<li>Nothing to report</li>'; $('#nalerts').textContent = i.alerts.length || ''; $('#unanswered').innerHTML = i.unanswered.map((q) => `<li>${esc(q.text)}</li>`).join('') || '<li>None</li>';
    if (i.alerts.length && this.lastA && i.alerts.at(-1).t > this.lastA) this.toast(i.alerts.at(-1).text, i.alerts.at(-1).level === 'red'); this.lastA = i.alerts.at(-1)?.t ?? .001;
    $('#emergency').classList.toggle('on', i.emergency); $('#emergency').textContent = i.emergency ? 'End emergency' : 'Emergency'; $('[data-do=quiet]').classList.toggle('on', i.quiet); $('[data-do=auto]').classList.toggle('on', i.auto); $('[data-do=autopilot]').classList.toggle('on', i.autopilot); $('#talk').disabled = $('#listen').disabled = !i.speech || !this.local; $('#talk').title = i.speech ? '' : 'Speech is starting, or not installed'; $('#pause').textContent = i.paused ? 'Go on' : 'Pause'; document.querySelectorAll('[data-do=policy]').forEach((b) => b.classList.toggle('on', i.robots.some((q) => q.ai.includes(b.dataset.k))));
    for (const [id, v] of [['#people', i.people], ['#speed', i.speed], ['#rate', i.clock_rate], ['#ff', i.ff]]) if (document.activeElement !== $(id)) $(id).value = v; $('#npeople').textContent = i.people;
    $('#crowd').innerHTML = Object.entries(i.crowd).map(([k, n]) => `<span class="${n >= 5 ? 'busy' : n >= 3 ? 'some' : ''}">${nice(k)} <b>${n}</b></span>`).join(''); $('#wordinfo').textContent = i.word ? (i.word.ready ? `${i.word.text} formed in ${i.word.took.toFixed(1)} s` : `Forming ${i.word.text}…`) : '';
    const d = i.day; $('#show').hidden = !d; if (d) { $('#showt').textContent = d.title; $('#showx').textContent = d.text; $('#daypause').textContent = d.paused ? 'Carry on' : 'Pause show'; if (!this.wasDay) this.cinema(); } this.wasDay = !!d; const cap = i.robots.filter((q) => q.caption).map((q) => `<p><b>${esc(q.name)}</b> ${esc(q.caption)}</p>`); $('#captions').innerHTML = [...new Set(cap)].slice(0, 2).join('');
    if (this.local) this.voice.hear(i.robots, this.sel);
    this.rater = i.robots.findIndex((q) => q.face.mode === 'rate'); $('#rate').hidden = this.rater < 0; if (this.rater >= 0) $('#ratewho').textContent = `${i.robots[this.rater].name} asks the guest: how was it?`;
    const L = i.reports.filter((q) => q.lost), key = L.map((q) => q.n).join(); if (key !== this.lostKey) { this.lostKey = key; $('#lost').innerHTML = L.reverse().map((q) => `<figure><img src="/cam/lost${q.n}.jpg?${i.n}" alt="Photo of the thing"><figcaption>${esc(nice(q.what))}, at x ${q.at[0].toFixed(1)} m, y ${q.at[1].toFixed(1)} m</figcaption></figure>`).join('') || '<small>Nothing found</small>'; }
    this.drawMap(i, s);
  }
  drawPlan(d) {
    const [W, D] = d.size, c = $('#map'); c.width = 720; c.height = Math.round(720 * D / W); const p = this.plan = document.createElement('canvas'); p.width = c.width; p.height = c.height; const g = p.getContext('2d'), k = 720 / W, X = (x) => x * k, Y = (y) => p.height - y * k;
    g.fillStyle = '#0a2c33'; g.fillRect(0, 0, 720, p.height); for (const r of Object.values(d.rooms)) { g.fillStyle = 'rgba(255,253,247,.06)'; g.fillRect(X(r.rect[0]) + 1, Y(r.rect[3]) + 1, X(r.rect[2] - r.rect[0]) - 2, (r.rect[3] - r.rect[1]) * k - 2); g.fillStyle = '#8fb9b4'; g.font = '600 17px "Noto Sans"'; g.textAlign = 'center'; g.fillText(r.label, X((r.rect[0] + r.rect[2]) / 2), Y((r.rect[1] + r.rect[3]) / 2)); }
    for (const [a, b, e, f, q] of d.walls) { g.strokeStyle = q ? '#7fd0dd' : '#d7e4e0'; g.lineWidth = q ? 2 : 4; g.beginPath(); g.moveTo(X(a), Y(b)); g.lineTo(X(e), Y(f)); g.stroke(); } for (const [a, b, e, f] of d.pits) { g.fillStyle = C.amber + '88'; g.fillRect(X(a), Y(f), X(e - a), (f - b) * k); }
  }
  drawMap(i, s) {
    const c = $('#map'), g = c.getContext('2d'), k = 720 / s.size[0], X = (x) => x * k, Y = (y) => c.height - y * k; g.drawImage(this.plan, 0, 0);
    for (const [z, n] of Object.entries(i.crowd)) if (n) { const r = s.rooms[z].rect; g.fillStyle = n >= 5 ? 'rgba(200,35,44,.4)' : n >= 3 ? 'rgba(246,168,33,.3)' : 'rgba(52,211,166,.15)'; g.fillRect(X(r[0]), Y(r[3]), X(r[2] - r[0]), (r[3] - r[1]) * k); }
    i.robots.forEach((r, j) => { g.strokeStyle = 'rgba(52,211,166,.8)'; g.lineWidth = 3; g.beginPath(); r.path.forEach((p, q) => (q ? g.lineTo : g.moveTo).call(g, X(p[0]), Y(p[1]))); g.stroke(); g.fillStyle = '#ffd9a0'; for (const f of r.seen) { g.beginPath(); g.arc(X(f.xy[0]), Y(f.xy[1]), 4, 0, 7); g.fill(); } });
    i.robots.forEach((r, j) => { g.save(); g.translate(X(r.est[0]), Y(r.est[1])); g.rotate(-r.est[2]); g.fillStyle = r.latched ? C.red : C.amber; g.strokeStyle = j === this.sel ? '#fff' : C.navy; g.lineWidth = 3; g.beginPath(); g.moveTo(17, 0); g.lineTo(-11, 11); g.lineTo(-11, -11); g.closePath(); g.fill(); g.stroke(); g.restore(); g.fillStyle = '#fff'; g.font = '700 16px "Noto Sans"'; g.textAlign = 'center'; g.fillText(r.name, X(r.est[0]), Y(r.est[1]) - 17); });
  }
  results(r) { $('#results').innerHTML = r.rows ? `<small>${esc(r.when)}</small>` + r.rows.map((q) => `<li class="${q.pass ? 'green' : 'red'}"><b>${q.pass ? 'Pass' : 'Fail'}</b> ${esc(q.name)}: ${esc(q.result)}</li>`).join('') : '<li>No test results yet. Run ./unison.sh test</li>'; }
}
