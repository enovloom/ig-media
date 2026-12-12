export function checkScenePalette(s) {
 const e=[],need=(v,m)=>{if(!v)e.push(m)};
 need(['reel','carousel','story'].includes(s.type),'type');
 need(s.theme==='lantern'||s.theme==='cream','theme');
 need(Array.isArray(s.hook)&&s.hook.length<=2&&s.hook.length>0,'hook: 1-2 lines');
 for(const l of s.hook||[])need([...l].length<=14,'hook: max 14 characters per line');
 need(s.coverTitle&&[...s.coverTitle].length<=12,'cover: max 12 characters');
 need(s.series,'series required');
 if(s.type==='reel'){
  let seconds=0;for(const f of s.frames||[]){need(f.seconds>=1.2,'frame: at least 1.2 seconds');seconds+=f.seconds;need(f.lines?.length>0&&f.lines.length<=2,'frame: 1-2 lines');for(const l of f.lines||[])need([...l].length<=14,'frame: max 14 characters per line');}
  need(seconds>=(s.role==='声かけ'?7:15)&&seconds<=(s.role==='声かけ'?15:30),'duration outside role range');
  need(s.audio==='silent','unlicensed audio must not be added');
 }
 if(s.type==='carousel'){need(s.slides?.length>=5&&s.slides.length<=7,'carousel: 5-7 slides');need(s.slides?.at(-1).kind==='sheet','last slide must show sheet');need(s.slides?.at(-2).lines.join('')==='続かないのは、決めたことが残らないから','penultimate bridge');}
 return e;
}
