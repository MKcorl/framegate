// Exercise the installed JS verification command through a deliberately
// fragmented pipe. A partial record must never be accepted or logged.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
const cli=fileURLToPath(new URL('../_build/js/debug/build/cmd/main/main.js',import.meta.url));
async function verify(bytes,valid){
  const child=spawn(process.execPath,[cli,'--verify-report'],{
    windowsHide:true,stdio:['pipe','pipe','pipe'],timeout:30000
  });
  const done=once(child,'close');
  let stdout='',stderr='';
  child.stdout.setEncoding('utf8').on('data',x=>{stdout+=x});
  child.stderr.setEncoding('utf8').on('data',x=>{stderr+=x});
  child.stdin.write(bytes.subarray(0,1));
  await delay(100);
  assert.equal(stdout,'');
  for(let i=1;i<bytes.length;i+=4093){
    if(!child.stdin.write(bytes.subarray(i,i+4093))) await once(child.stdin,'drain');
  }
  await delay(20);
  assert.equal(stdout,'');
  child.stdin.end();
  const [exit,signal]=await done;
  assert.equal(exit,0);
  assert.equal(signal,null);
  assert.equal(stderr.length,0);
  const reply=JSON.parse(stdout);
  if(valid){
    assert.equal(reply.verified,true);
    assert.deepEqual(reply.report,JSON.parse(bytes.toString('utf8')).report);
  }else{
    assert.equal(reply,null);
  }
}
for(const writer of ['node','native']){
  const url=new URL('./seam-fixtures/'+writer+'-v1.jsonl.gz',import.meta.url);
  const rows=gunzipSync(readFileSync(url)).toString('utf8').trimEnd().split('\n');
  const largest=Buffer.from(rows.reduce((a,b)=>a.length>b.length?a:b).trimEnd());
  assert.ok(largest.length>65536);
  await verify(largest,true);
  await verify(largest.subarray(0,largest.length-1),false);
  console.log('Replay pipe verified',writer,largest.length,'bytes, complete and truncated');
}
