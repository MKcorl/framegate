// Independent Node reference for scan_gray + temporal_stats on aligned 160x90
// grayscale planes. Both modes keep the same three Int32 planes for replay.
import {readFileSync, statSync} from 'node:fs';
import {isDeepStrictEqual} from 'node:util';

const WIDTH = 160, HEIGHT = 90, PIXELS = WIDTH * HEIGHT;
const TILE_WIDTH = WIDTH / 8, TILE_HEIGHT = HEIGHT / 5;
const DENOM = PIXELS * 255;

// Strict comparisons keep the earliest tie, including an all-still clip.
function update(s, i, same, delta) {
  s.run = same ? s.run + 1 : 1;
  if (s.run > s.longest_hold) {
    s.longest_hold = s.run;
    s.hold_start = i + 1 - s.run;
  }
  if (i < s.count - 1 && delta > s.best) {
    s.best = delta;
    s.interior_index = i;
  }
}

function witness(raw, {count, interior_index, longest_hold, hold_start}) {
  const frames = [0, interior_index, count - 1].map(i =>
    new Int32Array(raw.subarray(i * PIXELS, (i + 1) * PIXELS)));
  return {count, interior_index, longest_hold, hold_start, frames};
}

function scanGray(raw, s) {
  for (let i = 1; i < s.count; ++i) {
    const base = i * PIXELS;
    let sum = 0, same = true;
    for (let x = 0; x < PIXELS; ++x) {
      const v = raw[base + x];
      sum += Math.abs(v - raw[x]);
      if (same && v !== raw[base + x - PIXELS]) same = false;
    }
    update(s, i, same, sum);
  }
  return witness(raw, s);
}

function measure(raw, fused) {
  const count = raw.length / PIXELS, steps = count - 1;
  const s = {count, best: -1, interior_index: 1, run: 1, longest_hold: 1, hold_start: 0};
  const splitWitness = fused ? null : scanGray(raw, s);
  const sums = new Int32Array(steps);
  let active_steps = 0, largest = 0, first = 0, second = 0;
  for (let i = 1; i < count; ++i) {
    const base = i * PIXELS;
    let total = 0, fromStart = 0;
    for (let ty = 0; ty < 5; ++ty) {
      for (let tx = 0; tx < 8; ++tx) {
        let tile = 0;
        for (let dy = 0; dy < TILE_HEIGHT; ++dy) {
          const start = (ty * TILE_HEIGHT + dy) * WIDTH + tx * TILE_WIDTH;
          for (let x = start; x < start + TILE_WIDTH; ++x) {
            const v = raw[base + x];
            total += Math.abs(v - raw[base + x - PIXELS]);
            tile += Math.abs(v - raw[x]);
          }
        }
        fromStart += tile;
        if (tile > largest) largest = tile;
      }
    }
    // Each term in total is nonnegative. Zero means exact adjacent equality.
    if (fused) update(s, i, total === 0, fromStart);
    if (fromStart >= first) {
      second = first;
      first = fromStart;
    } else if (fromStart > second) {
      second = fromStart;
    }
    if (total > 0.001 * DENOM) ++active_steps;
    sums[i - 1] = total;
  }
  sums.sort(); // TypedArray sort is numeric.
  const stats = {
    steps, active_steps,
    step_p90: sums[Math.floor((9 * steps - 1) / 10)] / DENOM,
    peak_tile: largest / (DENOM / 40),
    second_delta: second / PIXELS / 255,
  };
  return {motion: splitWitness ?? witness(raw, s), stats};
}

function main(mode, path) {
  if (mode === 'cold') {
    const {motion, stats} = measure(new Uint8Array(3 * PIXELS), true);
    if (motion.count !== 3 || motion.longest_hold !== 3 || stats.active_steps !== 0)
      throw Error('cold self-check failed');
    console.log(motion.count);
    return;
  }
  if (!['verify', 'split', 'fused'].includes(mode)) throw Error('invalid mode');
  const {size} = statSync(path);
  if (size < 3 * PIXELS || size > 32 * 1024 * 1024 || size % PIXELS !== 0)
    throw Error('expected at least three complete frames, at most 32 MiB');
  const bytes = readFileSync(path);
  if (bytes.length !== size) throw Error('input size changed during read');
  if (mode === 'verify') {
    for (let i = 0; i < size; i += PIXELS)
      console.log(bytes.toString('base64', i, i + PIXELS));
    return;
  }
  const raw = new Uint8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const fused = mode === 'fused';
  const baseline = measure(raw, fused);
  const micros = [];
  for (let trial = 0; trial < 6 + 12; ++trial) {
    const start = process.hrtime.bigint();
    const result = measure(raw, fused);
    const elapsed = process.hrtime.bigint() - start;
    if (!isDeepStrictEqual(result, baseline)) throw Error('unstable result');
    micros.push(Number(elapsed) / 1000);
  }
  const {motion, stats} = baseline;
  console.log(JSON.stringify({...motion, frames: motion.frames.map(f => Array.from(f))}));
  console.log(JSON.stringify(stats));
  console.log(JSON.stringify(micros));
}

main(...process.argv.slice(-2));
