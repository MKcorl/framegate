import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
const script=fileURLToPath(new URL('./preflight.mjs',import.meta.url));
const d=mkdtempSync(join(tmpdir(),'framegate-input-'));
try {
 const playlist=join(d,'untrusted.m3u8');
 writeFileSync(playlist,'#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nhttps://example.invalid/segment.ts\n#EXT-X-ENDLIST\n');
 const list=join(d,'concat.txt');writeFileSync(list,"ffconcat version 1.0\nfile 'missing.mp4'\n");
 const r=spawnSync(process.execPath,[script,'--jsonl','kv-loop-1080p',playlist,list,d],{encoding:'utf8',timeout:15000});
 assert.equal(r.status,2);const records=r.stdout.trim().split(/\r?\n/).map(JSON.parse);
 assert.equal(records.length,3);assert.ok(records.every(x=>!x.passed&&x.findings[0].code==='collector.error'));
 assert.ok(records.slice(0,2).every(x=>/whitelist|not allowed|Invalid data/i.test(x.findings[0].detail)));
 assert.match(records[2].findings[0].detail,/regular file/);
 assert.ok(!r.stdout.includes(d));
 console.log('3/3 input safety checks passed.');
}finally{rmSync(d,{recursive:true,force:true});}
