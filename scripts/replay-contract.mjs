// Exercise both real readers on both writers' first public field record.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const [exe, folder] = process.argv.slice(2).map(x => resolve(x));
const replay = fileURLToPath(new URL('./replay.mjs', import.meta.url));
const readers = {native: [exe, '--replay'], js: [process.execPath, replay]};

function encode(record) {
  const digest = createHash('sha256').update(JSON.stringify(record)).digest('hex');
  return JSON.stringify({...record, digest});
}

const temp = mkdtempSync(join(tmpdir(), 'framegate-replay-schema-'));
try {
  const sample = join(temp, 'case.jsonl');
  for (const writer of ['native', 'js']) {
    const file = join(folder, writer === 'native' ? 'evidence.jsonl' : 'js-evidence.jsonl');
    const line = readFileSync(file, 'utf8').split(/\r?\n/, 1)[0];
    const {digest, ...record} = JSON.parse(line);
    assert.equal(record.strictDecode, true);
    assert.equal(record.index, 1);
    const {strictDecode, ...without} = record;
    // A permissive JSON.parse would discard these earlier duplicate fields,
    // leaving exactly the record whose original checksum was valid.
    const duplicate = line.replace('"version":', '"version":0,"version":');
    const nested = line.replace('"data":{', '"data":{"prof\\u0069le":false,');
    for (const altered of [duplicate, nested]) {
      assert.notEqual(altered, line);
      assert.deepEqual(JSON.parse(altered), {...record, digest});
    }
    const valid = {original: line, spaced: ' ' + line + ' ', disabled: encode({...record, strictDecode: false})};
    // Give type errors a matching digest so a checksum failure cannot mask a missing schema check.
    const invalid = {duplicate, nested, missing: encode(without), number: encode({...record, strictDecode: 1}),
      text: encode({...record, strictDecode: 'true'}), nil: encode({...record, strictDecode: null})};
    for (const [reader, [cmd, arg]] of Object.entries(readers)) {
      for (const [name, input] of Object.entries({...valid, ...invalid})) {
        const ok = Object.hasOwn(valid, name);
        writeFileSync(sample, input + '\n');
        const p = spawnSync(cmd, [arg, sample], {encoding: 'utf8', timeout: 30000});
        assert.ifError(p.error);
        assert.equal(p.status, ok ? 0 : 2, writer + '/' + reader + '/' + name + ' ' + p.stderr);
        if (ok) assert.deepEqual(JSON.parse(p.stdout), {index: 1, verified: true, passed: record.report.passed});
        else assert.equal(p.stdout, '');
      }
      console.log('FRAMEGATE_SCHEMA ' + JSON.stringify({writer, reader, accepted: Object.keys(valid),
        rejected: Object.keys(invalid)}));
    }
  }
} finally {
  rmSync(temp, {recursive: true, force: true});
}
