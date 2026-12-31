import {readFileSync} from 'node:fs';
const P = 320 * 180;

function online(raw) {
  let peak = 0, second = 0, seam = 0, longest = 0, start = 0, streak = 0;
  for (let offset = P, frame = 1; offset < raw.length; offset += P, ++frame) {
    let sum = 0;
    for (let j = 0; j < P; ++j) sum += Math.abs(raw[offset + j] - raw[j]);
    if (sum >= peak) { second = peak; peak = sum; }
    else if (sum > second) second = sum;
    seam = sum;
    streak = sum * 40 >= 14688000 ? streak + 1 : 0;
    if (streak > longest) { longest = streak; start = frame + 1 - streak; }
  }
  return {peak, second, seam, longest, start};
}

function trace(raw) {
  const scores = new Int32Array(raw.length / P - 1);
  for (let offset = P, i = 0; offset < raw.length; offset += P, ++i) {
    let sum = 0;
    for (let j = 0; j < P; ++j) sum += Math.abs(raw[offset + j] - raw[j]);
    scores[i] = sum;
  }
  let peak = 0, second = 0, longest = 0, start = 0, streak = 0;
  for (let i = 0; i < scores.length; ++i) {
    const sum = scores[i];
    if (sum >= peak) { second = peak; peak = sum; }
    else if (sum > second) second = sum;
    streak = sum / 14688000 >= 0.025 ? streak + 1 : 0;
    if (streak > longest) { longest = streak; start = i + 2 - streak; }
  }
  return {peak, second, seam: scores[scores.length - 1], longest, start};
}

function emit({peak, second, seam, longest, start}) {
  console.log(JSON.stringify([peak, second, seam, longest, start]));
}

const [arm, mode, file] = process.argv.slice(-3);
if (!['trace','online'].includes(arm)) throw Error('arm');
const analyze = arm === 'trace' ? trace : online;
if (mode === 'cold') {
  emit(analyze(new Uint8Array(3 * P)));
} else {
  const data = readFileSync(file);
  const raw = new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
  if (raw.length < 3 * P || raw.length > 2330 * P || raw.length % P) throw Error('bad input');
  const ref = analyze(raw);
  if (mode === 'check') emit(ref);
  else {
    if (mode !== 'hot') throw Error('mode');
    const times = [];
    for (let t = 0; t < 18; ++t) {
      const before = process.hrtime.bigint();
      const r = analyze(raw);
      const elapsed = process.hrtime.bigint() - before;
      if (r.peak !== ref.peak || r.second !== ref.second || r.seam !== ref.seam ||
          r.longest !== ref.longest || r.start !== ref.start) throw Error('unstable');
      times.push(Number(elapsed) / 1000);
    }
    emit(ref);
    console.log(JSON.stringify(times));
  }
}
