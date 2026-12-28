// The robots' voices on this laptop's speaker. One robot speaks at a time; the text comes from the captions.
export class Voice {
  constructor(tell) { this.tell = tell; this.line = []; this.last = {}; this.recent = new Map(); this.busy = false; this.on = true;
    for (const e of ['pointerdown', 'keydown']) addEventListener(e, () => this.wake()); }      // browsers allow sound only after a click
  wake() { if (!this.ctx) { this.ctx = new AudioContext(); this.out = this.ctx.createGain(); this.out.connect(this.ctx.destination); this.tap = this.ctx.createMediaStreamDestination(); this.out.connect(this.tap); } this.ctx.resume(); }
  stop() { this.line = []; this.cut = true; try { this.src?.stop(); } catch { /* already over */ } }
  hear(robots, chosen) {
    const now = performance.now();
    robots.forEach((q, i) => {
      if (this.last[i] === q.said) return; const first = this.last[i] === undefined; this.last[i] = q.said;
      if (first || !this.on || !q.caption || q.quiet || now - (this.recent.get(q.caption) ?? -1e9) < 6000) return;      // the same words from five robots: once is enough
      this.recent.set(q.caption, now); this.line.push({ text: q.caption, i, now, mine: i === chosen });
    });
    if (this.line.length && this.ctx?.state !== 'running') { if (!this.asked) this.tell('Click anywhere to hear the robots'); this.asked = true; this.line = []; return; }
    if (!this.busy) this.play();
  }
  async play() {
    this.busy = true;
    while (this.line.length) {
      this.line = this.line.filter((q) => q.mine || performance.now() - q.now < 5000);              // old news is not spoken any more
      const k = Math.max(this.line.findIndex((q) => q.mine), 0), q = this.line.splice(k, 1)[0]; if (!q) break;
      const parts = q.text.split(/(?<=[.!?])\s+/), get = (t) => this.get(t, q.i); let next = get(parts[0]); this.cut = false;
      for (let j = 0; j < parts.length && this.on; j++) { const a = await next; if (j + 1 < parts.length) next = get(parts[j + 1]); if (!a || this.cut) break; await this.sound(a); }
    }
    this.busy = false;
  }
  async get(text, robot) {
    try { const r = await fetch('/say?' + new URLSearchParams({ text, robot })); if (!r.ok) throw 0; return await this.ctx.decodeAudioData(await r.arrayBuffer()); }
    catch { if (!this.told) this.tell('The robot voice is not running, so there is only text', true); this.told = true; return null; }
  }
  sound(a) { return new Promise((done) => { const s = this.src = this.ctx.createBufferSource(); s.buffer = a; s.connect(this.out); s.onended = done; s.start(); }); }
}
