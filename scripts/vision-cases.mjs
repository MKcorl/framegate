// Independent physical fixtures. No FrameGate imports, scores or media inputs.
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';

const W = 160, H = 90, AREA = W * H;
const SEED = 0x56d34b91;
const LOCK = '1d49871dcfef76734c94265ff6e0a1b7faf3f49ae054f4accbb4cec7d9596ba8';

// A fresh xorshift32 stream per frame keeps paired noise fields identical.
function random32(seed) {
  let x = seed >>> 0;
  return () => {
    x ^= x << 13;
    x ^= x >>> 17;
    x ^= x << 5;
    return x >>> 0;
  };
}

function background() {
  const r = random32(SEED);
  const image = Buffer.alloc(AREA);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const stripe = (3 * x + y) % 107 < 31 ? 23 : 0;
      const shade = x < 53 && y > 19 ? 21 : 0;
      image[y * W + x] = 92 + Math.floor(y / 3) + stripe + shade + r() % 9;
    }
  }
  return image;
}

function noise(frame, t, amplitude, sparse = false) {
  const r = random32(SEED ^ Math.imul(t + 1, 0x9e3779b9));
  for (let i = 0; i < AREA; i++) {
    if (sparse && r() % 61 !== 0) continue;
    frame[i] += r() % (2 * amplitude + 1) - amplitude;
  }
}

function expose(frame, offset) {
  for (let i = 0; i < AREA; i++) frame[i] += offset;
}

// The opaque object's markings travel with it. The scene behind it stays fixed.
function object(frame, cx, cy, kind = 'normal') {
  const rx = kind === 'tiny' ? 2 : 19;
  const ry = kind === 'tiny' ? 2 : 12;
  const contrast = kind === 'weak' ? 3 : 65;
  for (let y = -ry; y <= ry; y++) {
    for (let x = -rx; x <= rx; x++) {
      const dark = x < 0 && y < 0 || (x + 2 * y + 64) % 13 < 2;
      frame[(cy + y) * W + cx + x] = 126 + (dark ? -contrast : contrast);
    }
  }
}

// Four cubic quarter-waves. Integer rounding is symmetric across the cycle.
function wave(t, n, radius) {
  const q = n / 4;
  const u = q - Math.abs(t % (2 * q) - q);
  const numerator = radius * u * (3 * q * q - u * u);
  const magnitude = Math.floor((numerator + q ** 3) / (2 * q ** 3));
  return t % n < 2 * q ? magnitude : -magnitude;
}

function orbit(frame, t, n = 32, kind = 'normal') {
  object(frame, 80 + wave(t, n, 45), 45 + wave(t + n / 4, n, 23), kind);
}

function traverse(frame, t, kind = 'normal') {
  object(frame, 24 + Math.round(110 * t / 31), 45, kind);
}

function cusp(frame, t) {
  object(frame, 40 + Math.round(4 * 76 * t * (32 - t) / (32 * 32)), 45);
}

function digest(rows) {
  const sha = createHash('sha256');
  for (const { id, raw, flicker, seam, motion } of rows) {
    sha.update(JSON.stringify([id, raw.length / AREA, flicker, seam, motion]) + '\n');
    sha.update(raw);
  }
  return sha.digest('hex');
}

