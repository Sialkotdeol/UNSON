// The laptop's microphone. Sound goes only to the speech model on this laptop and is never stored.
export class Mic {
  constructor(fail) { this.fail = fail; this.buf = null; }
  async open() {
    if (this.ctx) return true;
    try { this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); } catch { this.fail('The browser may not use the microphone'); return false; }
    this.ctx = new AudioContext({ sampleRate: 16000 });
    const code = 'registerProcessor("tap", class extends AudioWorkletProcessor { process(i) { if (i[0][0]) this.port.postMessage(i[0][0].slice()); return true; } })';
    await this.ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: 'text/javascript' })));
    const tap = new AudioWorkletNode(this.ctx, 'tap'); this.ctx.createMediaStreamSource(this.stream).connect(tap);
    tap.port.onmessage = (e) => { if (this.buf) this.buf.push(e.data); if (this.on) this.watch(e.data); };
    return true;
  }
  close() { this.stream?.getTracks().forEach((t) => t.stop()); this.ctx?.close(); this.ctx = null; }        // the microphone light goes off
  async start() { if (!await this.open()) return false; this.buf = []; return true; }
  async stop() { const b = this.buf; this.buf = null; if (!this.on) this.close(); return b?.length ? this.send(b) : null; }
  async send(parts) {
    const all = new Float32Array(parts.reduce((n, p) => n + p.length, 0)); let k = 0; for (const p of parts) { all.set(p, k); k += p.length; }
    try { return await (await fetch('/hear', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: all })).json(); } catch { return { error: 'Speech is off' }; }
  }
  // hands-free: collect a sentence while it is loud, send it after 0.8 s of quiet
  async listen(got) { if (!await this.open()) return false; this.on = true; this.got = got; this.say = []; this.quiet = 0; this.floor = .01; return true; }
  off() { this.on = false; this.close(); }
  watch(d) {
    if (this.deaf?.()) { this.say = []; this.talked = 0; return; }              // do not listen to the robots themselves
    const loud = Math.sqrt(d.reduce((s, v) => s + v * v, 0) / d.length), talk = loud > Math.max(3 * this.floor, .012);
    if (!talk) this.floor = .995 * this.floor + .005 * loud;
    this.say.push(d); this.quiet = talk ? 0 : this.quiet + d.length; this.talked = (this.talked ?? 0) + (talk ? d.length : 0);
    const n = this.say.length * d.length;
    if (this.quiet > 12800 || n > 16000 * 12) { const s = this.say; this.say = []; if (this.talked > 4000) this.send(s).then((r) => r && this.got(r)); this.talked = 0; this.quiet = 0; if (n > 8000) this.say = s.slice(-30); }
  }
}
