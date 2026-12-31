// Optional browser test. The DevTools transport uses private pipes, no local server.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, basename } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';

const [browser, ...inputs] = process.argv.slice(2);
assert.ok(browser && inputs.length, 'Supply the Edge/Chromium executable and at least one short local video.');
const files = inputs.map(f => realpathSync(f));
const page = new URL('../dist/framegate-demo.html', import.meta.url).href;
const executable = realpathSync(browser);
const record = {
  htmlSHA256: createHash('sha256').update(readFileSync(fileURLToPath(page))).digest('hex'),
  cases: [], viewports: [320, 390, 840, 1280], inputs: [],
};
const home = realpathSync(tmpdir());
const profile = mkdtempSync(join(home, 'fg-browser-'));
const child = spawn(executable, [
  '--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--disable-background-networking', '--disable-sync', '--disable-component-update',
  '--host-resolver-rules=MAP * ~NOTFOUND', '--disable-gpu', '--remote-debugging-pipe',
  '--user-data-dir=' + profile, 'about:blank',
], { windowsHide: true, stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'] });
const exit = once(child, 'exit');
let seq = 0, pending = '', sessionId;
const queue = new Map(), remote = [];
child.stdio[4].setEncoding('utf8').on('data', chunk => {
  pending += chunk;
  for (let pos; (pos = pending.indexOf('\0')) >= 0;) {
    const msg = JSON.parse(pending.slice(0, pos));
    pending = pending.slice(pos + 1);
    if (msg.method === 'Network.requestWillBeSent' && /^(?:https?|wss?):/.test(msg.params.request.url)) {
      remote.push(msg.params.request.url);
    }
    queue.get(msg.id)?.(msg);
  }
});

function send(method, params = {}, session = sessionId) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => { queue.delete(id); reject(new Error('Timeout ' + method)); }, 15000);
    queue.set(id, reply => {
      clearTimeout(timer);
      queue.delete(id);
      if (reply.error) reject(new Error(reply.error.message));
      else resolve(reply.result);
    });
    child.stdio[3].write(JSON.stringify({ id, method, params, sessionId: session }) + '\0');
  });
}

async function evaluate(expression) {
  const x = await send('Runtime.evaluate', { expression, returnByValue: true });
  assert.equal(x.exceptionDetails, undefined, JSON.stringify(x.exceptionDetails));
  return x.result.value;
}

async function wait(expression) {
  for (let n = 0; n < 450; ++n) {
    if (await evaluate(expression)) return;
    await sleep(100);
  }
  throw new Error('Browser timeout ' + await evaluate('document.querySelector("#notice")?.textContent'));
}

async function checkCleared() {
  assert.equal(await evaluate(`document.querySelector('.work').hidden &&
    ['source','raw','reportJSON','verdict','stamp','advice','seam','motion','second']
      .every(id => !document.getElementById(id).textContent) &&
    document.querySelector('#play').hidden && document.querySelector('#playback').paused &&
    !document.querySelector('#playback').hasAttribute('src') &&
    !document.querySelector('#videoFile').files.length &&
    [...document.querySelectorAll('canvas')].every(canvas =>
      !canvas.getContext('2d').getImageData(0,0,160,90).data.some(Boolean))`), true);
}

async function checkReport(kind) {
  const value = await evaluate('JSON.parse(document.querySelector("#reportJSON").textContent)');
  assert.equal(value.schema, 'framegate.browser-preview.v1');
  assert.equal(value.source.kind, kind);
  assert.equal(await evaluate('document.querySelector("#play").hidden'), kind === 'synthetic');
  assert.equal(value.cli_replay, false);
  assert.deepEqual(value.result, await evaluate('JSON.parse(document.querySelector("#raw").textContent)'));
  assert.deepEqual(value.sampling.frame_indices, [0, value.result.interior_index, 29]);
  assert.equal(await evaluate('document.querySelectorAll(".frames canvas").length'), 3);
  if (kind !== 'synthetic') {
    const times = value.sampling.seek_targets_seconds;
    assert.equal(times.length, 30);
    assert.equal(times[0], 0);
    assert.ok(times.every((t, i) => i === 0 || t > times[i - 1]));
    assert.ok(Math.abs(times[29] - (value.sampling.duration_seconds - 0.001)) < 1e-9);
    const shown = await evaluate('[...document.querySelectorAll(".frames .time")].map(n => n.textContent)');
    assert.deepEqual(shown, value.sampling.frame_indices.map(i => times[i].toFixed(3) + ' s'));
  }
  return value;
}