export function cases() {
  const rows = [];
  const flat = Buffer.alloc(AREA, 126);
  const bg = background();
  const still = Buffer.from(bg);
  orbit(still, 0);
  const mirror = Buffer.alloc(AREA);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) mirror[y * W + x] = still[y * W + W - 1 - x];
  }

  // All labels are scene specifications in [flicker, seam, motion] order.
  function add(id, n, [flicker, seam, motion], initial, draw) {
    const raw = Buffer.alloc(n * AREA);
    for (let t = 0; t < n; t++) {
      const frame = raw.subarray(t * AREA, (t + 1) * AREA);
      initial.copy(frame);
      if (draw) draw(frame, t);
    }
    rows.push({ id, raw, flicker, seam, motion });
  }

  add('S01', 3, [false, false, false], flat);
  add('S02', 32, [false, false, false], still);
  add('S03', 32, [false, false, false], still, (f, t) => noise(f, t, 5));
  add('S04', 32, [false, false, false], still, (f, t) => noise(f, t, 29));
  add('S05', 32, [false, false, false], still, (f, t) => noise(f, t, 57, true));

  add('F01', 3, [true, false, false], flat, (f, t) => expose(f, t === 1 ? 40 : 0));
  add('F02', 32, [true, false, false], still, (f, t) => expose(f, t === 13 ? 40 : 0));
  add('F03', 32, [true, false, false], still, (f, t) =>
    expose(f, t === 13 || t === 14 ? -40 : 0));
  add('F04', 32, [true, false, false], still, (f, t) => expose(f, t === 0 ? -40 : 0));
  add('F05', 32, [true, false, false], still, (f, t) => expose(f, t % 2 ? 18 : -18));
  add('F06', 32, [true, false, false], still, (f, t) => expose(f, t % 2));
  add('F07', 32, [true, false, false], still, (f, t) => {
    noise(f, t, 29);
    expose(f, t % 8 < 4 ? 9 : -9);
  });
  add('F08', 32, [false, false, false], still, (f, t) => expose(f, 2 * t - 31));
  add('F09', 48, [false, false, false], still, (f, t) => expose(f, wave(t, 48, 32)));
  add('F10', 32, [false, false, false], still, (f, t) => expose(f, t >= 16 ? 40 : 0));
  add('F11', 32, [null, false, false], still, (f, t) => {
    if (t !== 13) return;
    for (let y = 17; y < 33; y++) {
      for (let x = 24; x < 48; x++) f[y * W + x] += 40;
    }
  });

  // Matched histograms for the two scenes isolate cuts from exposure changes.
  add('C01', 32, [false, true, false], still, (f, t) => {
    if (t >= 16) mirror.copy(f);
  });
  add('C02', 32, [false, false, false], still, (f, t) => {
    if (t >= 8 && t < 24) mirror.copy(f);
  });
  add('C03', 32, [false, true, false], bg, (f, t) => {
    if (t >= 16) object(f, 154, 77, 'tiny');
  });
  add('C04', 32, [false, false, false], still, (f, t) => {
    if (t === 13) mirror.copy(f);
  });
  add('C05', 32, [false, true, null], still, (f, t) => {
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) f[y * W + x] = still[y * W + (x + t) % W];
    }
  });
  add('C06', 32, [false, true, false], bg, (f, t) => traverse(f, t < 16 ? 0 : 31));

  add('M01', 32, [false, false, true], bg, (f, t) => orbit(f, t));
  add('M02', 32, [false, false, true], bg, (f, t) => orbit(f, t + 8));
  add('M03', 32, [false, false, true], bg, (f, t) => orbit(f, t, 32, 'tiny'));
  add('M04', 32, [false, false, true], flat, (f, t) => orbit(f, t, 32, 'weak'));
  add('M05', 32, [false, true, true], bg, (f, t) => traverse(f, t));
  add('M06', 32, [false, true, true], bg, (f, t) => traverse(f, t, 'tiny'));
  add('M07', 32, [false, true, true], flat, (f, t) => traverse(f, t, 'weak'));
  add('M08', 32, [false, true, true], bg, cusp);
  add('M09', 33, [false, true, true], bg, cusp);
  add('M10', 900, [false, false, true], bg, (f, t) =>
    orbit(f, Math.max(0, Math.min(64, t - 776)), 64));
  add('M11', 32, [false, false, true], bg, (f, t) =>
    orbit(f, t < 12 ? t : t < 20 ? 12 : t - 8, 24));

  add('X01', 32, [true, false, true], bg, (f, t) => {
    orbit(f, t);
    expose(f, t % 2 ? 18 : -18);
  });
  add('X02', 32, [true, true, true], bg, (f, t) => {
    traverse(f, t);
    expose(f, t === 13 ? 40 : 0);
  });
  add('X03', 32, [true, true, false], still, (f, t) => {
    if (t >= 16) mirror.copy(f);
    expose(f, t % 2 ? 18 : -18);
  });
  add('X04', 32, [true, true, true], bg, (f, t) => {
    traverse(f, t, 'tiny');
    noise(f, t, 12);
    expose(f, t === 13 || t === 14 ? -40 : 0);
  });
  add('X05', 32, [false, false, true], bg, (f, t) => {
    orbit(f, t);
    for (let y = 0; y < H; y++) {
      const start = y * W + 64;
      bg.copy(f, start, start, start + 32);
    }
  });

  if (digest(rows) !== LOCK) throw Error('Vision fixture digest mismatch');
  return rows;
}

// Direct invocation prints provenance only. No files or pixel streams are emitted.
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const rows = cases();
  console.log(JSON.stringify({
    width: W, height: H, seed: SEED, sha256: digest(rows),
    bytes: rows.reduce((n, r) => n + r.raw.length, 0),
    cases: rows.map(({ id, raw, ...labels }) => ({
      id, frames: raw.length / AREA, ...labels,
      sha256: createHash('sha256').update(raw).digest('hex'),
    })),
  }, null, 2));
}
