import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
const d=mkdtempSync(join(tmpdir(),'framegate-batch-'));
function invoke(args){return spawnSync(process.execPath,[script,...args],{encoding:'utf8',timeout:30000});}
try {
 const missing=[join(d,'missing-one.mp4'),join(d,'missing two.mp4')];
 let r=invoke(['--jsonl','kv-loop-1080p',...missing]);
 assert.equal(r.status,2);
 const records=r.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.deepEqual(records.map(x=>x.file),['missing-one.mp4','missing two.mp4']);
 assert.ok(records.every(x=>!x.passed&&x.findings[0].code==='collector.error'));
 assert.equal(r.stderr,'');
 const bad=join(d,'bad.json');writeFileSync(bad,'{broken');
 r=invoke(['--jsonl',bad,missing[0]]);assert.equal(r.status,1);assert.match(r.stderr,/Invalid profile/);
 const nil=join(d,'null.json');writeFileSync(nil,'null');
 r=invoke([nil,missing[0]]); assert.equal(r.status,1);assert.match(r.stderr,/Profile must be a JSON object/);
 r=invoke(['--jsonl']);assert.equal(r.status,1);assert.match(r.stderr,/Usage:/);
 const dup=join(d,'duplicate.json');writeFileSync(dup,'{"name":"a","name":"b"}');
 r=invoke([dup,missing[0]]);assert.equal(r.status,1);assert.match(r.stderr,/Invalid profile/);
 r=invoke(['not-a-profile',missing[0]]);assert.equal(r.status,1);assert.match(r.stderr,/Unknown profile/);
 const empty=join(d,'empty.json');writeFileSync(empty,'{}');
 r=invoke([empty,missing[0]]);assert.equal(r.status,1);assert.match(r.stderr,/Malformed custom profile/);
 console.log('7/7 batch and profile error contract checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