async function checkPlayback() {
  const before = await evaluate('document.querySelector("#reportJSON").textContent');
  assert.equal(await evaluate(`(() => {
    const transfer = new DataTransfer();
    transfer.setData('text/plain', 'plain text');
    for (const type of ['dragover', 'drop']) {
      const event = new DragEvent(type, { dataTransfer: transfer, bubbles: true, cancelable: true });
      document.querySelector('#dropzone').dispatchEvent(event);
      if (event.defaultPrevented) return false;
    }
    return true;
  })()`), true);
  assert.equal(await evaluate('document.querySelector("#reportJSON").textContent'), before);
  record.textDropIgnored = true;
  // Simulate denied playback after successful decoding and verify a real retry.
  await evaluate(`(() => {
    const video = document.querySelector('#playback');
    video.play = () => Promise.reject(new DOMException('Denied', 'NotAllowedError'));
    document.querySelector('#play').click();
    delete video.play;
  })()`);
  await wait('document.querySelector("#notice").textContent && document.querySelector("#playback").hidden');
  assert.equal(await evaluate('document.querySelector("#reportJSON").textContent'), before);
  record.playbackFailurePreserved = true;
  await evaluate('document.querySelector("#play").click()');
  await wait('document.querySelector("#playback").currentTime > 0');
  assert.equal(await evaluate('document.querySelector("#notice").textContent'), '');
  assert.equal(await evaluate(`(() => {
    const video = document.querySelector('#playback');
    return !video.hidden && video.loop && video.muted && video.playsInline &&
      !video.paused && video.src.startsWith('blob:');
  })()`), true);
  await evaluate('document.querySelector("#play").click()');
  assert.equal(await evaluate('document.querySelector("#playback").paused'), true);
  await evaluate('document.querySelector("#play").click()');
  await wait('!document.querySelector("#playback").paused');
  await evaluate('document.querySelector("[data-frame=peak]").click()');
  assert.equal(await evaluate(`document.querySelector('#playback').hidden &&
    !document.querySelector('#playback').hasAttribute('src') &&
    document.querySelector('[data-frame=peak]').getAttribute('aria-pressed') === 'true'`), true);
  assert.equal(await evaluate('document.querySelector("#reportJSON").textContent'), before);
}

