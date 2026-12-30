import {spawnSync} from 'node:child_process';
import {existsSync, mkdtempSync, readdirSync, statSync, writeFileSync} from 'node:fs';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const root=dirname(fileURLToPath(import.meta.url));
const core=join(root,'_build/js/debug/build/cmd/main/main.js');
const args=process.argv.slice(2);
const help='node framegate.mjs [--strict-decode] [--evidence] [--quick] <kv-loop-1080p|stock-loop-4k|vertical-ad-1080p|profile.json> <文件或目录> ...\nnode framegate.mjs --demo';
function invoke(bin,argv,options={},allowed=[0]){
  const r=spawnSync(bin,argv,{encoding:'utf8',maxBuffer:16*1024*1024,...options});
  if(r.error || !allowed.includes(r.status)) throw Error(bin+'  '+(r.error?.message||r.stderr||'failed'));
  return r;
}
function main(){
  if(args.length===0||args.includes('--help')){console.log(help);return args.length?0:1}
  if(!process.getBuiltinModule) throw Error('请安装 Node.js 22.3 或更新版本。');
  const demo=args.length===1&&args[0]==='--demo';
  const flags=new Set();
  if(!demo) while(args[0]?.startsWith('--')){
    if(!['--strict-decode','--evidence','--quick'].includes(args[0])||flags.has(args[0])) throw Error(help);
    flags.add(args.shift());
  }
  if(!demo&&args.length<2) throw Error(help);
  for(const tool of ['ffmpeg','ffprobe']) invoke(tool,['-version'],{timeout:10000});
  if(existsSync(join(root,'moon.mod'))) invoke('moon',['build','--target','js'],{cwd:root,timeout:180000});
  if(!existsSync(core)) throw Error('缺少 MoonBit 构建产物，请使用完整运行包或从源码构建。');
  const files=[];
  let contract;
  if(!demo){
    contract=args.shift();
    for(const item of args){
      if(!statSync(item,{throwIfNoEntry:false})?.isDirectory()){files.push(resolve(item));continue}
      const matches=readdirSync(item,{withFileTypes:true}).filter(e=>e.isFile()&&/\.(mp4|m4v|mov|mkv|webm|avi|ts|mpg|mpeg|flv)$/i.test(e.name)).map(e=>resolve(item,e.name)).sort();
      if(!matches.length) throw Error('目录中未找到可检查的视频 '+JSON.stringify(item));
      files.push(...matches);
    }
  }
  const dir=mkdtempSync(resolve('FrameGate-'));
  console.error('输出目录 '+dir);
  if(demo){
    contract=join(dir,'demo.json');
    writeFileSync(contract,JSON.stringify({name:'demo',width:160,height:90,fps:30,duration_min:.99,
      duration_max:1.01,max_bytes:1000000,video_codec:'h264',pixel_format:'yuv420p',
      audio_policy:'forbid',motion_min:.05,seam_max:.015},null,2));
    for(const [file,filter] of [['loop.mp4','if(lt(abs(X-80+48*cos(2*PI*N/29)),24),220,24)'],
      ['still.mp4','24'],['cut.mp4','if(gte(N,15),220,24)']]){
      const out=join(dir,file);
      invoke('ffmpeg',['-v','error','-f','lavfi','-i','color=black:s=160x90:r=30:d=1',
        '-vf',"geq=lum='"+filter+"':cb=128:cr=128",'-c:v','libx264','-pix_fmt','yuv420p',out],{timeout:30000});
      files.push(out);
    }
    flags.add('--evidence');
  }
  const options=['--jsonl','--inputs-stdin'];
  if(flags.has('--strict-decode')) options.push('--strict-decode');
  if(!flags.has('--quick')) options.push('--scan-motion');
  if(flags.has('--evidence')) options.push('--evidence',join(dir,'evidence.jsonl'));
  // Keep source paths only in a separate local manifest. Send the expanded
  // list on stdin so a directory cannot overflow Windows command-line limits.
  writeFileSync(join(dir,'inputs.local.jsonl'),files.map((file,i)=>JSON.stringify({index:i+1,file})).join('\n')+'\n');
  const report=invoke(process.execPath,[join(root,'scripts/preflight.mjs'),...options,contract],
    {input:JSON.stringify(files)},[0,2]);
  if(report.stderr) console.error(report.stderr);
  writeFileSync(join(dir,'results.jsonl'),report.stdout);
  const summary=JSON.parse(invoke(process.execPath,[core,'--summary'],{input:report.stdout}).stdout);
  if(summary?.total!==files.length) throw Error('报告不完整，请检查 results.jsonl。');
  const header='检查参数  '+JSON.stringify([contract.split(/[\\/]/).at(-1),...[...flags].sort()])+'\n';
  writeFileSync(join(dir,'report.txt'),header+summary.text+'\n');
  console.log(summary.text);
  if(demo){
    const rows=report.stdout.trim().split(/\r?\n/).map(JSON.parse);
    if(!rows[0].passed||!rows[1].findings.some(f=>f.code==='frame.motion')||
       !rows[2].findings.some(f=>f.code==='frame.seam')) throw Error('演示结果与预期不符。');
    invoke(process.execPath,[join(root,'scripts/replay.mjs'),join(dir,'evidence.jsonl')]);
    console.log('演示和证据回放完成。静止与断缝两个样本按预期被拒绝。');
    return 0;
  }
  return report.status;
}
try{process.exitCode=main()}catch(e){console.error(e.message);process.exitCode=1}
