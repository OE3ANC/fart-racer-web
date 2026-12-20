/* SPDX-License-Identifier: GPL-3.0-or-later */
/* The sound of the game comes from the page in blocks of 48 kHz mono; this
 * plays them, at whatever rate the sound card of the browser has. */
class RacerOut extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = new Float32Array(32768); /* a ring, 0.68 s */
    this.rd = 0; /* with a fraction */
    this.wr = 0;
    this.step = 48000 / sampleRate;
    this.port.onmessage = (e) => {
      const d = e.data, n = this.buf.length;
      if (this.filled() + d.length > n - 2) /* too far ahead: begin again */
        this.rd = this.wr;
      for (let i = 0; i < d.length; i++) {
        this.buf[this.wr] = d[i];
        this.wr = (this.wr + 1) % n;
      }
    };
  }

  filled() {
    const n = this.buf.length;
    return (this.wr - Math.floor(this.rd) + n) % n;
  }

  process(inputs, outputs) {
    const out = outputs[0], n = this.buf.length, len = out[0].length;
    for (let i = 0; i < len; i++) {
      let v = 0;
      if (this.filled() > 2) {
        const i0 = Math.floor(this.rd), f = this.rd - i0;
        v = this.buf[i0] * (1 - f) + this.buf[(i0 + 1) % n] * f;
        this.rd = (this.rd + this.step) % n;
      }
      for (let c = 0; c < out.length; c++)
        out[c][i] = v;
    }
    return true;
  }
}
registerProcessor("racer-out", RacerOut);