try {
  const version = await send('Browser.getVersion');
  record.browser = version.product;
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  ({ sessionId } = await send('Target.attachToTarget', { targetId, flatten: true }));
  await send('Network.enable');
  await send('Page.navigate', { url: page });
  await wait('document.querySelector("#raw")?.textContent');
  for (const delta of [-1, 0, 1]) {
    const data = await evaluate(`document.querySelector('[data-delta="${delta}"]').click(); JSON.parse(document.querySelector('#raw').textContent)`);
    assert.equal(data.report.seam_delta, (55080 + delta) / 3672000);
    assert.equal(data.report.passed, delta <= 0);
    record.cases.push({ sum: 55080 + delta, passed: data.report.passed, seam: data.report.seam_delta });
  }
  await checkReport('synthetic');
  record.languages = ['zh-CN', 'en'];
  for (const language of record.languages) {
    assert.equal(await evaluate('document.documentElement.lang'), language);
    for (const width of record.viewports) {
      await send('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      assert.equal(await evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth'), true);
      assert.equal(await evaluate('[...document.querySelectorAll("button")].every(b => b.scrollWidth <= b.clientWidth + 1)'), true);
    }
    await evaluate('document.querySelector("#language").click()');
  }
  assert.equal(await evaluate('document.documentElement.lang'), 'zh-CN');
  record.examples = [];
  if (await evaluate('!document.querySelector("#examples").hidden')) {
    for (const [example, passed] of [['loop', true], ['still', false], ['cut', false]]) {
      assert.equal(await evaluate(`document.querySelector('[data-example="${example}"]').click();
        !document.querySelector("#progress").hidden && !document.querySelector("#raw").textContent`), true);
      await wait('document.querySelector("#raw").textContent || document.querySelector("#notice").dataset.error === "true"');
      const value = await checkReport('bundled-video');
      assert.equal(value.source.example, example);
      assert.equal(value.result.report.passed, passed);
      const errors = value.result.report.findings.filter(f => f.level === 'error').map(f => f.code);
      if (!passed) assert.ok(errors.includes(example === 'still' ? 'frame.motion' : 'frame.seam'));
      if (example === 'loop') {
        await checkPlayback();
        record.examplePlayback = true;
      }
      record.examples.push({ example, passed, errors });
    }
    await evaluate(`document.querySelector('[data-example=loop]').click(); document.querySelector('#cancel').click()`);
    await checkCleared();
    record.cancelCleared = true;
  }
  const { root } = await send('DOM.getDocument');
  const { nodeId } = await send('DOM.querySelector', { nodeId: root.nodeId, selector: '#videoFile' });
  await send('DOM.setFileInputFiles', { nodeId, files: [fileURLToPath(import.meta.url)] });
  await wait('document.querySelector("#notice")?.dataset.error === "true"');
  await checkCleared();
  record.invalidCleared = true;
  for (const filename of files) {
    await send('DOM.setFileInputFiles', { nodeId, files: [filename] });
    await wait('document.querySelector("#raw").textContent || document.querySelector("#notice").dataset.error === "true"');
    const error = await evaluate('document.querySelector("#notice").textContent');
    if (error) {
      assert.equal(await evaluate('document.querySelector(".work").hidden'), true);
      record.inputs.push({ file: basename(filename), error });
      continue;
    }
    assert.equal(await evaluate('document.querySelector("#source").textContent'), basename(filename));
    const exported = await checkReport('local-video');
    assert.deepEqual(exported.source, { kind: 'local-video' });
    if (!record.filePlayback) {
      await checkPlayback();
      record.filePlayback = true;
    }
    const row = await evaluate('JSON.parse(document.querySelector("#raw").textContent)');
    assert.equal(row.count, 30);
    assert.ok(Number.isFinite(row.report.seam_delta));
    record.inputs.push({ file: basename(filename), sha256: createHash('sha256').update(readFileSync(filename)).digest('hex'),
      samples: row.count, seam: row.report.seam_delta,
      motion: row.report.motion_delta, second: row.stats.second_delta, visualPass: row.report.passed });
    for (const kind of ['peak', 'last', 'first']) {
      const checked = await evaluate(`document.querySelector('[data-frame="${kind}"]').click(); document.querySelector('[data-frame="${kind}"]').getAttribute('aria-pressed')`);
      assert.equal(checked, 'true');
    }
  }
  await evaluate('document.querySelector("#clear").click()');
  await checkCleared();
  // Synthetic OS-drop payload: dispatch a real DragEvent with an invalid
  // file, and check both cancellation of default navigation and recovery.
  assert.equal(await evaluate(`(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(['bad header'], 'invalid.mp4'));
    const event = new DragEvent('drop', { dataTransfer: transfer, bubbles: true, cancelable: true });
    document.querySelector('#dropzone').dispatchEvent(event);
    return event.defaultPrevented;
  })()`), true);
  await wait('document.querySelector("#notice").dataset.error === "true"');
  await checkCleared();
  await evaluate('document.querySelector(\'[data-delta="0"]\').click()');
  assert.equal((await checkReport('synthetic')).result.report.passed, true);
  record.dropFailureRecovered = true;
  assert.deepEqual(remote, []);
  record.remoteRequestsObserved = remote.length;
  record.failedInputs = record.inputs.filter(r => r.error).length;
  console.log(JSON.stringify(record, null, 2));
  if (record.failedInputs) process.exitCode = 1;
} finally {
  if (child.exitCode === null) {
    child.stdio[3].write(JSON.stringify({ id: ++seq, method: 'Browser.close' }) + '\0');
    const timer = setTimeout(() => child.kill(), 5000);
    await exit;
    clearTimeout(timer);
  }
  if (dirname(profile) === home && basename(profile).startsWith('fg-browser-')) {
    rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}
