// A typed-array implementation of scan_gray, using exact integer arithmetic.
// All sums fit Int32. No per-pixel allocations or conversion via JSON.
function scanGray(raw, pixels) {
  if (pixels <= 0 || pixels > 14400 || raw.length > 16777216 ||
      raw.length % pixels !== 0) return null;
  const count = raw.length / pixels;
  if (count < 3) return null;
  let best = -1, interior_index = 1, hold_start = 0, longest_hold = 1, run = 1;
  for (let i = 1; i < count; ++i) {
    let sum = 0, same = true;
    const base = i * pixels;
    for (let p = 0; p < pixels; ++p) {
      const x = raw[base + p];
      sum += Math.abs(x - raw[p]);
      if (same && x !== raw[base + p - pixels]) same = false;
    }
    run = same ? run + 1 : 1;
    if (run > longest_hold) {
      longest_hold = run;
      hold_start = i + 1 - run;
    }
    if (i < count - 1 && sum > best) {
      best = sum;
      interior_index = i;
    }
  }
  const frames = [0, interior_index, count - 1].map(i =>
    new Int32Array(raw.subarray(i * pixels, (i + 1) * pixels)));
  return {count, interior_index, longest_hold, hold_start, frames};
}

function makeInput(kind, pixels) {
  const raw = new Uint8Array(300 * pixels);
  let state = 20261;
  for (let i = 0; i < raw.length; ++i) {
    const f = Math.floor(i / pixels), p = i % pixels;
    state = (state * 25173 + 13849) % 65536;
    if (kind === "noise") raw[i] = state >>> 8;
    else if (kind === "local" && Math.floor(p / 160) >= 41 &&
             Math.floor(p / 160) < 49 && p % 160 >= 76 && p % 160 < 84)
      raw[i] = (f & 4) ? 220 : 30;
    else if (kind === "local" || kind === "still") raw[i] = (p * 17) % 256;
    else throw Error("unknown input");
  }
  return raw;
}

function emit(w) {
  console.log(JSON.stringify({...w, frames: w.frames.map(f => Array.from(f))}));
}

const kind = process.argv.at(-1);
if (kind === "cold") emit(scanGray(Uint8Array.of(65, 66, 65), 1));
else if (process.argv.includes("verify"))
  console.log(Buffer.from(makeInput(kind, 14400)).toString("base64"));
else {
  const pixels = 14400;
  const raw = makeInput(kind, pixels);
  let signature = 0;
  for (let i = 0; i < raw.length; ++i)
    signature = (signature * 31 + raw[i]) % 16777213;
  const first = scanGray(raw, pixels);
  const times = [];
  for (let i = 0; i < 18; ++i) {
    const t = performance.now();
    const value = scanGray(raw, pixels);
    const micros = (performance.now() - t) * 1000;
    if (value.count !== first.count || value.interior_index !== first.interior_index ||
        value.hold_start !== first.hold_start || value.longest_hold !== first.longest_hold)
      throw Error("unstable witness");
    for (let j = 0; j < 3; ++j)
      for (let k = 0; k < pixels; ++k)
        if (value.frames[j][k] !== first.frames[j][k]) throw Error("unstable frame");
    times.push(micros);
  }
  console.log(signature);
  console.log(JSON.stringify(times));
  emit(first);
}
