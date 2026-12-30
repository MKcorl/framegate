import {createHash} from 'node:crypto';
import {createReadStream} from 'node:fs';
import {createInterface} from 'node:readline';
import {spawnSync} from 'node:child_process';
import {isDeepStrictEqual} from 'node:util';
import {fileURLToPath} from 'node:url';
const cli=fileURLToPath(new URL('../_build/js/debug/build/cmd/main/main.js',import.meta.url));
const files=process.argv.slice(2);
if(files.length!==1){console.error('Usage: node scripts/replay.mjs evidence.jsonl');process.exit(1)}
let count=0, previous=0, failed=false;
try{
  for await(const line of createInterface({input:createReadStream(files[0]),crlfDelay:Infinity})){
    if(line.length>4_000_000) throw new Error('Oversized evidence record');
    const {digest,...record}=JSON.parse(line);
    if(![1,2].includes(record.version) || !Number.isSafeInteger(record.index) || record.index<=previous) throw new Error('Invalid schema or ordering');
    previous=record.index;
    const hash=createHash('sha256').update(JSON.stringify(record)).digest('hex');
    if(hash!==digest) throw new Error('Evidence checksum mismatch');
    // Send the unmodified JSON to MoonBit so duplicate keys remain detectable.
    const r=spawnSync(process.execPath,[cli,'--replay-report'],{input:line,encoding:'utf8',timeout:30000,maxBuffer:16*1024*1024});
    if(r.error||r.status!==0) throw new Error('Core replay failed');
    const report=JSON.parse(r.stdout);
    if(report===null) throw new Error('Invalid evidence or duplicate key');
    if(!isDeepStrictEqual(report,record.report)) throw new Error('Recorded decision differs from replay');
    console.log(JSON.stringify({index:record.index,verified:true,passed:record.report.passed}));
    count++;
  }
  if(!count) throw new Error('No replayable evidence records');
}catch(e){console.error('Replay rejected: '+e.message);failed=true;}
process.exitCode=failed?2:0;
