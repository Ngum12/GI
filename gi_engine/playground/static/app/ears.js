// Hold to talk: the microphone is open only while the child holds the button, and is released
// the moment they let go. The sound becomes one 16 kHz mono WAV in memory, sent once to our own
// server for its words (/app/api/listen) and then dropped. Nothing is saved on the device.

const RATE = 16000;
const MAX_S = 30;  // the server refuses longer
const MIN_S = 0.35;  // shorter is a tap, not talking

const WORKLET = `class Tap extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("pip-tap", Tap);`;

export function canListen() {
  return !!(navigator.mediaDevices?.getUserMedia && window.AudioWorkletNode && window.OfflineAudioContext);
}

// start() opens the microphone; the returned stop() closes it and gives the WAV (or null for a
// tap). onLimit is called if the child is still holding at the time limit.
export async function start({ onLimit } = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const ctx = new AudioContext();
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
  try { await ctx.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); }
  const source = ctx.createMediaStreamSource(stream);
  const tap = new AudioWorkletNode(ctx, "pip-tap");
  const chunks = [];
  let samples = 0;
  const limit = setTimeout(() => onLimit?.(), MAX_S * 1000 - 300);
  tap.port.onmessage = (e) => { chunks.push(e.data); samples += e.data.length; };
  source.connect(tap);
  let stopped = false;

  return async function stop() {
    if (stopped) return null;
    stopped = true;
    clearTimeout(limit);
    source.disconnect();
    tap.disconnect();
    for (const t of stream.getTracks()) t.stop();  // the microphone is off again
    const rate = ctx.sampleRate;
    await ctx.close();
    if (samples / rate < MIN_S) return null;
    const all = new Float32Array(samples);
    let at = 0;
    for (const c of chunks) { all.set(c, at); at += c.length; }
    chunks.length = 0;
    return wav(await resample(all, rate));
  };
}

async function resample(samples, rate) {
  if (rate === RATE) return samples;
  const length = Math.ceil((samples.length * RATE) / rate);
  const off = new OfflineAudioContext(1, length, RATE);
  const buf = off.createBuffer(1, samples.length, rate);
  buf.copyToChannel(samples, 0);
  const src = off.createBufferSource();
  src.buffer = buf;
  src.connect(off.destination);
  src.start();
  return (await off.startRendering()).getChannelData(0);
}

function wav(samples) {
  const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => { for (let i = 0; i < s.length; i++) out.setUint8(at + i, s.charCodeAt(i)); };
  text(0, "RIFF"); out.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
  text(12, "fmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true);
  out.setUint16(34, 16, true); text(36, "data"); out.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    out.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([out.buffer], { type: "audio/wav" });
}
