import {spawnSync} from 'node:child_process';
import {readFileSync, statSync, openSync, closeSync, writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {basename, resolve, dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)), '..');
const usage='Usage: node scripts/preflight.mjs [--jsonl] [--strict-decode] [--scan-motion] [--evidence output.jsonl] <kv-loop-1080p|vertical-ad-1080p|stock-loop-4k|profile.json> <video> [more videos...]';
const args=process.argv.slice(2);
let jsonl=false, strictDecode=false, scanMotion=false, inputList=false, evidencePath;
while(args[0]?.startsWith('--')){
  const flag=args.shift();
  if(flag==='--jsonl' && !jsonl) jsonl=true;
  else if(flag==='--inputs-stdin' && !inputList) inputList=true;
  else if(flag==='--scan-motion' && !scanMotion) scanMotion=true;
  else if(flag==='--strict-decode' && !strictDecode) strictDecode=true;
  else if(flag==='--evidence' && evidencePath===undefined && args[0] && !args[0].startsWith('--')) evidencePath=args.shift();
  else {console.error(usage);process.exit(1)}
}
if(inputList){
  try{
    const input=JSON.parse(readFileSync(0,'utf8'));
    if(args.length!==1 || !Array.isArray(input) || !input.length ||
       !input.every(f=>typeof f==='string'&&f.length>0)) throw Error(usage);
    for(const file of input) args.push(file);
  }catch{console.error(usage);process.exit(1)}
}
if(args.length < 2){console.error(usage);process.exit(1)}
const [spec,...files]=args;
let profile=spec, profileRaw=JSON.stringify(spec);
try {
  if(spec.endsWith('.json')) { profileRaw=readFileSync(spec,'utf8'); profile=JSON.parse(profileRaw); }
  if(typeof profile==='object' && (!profile || Array.isArray(profile))) throw new Error('Profile must be a JSON object');
} catch(e) { console.error('Invalid profile: '+e.message); process.exit(1); }
// Ask the same MoonBit parser and validator before opening any media.
// Embed the original profile text to preserve duplicate-key rejection.
try {
  const initial=JSON.parse(run(process.execPath,[join(root,'_build/js/debug/build/cmd/main/main.js')],{input:'{"profile":'+profileRaw+'}',encoding:'utf8'}));
  const invalid=initial.findings.find(f=>f.code.startsWith('profile.')||f.code.startsWith('input.'));
  if(invalid) throw new Error(invalid.detail);
} catch(e) { console.error('Invalid profile: '+e.message); process.exit(1); }
const loop=typeof profile==='object' ? profile.motion_min>0||profile.seam_max>0 : ['kv-loop-1080p','stock-loop-4k'].includes(profile);
function run(bin,args,options={}){
  const r=spawnSync(bin,args,{timeout:180000,maxBuffer:16*1024*1024,...options});
  if(r.error || r.status!==0) throw new Error(bin+': '+(r.error?.message||String(r.stderr).trim().slice(0,300)));
  return r.stdout;
}
// Limit untrusted media inspection to common self-contained containers and local file I/O.
const inputFlags=['-protocol_whitelist','file,pipe','-format_whitelist','mov,matroska,avi,mpegts,mpeg,flv'];
// Some containers (notably Matroska) omit stream.duration. Measure the
// presentation span in integer ticks, independent of packet decoding order.
function pictureDuration(file, track, usePackets=false){
  if(!usePackets && track.duration != null && track.duration !== 'N/A') return track.duration;
  const [num,den] = (track.time_base ?? '').split('/').map(Number);
  if(![num,den].every(n=>Number.isSafeInteger(n) && n>0)) return null;
  const {packets} = JSON.parse(run('ffprobe',[
    '-v','error',...inputFlags,'-select_streams',String(track.index),
    '-show_entries','packet=pts,duration','-of','json',file
  ]));
  if(!packets?.length) return null;
  let start=Infinity, end=-Infinity;
  for(const {pts,duration} of packets){
    if(!Number.isSafeInteger(pts) || !Number.isSafeInteger(duration) ||
       duration<=0 || !Number.isSafeInteger(pts+duration)) return null;
    start=Math.min(start,pts);
    end=Math.max(end,pts+duration);
  }
  const ticks=(end-start)*num;
  return Number.isSafeInteger(ticks) ? ticks/den : null;
}
function frameCounts(file,track,decoded){
  const declared=track.nb_frames;
  if(declared==null||declared==='N/A') return undefined;
  const counts={declared,decoded:decoded??null};
  // Stream-copy edits can include discard-only pre-roll in nb_frames.
  // Never infer this explanation from a short decode alone.
  if(Number(declared)>Number(decoded)){
    const {packets}=JSON.parse(run('ffprobe',['-v','error',...inputFlags,
      '-select_streams',String(track.index),'-show_entries','packet=flags','-of','json',file]));
    counts.packets=packets?.length??0;
    counts.discarded=packets?.filter(p=>p.flags?.includes('D')).length??0;
  }
  return counts;
}
function collect(file){
  if(!statSync(file).isFile()) throw new Error('Input is not a regular file');
  const countFrames=(loop||strictDecode) && !(loop&&scanMotion);
  const probe=JSON.parse(run('ffprobe',['-v','error',...inputFlags,...(countFrames?['-count_frames']:[]),'-show_streams','-show_format','-print_format','json',file]));
  // Optional integrity check decodes the complete video and audio without producing media.
  if(strictDecode) run('ffmpeg',['-v','error','-xerror',...inputFlags,'-i',file,'-map','0:v','-map','0:a?','-f','null','-']);
  const tracks=probe.streams.filter(s=>s.codec_type==='video'&&s.disposition?.attached_pic!==1);
  const picture=tracks.length===1 ? tracks[0] : undefined;
  let frames=[], scan;
  if(loop && picture && scanMotion){
    const raw=run('ffmpeg',['-v','error','-xerror',...inputFlags,'-i',file,
      '-map','0:'+picture.index,'-vf','scale=160:90:flags=area,format=gray',
      '-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','-'],{maxBuffer:32*1024*1024});
    const result=JSON.parse(run(process.execPath,
      [join(root,'_build/js/debug/build/cmd/main/main.js'),'--scan-gray'],{input:raw}));
    if(result){
      const {frames:selected,...trace}=result.witness;
      frames=selected;
      scan={...trace,width:160,height:90,...result.stats};
    }
  }else if(loop){
    if(picture){
      const count=Number(picture.nb_read_frames);
      if(Number.isSafeInteger(count)&&count>=3&&count<1e8){
        const inds=[...new Set([0,Math.floor((count-1)/4),Math.floor((count-1)/2),Math.floor(3*(count-1)/4),count-1])];
        const filt="select="+inds.map(i=>"eq(n\\,"+i+")").join("+")+",scale=32:18,format=gray";
        const data=run('ffmpeg',['-v','error',...inputFlags,'-i',file,'-map','0:'+picture.index,'-vf',filt,'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','-']);
        const n=32*18;
        if(data.length===n*inds.length){
          frames=inds.map((_,i)=>Array.from(data.subarray(i*n,(i+1)*n)));
        }
      }
    }
  }
  // Drop unneeded file names, vendor metadata and tags other than rotation.
  const safeProbe={format:{duration:probe.format?.duration,size:probe.format?.size},streams:(probe.streams||[]).map(s=>({
    codec_type:s.codec_type, codec_name:s.codec_name, width:s.width,height:s.height,
    duration:s===picture ? pictureDuration(file,s) : undefined,
    packet_duration:s===picture && (strictDecode||scan) && (s.nb_frames==null||s.nb_frames==='N/A')
      && s.duration!=null && s.duration!=='N/A' ? pictureDuration(file,s,true) : undefined,
    frame_count:s===picture && (countFrames||scan)
      ? frameCounts(file,s,scan?.count??s.nb_read_frames) : undefined,
    pix_fmt:s.pix_fmt,sample_aspect_ratio:s.sample_aspect_ratio,avg_frame_rate:s.avg_frame_rate,r_frame_rate:s.r_frame_rate,
    channels:s.channels,sample_rate:s.sample_rate,disposition:{attached_pic:s.disposition?.attached_pic},
    tags:s.tags?.rotate?{rotate:s.tags.rotate}:undefined, side_data_list:s.side_data_list?.map(x=>({rotation:x.rotation}))
  }))};
  if(scan && scan.count>=4) safeProbe.second_delta=scan.second_delta;
  return {profile,probe:safeProbe,frames,scan};
}
let evidenceFd;
if(evidencePath!==undefined){
  try { evidenceFd=openSync(evidencePath,'wx'); }
  catch(e){ console.error('Cannot create evidence file: '+e.code); process.exit(1); }
}
let fail=false;
let evidenceFailure=false;
for(const [index,file] of files.entries()){
  try {
    const data=collect(resolve(file));
    const decision=JSON.parse(run(process.execPath,[join(root,'_build/js/debug/build/cmd/main/main.js'),'--versioned-audit'],{input:JSON.stringify(data),encoding:'utf8'}));
    if(decision.version!==2 || typeof decision.result!=='string') throw Error('Rebuild the matching MoonBit JS core');
    const report=JSON.parse(decision.result);
    if(evidenceFd!==undefined){
      const record={version:decision.version,index:index+1,data,report,strictDecode};
      const digest=createHash('sha256').update(JSON.stringify(record)).digest('hex');
      try { writeFileSync(evidenceFd,JSON.stringify({...record,digest})+'\n'); }
      catch(e){ evidenceFailure=true; throw new Error('Evidence write failed: '+e.code); }
    }
    console.log(JSON.stringify({file:basename(file),...report,scan:data.scan},null,jsonl?0:2));
    if(!report.passed) fail=true;
  }catch(e){
    const report={file:basename(file),passed:false,findings:[{code:'collector.error',level:'error',detail:String(e.message).replaceAll(resolve(file),basename(file))}]};
    // In JSONL mode every input has exactly one record on stdout, including failures.
    (jsonl?console.log:console.error)(JSON.stringify(report)); fail=true;
  }
}
if(evidenceFd!==undefined) closeSync(evidenceFd);
if(evidenceFailure) console.error('Evidence export incomplete');
process.exitCode=fail?2:0;
