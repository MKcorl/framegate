// Offline checks run the compiled MoonBit JS extracted from the actual bundle.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { runInNewContext, Script } from 'node:vm';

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
assert.ok(Buffer.byteLength(html) <= 1024 * 1024);
const ui = blocks[2][2];
new Script(ui, { filename: 'embedded-preview.js' });
assert.doesNotMatch(ui, /\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|localStorage|sessionStorage|indexedDB|serviceWorker|innerHTML|outerHTML)\b/);
assert.doesNotMatch(policy, /unsafe-|https?:/);
const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(m => m[1]);
assert.equal(ids.length, new Set(ids).size, 'duplicate DOM ids');
for (const [, id] of html.matchAll(/ aria-(?:labelledby|describedby|controls)="([^"]+)"/g)) assert.ok(ids.includes(id), id);
assert.match(html, /<video id="playback" preload="none" muted loop playsinline /);
for (const [, id] of ui.matchAll(/\$\('([a-zA-Z0-9]+)'\)/g)) assert.ok(ids.includes(id), id);
for (const [, key] of html.matchAll(/ data-i="(\w+)"/g)) assert.match(ui, new RegExp('\\b' + key + ": '[^']+'"));

// These checks compare the embedded bytes to their pins. Video decoding and
// UI behavior are exercised separately by browser-smoke.mjs.
const embedded = JSON.parse(ui.match(/const examples = (\{[^\n]*\});/)[1]);
const assets = new URL('../examples/browser/', import.meta.url);
const sampleNames = ['loop', 'still', 'cut'];
const included = sampleNames.filter(key => existsSync(new URL(key + '.mp4', assets)));
assert.ok(included.length === 0 || included.length === 3);
assert.deepEqual(Object.keys(embedded), included);
for (const key of included) {
  const name = key + '.mp4';
  const bytes = Buffer.from(embedded[key], 'base64');
  assert.deepEqual(bytes, readFileSync(new URL(name, assets)));
  const digest = createHash('sha256').update(bytes).digest('hex');
  assert.ok(readFileSync(new URL('SHA256SUMS', assets), 'ascii').split(/\r?\n/).includes(digest + '  ' + name));
}
console.log('Offline UI checked. Embedded videos:', included.length, 'HTML bytes:', Buffer.byteLength(html));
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
