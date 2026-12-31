import {createReadStream} from 'node:fs';
import {execFile} from 'node:child_process';
import {isDeepStrictEqual} from 'node:util';
import {fileURLToPath} from 'node:url';
const cli=fileURLToPath(new URL('../_build/js/debug/build/cmd/main/main.js',import.meta.url));
const files=process.argv.slice(2);
if(files.length!==1){console.error('Usage: node scripts/replay.mjs evidence.jsonl');process.exit(1)}
let count=0, previous=0, failed=false;
// Keep one interpreter per record, with no automatic retries. Wait for the
// complete response and zero exit status. Never print a path or raw stderr.
function verifyLine(line,index){
  return new Promise((resolve,reject)=>{
    let writeError;
    const child=execFile(process.execPath,[cli,'--verify-report'],{
      encoding:'utf8',timeout:30000,maxBuffer:16*1024*1024,windowsHide:true
    },(error,stdout,stderr)=>{
      if(!error && !writeError) return resolve(stdout);
      const code=writeError?.code ?? error?.code;
      const reason=String(code).match(/^(?:[A-Z_0-9]{1,50})$/)?.[0] ?? 'UNKNOWN';
      const category=stderr.match(/\b(EAGAIN|EPIPE|ENOENT|ENOMEM|EMFILE|ENFILE|ERR_BUFFER_TOO_LARGE|ERR_MODULE_NOT_FOUND|MODULE_NOT_FOUND)\b/)?.[1] ?? 'other';
      const signal=error?.signal?.match(/^SIG[A-Z]+$/)?.[0] ?? 'none';
      reject(new Error('Core replay failed at record '+index+
        ' bytes='+Buffer.byteLength(line)+' code='+reason+' signal='+signal+' class='+category));
    });
    child.stdin.on('error',e=>{writeError=e});
    child.stdin.end(line,'utf8');
  });
}
// Only LF and CRLF delimit JSON Lines. U+2028 and U+2029 may appear
// inside strings. Limit buffered input before parsing the record.
async function* records(file){
  const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
  let rest='';
  for await(const chunk of createReadStream(file)){
    const text=rest+decoder.decode(chunk,{stream:true});
    let start=0, end;
    while((end=text.indexOf('\n',start))!==-1){
      yield text.slice(start,end);
      start=end+1;
    }
    rest=text.slice(start);
    if(rest.length>4_000_000) throw new Error('Oversized evidence record');
  }
  rest+=decoder.decode();
  if(rest.length) yield rest;
}
try{
  for await(const line of records(files[0])){
    if(line.length>4_000_000) throw new Error('Oversized evidence record');
    const record=JSON.parse(line);
    if(![1,2].includes(record.version) || !Number.isSafeInteger(record.index) || record.index<=previous) throw new Error('Invalid schema or ordering');
    previous=record.index;
    // Require a matching build. Older JS cores did not check the digest.
    const verified=JSON.parse(await verifyLine(line,record.index));
    if(verified==='checksum mismatch') throw new Error('Evidence checksum mismatch');
    if(verified?.verified!==true) throw new Error('Invalid evidence, duplicate key or outdated core');
    const report=verified.report;
    if(!isDeepStrictEqual(report,record.report)) throw new Error('Recorded decision differs from replay');
    console.log(JSON.stringify({index:record.index,verified:true,passed:record.report.passed}));
    count++;
  }
  if(!count) throw new Error('No replayable evidence records');
}catch(e){console.error('Replay rejected: '+e.message);failed=true;}
process.exitCode=failed?2:0;
