// Mic → 16 kHz PCM16 frames of 1280 samples for the /live socket. Same-origin file so CSP needs no blob: source.
// Resamples from the context rate, so the AudioContext can run at the device rate (Safari/Firefox reject a forced 16 kHz).
const TARGET_RATE = 16000;
const FRAME = 1280;

class Pcm16 extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / TARGET_RATE;
    this.pos = 0;
    this.prev = 0;
    this.buf = [];
  }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch && ch.length) {
      const n = ch.length;
      const at = (i) => (i < 0 ? this.prev : ch[i]);
      let x = this.pos;
      while (Math.floor(x) < n) {
        const i = Math.floor(x);
        const f = x - i;
        const s = at(i - 1) * (1 - f) + at(i) * f;
        this.buf.push(Math.max(-1, Math.min(1, s)) * 0x7fff);
        x += this.step;
      }
      this.pos = x - n;
      this.prev = ch[n - 1];
    }
    while (this.buf.length >= FRAME) this.port.postMessage(Int16Array.from(this.buf.splice(0, FRAME)).buffer);
    return true;
  }
}
registerProcessor("pcm16", Pcm16);
