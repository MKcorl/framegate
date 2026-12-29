import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {basename, resolve, dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)), '..');
const usage='Usage: node scripts/preflight.mjs <kv-loop-1080p|vertical-ad-1080p|stock-loop-4k|profile.json> <video> [more videos...]';
if(process.argv.length < 4){console.error(usage);process.exit(1)}
const spec=process.argv[2];
let profile=spec;
if(spec.endsWith('.json')) profile=JSON.parse(readFileSync(spec,'utf8'));
const loop=typeof profile==='object' ? profile.motion_min>0||profile.seam_max>0 : ['kv-loop-1080p','stock-loop-4k'].includes(profile);
function run(bin,args,options={}){
  const r=spawnSync(bin,args,{timeout:180000,maxBuffer:16*1024*1024,...options});
  if(r.error || r.status!==0) throw new Error(bin+': '+(r.error?.message||String(r.stderr).trim().slice(0,300)));
  return r.stdout;
}
function collect(file){
  const probe=JSON.parse(run('ffprobe',['-v','error','-count_frames','-show_streams','-show_format','-print_format','json',file]));
  let frames=[];
  if(loop){
    const tracks=probe.streams.filter(s=>s.codec_type==='video');
    if(tracks.length===1){
      const count=Number(tracks[0].nb_read_frames);
      if(Number.isSafeInteger(count)&&count>=3&&count<1e8){
        const inds=[...new Set([0,Math.floor((count-1)/4),Math.floor((count-1)/2),Math.floor(3*(count-1)/4),count-1])];
        const filt="select="+inds.map(i=>"eq(n\\,"+i+")").join("+")+",scale=32:18,format=gray";
        const data=run('ffmpeg',['-v','error','-i',file,'-map','0:v:0','-vf',filt,'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','-']);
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
    pix_fmt:s.pix_fmt,avg_frame_rate:s.avg_frame_rate,r_frame_rate:s.r_frame_rate,
    tags:s.tags?.rotate?{rotate:s.tags.rotate}:undefined, side_data_list:s.side_data_list?.map(x=>({rotation:x.rotation}))
  }))};
  return {profile,probe:safeProbe,frames};
}
let fail=false;
for(const file of process.argv.slice(3)){
  try {
    const data=collect(resolve(file));
    const report=JSON.parse(run(process.execPath,[join(root,'_build/js/debug/build/cmd/main/main.js')],{input:JSON.stringify(data),encoding:'utf8'}));
    console.log(JSON.stringify({file:basename(file),...report},null,2));
    if(!report.passed) fail=true;
  }catch(e){
    console.error(JSON.stringify({file:basename(file),passed:false,findings:[{code:'collector.error',level:'error',detail:e.message}]}));fail=true;
  }
}
process.exitCode=fail?2:0;
