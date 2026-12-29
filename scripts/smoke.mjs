import {spawnSync} from 'node:child_process';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)), '..');
const d=mkdtempSync(join(tmpdir(),'framegate-smoke-'));
const W=320,H=180,N=300;
function command(exe,args,input){
 const r=spawnSync(exe,args,{input,timeout:180000,maxBuffer:64*1024*1024});
 if(r.error||r.status!==0) throw Error(String(r.error||r.stderr));
 return r.stdout;
}
function render(file,mode){
 const buf=Buffer.alloc(W*H*N);
 for(let n=0;n<N;n++){
   const t=n/N;
   const pos=mode==='static'?40:mode==='broken'?Math.round(40+180*t):Math.round(40+170*(1-Math.cos(2*Math.PI*t))/2);
   for(let y=0;y<H;y++) for(let x=0;x<W;x++){
     buf[(n*H+y)*W+x]=(x>=pos&&x<pos+80&&y>=25&&y<155)?220:28;
   }
 }
 command('ffmpeg',['-v','error','-y','-f','rawvideo','-pix_fmt','gray','-s',W+'x'+H,'-r','30','-i','-','-vf','scale=1920:1080:flags=neighbor,format=yuv420p','-c:v','libx264','-an','-crf','18',file],buf);
}
try{
 for(const mode of ['good','static','broken']){
   const file=join(d,mode+'.mp4'); render(file,mode);
   const r=spawnSync(process.execPath,[join(root,'scripts/preflight.mjs'),'kv-loop-1080p',file],{encoding:'utf8',timeout:180000});
   if(r.error) throw r.error;
   const report=JSON.parse(r.stdout);
   const codes=report.findings.map(x=>x.code);
   const wanted=mode==='good'?true:mode==='static'?codes.includes('frame.motion'):codes.includes('frame.seam');
   if(!wanted || (mode==='good'? r.status!==0:r.status!==2) || report.passed!==(mode==='good')) throw Error(JSON.stringify(report));
   console.log(mode+': '+(report.passed?'PASS':'REJECTED AS EXPECTED')+'; peak='+report.motion_delta+'; seam='+report.seam_delta);
 }
 console.log('3/3 real encoded video smoke cases passed.');
}finally{rmSync(d,{recursive:true,force:true});}
