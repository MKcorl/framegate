// Offline checks run the compiled MoonBit JS extracted from the actual bundle.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const html = readFileSync(new URL('../dist/framegate-demo.html', import.meta.url), 'utf8');
const blocks = [...html.matchAll(/<(script|style)>([\s\S]*?)<\/\1>/g)];
assert.deepEqual(blocks.map(m => m[1]), ['style', 'script', 'script']);
const policy = html.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/)[1];
for (const [, , body] of blocks) {
  const hash = createHash('sha256').update(body).digest('base64');
  assert.ok(policy.includes("'sha256-" + hash + "'"));
}
for (const item of ["default-src 'none'", "connect-src 'none'", "media-src blob:"]) {
  assert.ok(policy.split('; ').includes(item));
}
assert.doesNotMatch(html, /<(?:script|video|img|link)\s[^>]*(?:href|src)=/i);
const api = {};
runInNewContext(blocks[1][2], api, { timeout: 5000 });
const scan = raw => JSON.parse(api.framegateScan(raw));
const pixels = 160 * 90, scale = pixels * 255;
assert.equal(scan(new Uint8Array(pixels * 2)), null);
assert.equal(scan(new Uint8Array(pixels * 3 + 1)), null);

function errors(report) {
  return report.findings.filter(f => f.level === 'error').map(f => f.code);
}

// Use the exact decoded byte pattern of the three FFV1 endpoint probes.
const raw = new Uint8Array(pixels * 30);
assert.deepEqual(errors(scan(raw).report), ['frame.motion']);
raw.fill(128, 7 * pixels, 8 * pixels);
assert.deepEqual(errors(scan(raw).report), ['frame.isolated']);
raw.fill(64, 14 * pixels, 15 * pixels);
raw.fill(255, 29 * pixels, 29 * pixels + 215);
for (const delta of [-1, 0, 1]) {
  raw.set([127, 128 + delta], 29 * pixels + 215);
  const result = scan(raw);
  assert.equal(result.count, 30);
  assert.equal(result.interior_index, 7);
  assert.equal(result.report.seam_delta, (55080 + delta) / scale);
  assert.equal(result.report.passed, delta <= 0);
  assert.deepEqual(errors(result.report), delta > 0 ? ['frame.seam'] : []);
}
console.log('Browser bundle verified. Two invalid lengths, static, flash, three seam probes passed.');
