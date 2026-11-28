// Mic → 16 kHz PCM16 frames of 1280 samples for the /live socket. Same-origin file so CSP needs no blob: source.
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.buf = []; }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) for (const s of ch) this.buf.push(Math.max(-1, Math.min(1, s)) * 0x7fff);
    while (this.buf.length >= 1280) this.port.postMessage(Int16Array.from(this.buf.splice(0, 1280)).buffer);
    return true;
  }
}
registerProcessor("pcm16", Pcm16);
