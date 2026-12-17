// Existing render workflow extension. No network, credentials, or publishing here.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright';
import {checkScenePalette} from './scenepalette-spec.mjs';
const [specPath,outPath]=process.argv.slice(2),s=JSON.parse(fs.readFileSync(specPath,'utf8'));
const errors=checkScenePalette(s);if(errors.length)throw Error(errors.join('; '));
const here=path.dirname(fileURLToPath(import.meta.url)),out=path.dirname(outPath);fs.mkdirSync(out,{recursive:true});
const data=(f,m)=>`data:${m};base64,${fs.readFileSync(path.join(here,f)).toString('base64')}`;
const font=data('fonts/NotoSansJP.ttf','font/ttf'),art=data('assets/scenepalette/clinic-scenes.png','image/png'),logo=data('assets/scenepalette/lantern.png','image/png');
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const palette=s.theme==='lantern'?['#000000','#FFFFFF','#E50914']:['#F3EDE3','#32242E','#B54C42'];
const [bg,fg,accent]=palette;const files={},geometry=[];
const browser=await chromium.launch(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{});
const page=await browser.newPage({viewport:{width:1080,height:1920},deviceScaleFactor:1});
const footer=`<footer><img src="${logo}"><span>シーンパレット｜整体・ストレッチ店のスタッフ育成</span></footer>`;
const illustration=(scene=0)=>`<div class="art" style="background-position:center ${[0,50,100][scene]}%"></div>`;
const label='<div class="disclosure">架空の会話例 / イラストはAI生成</div>';
function html(content,height,extra='') {return `<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:JP;src:url('${font}');font-weight:100 900}*{box-sizing:border-box}body{margin:0;width:1080px;height:${height}px;background:${bg};color:${fg};font-family:JP,sans-serif;overflow:hidden} .series{position:absolute;left:80px;top:228px;font-size:29px;color:#D5B56B;letter-spacing:2px} .rule{position:absolute;left:80px;top:292px;width:66px;height:7px;background:${accent}}.text{position:absolute;left:80px;top:350px;width:810px;font-weight:850;line-height:1.48}.line{white-space:nowrap}.line:last-child{color:${accent}}.art{position:absolute;left:80px;top:650px;width:810px;height:405px;background-image:url('${art}');background-size:cover;border:1px solid #564628;border-radius:24px}footer{position:absolute;left:80px;top:1310px;width:810px;display:flex;align-items:center;gap:14px;font-size:24px;white-space:nowrap}footer img{width:58px;height:58px;object-fit:contain}.disclosure{position:absolute;left:80px;top:1230px;font-size:24px;color:#AAA}.counter{position:absolute;left:80px;top:1180px;font-size:28px;color:#D5B56B}.body{position:absolute;left:80px;top:660px;width:810px;font-size:45px;line-height:1.75}.body p{margin:0 0 30px}.panel{position:absolute;left:80px;top:650px;width:810px;background:#171717;border:2px solid #D5B56B;border-radius:24px;padding:35px;font-size:32px;line-height:1.6}.panel b{color:#D5B56B}.small{font-size:25px;color:#BBB}.cover .series{top:150px}.cover .rule{top:212px}.cover .text{top:260px}.cover .art{top:465px;height:270px}.cover .pain{position:absolute;left:70px;top:790px;width:880px;font-size:86px;font-weight:900;text-align:center;color:${fg}}.cover .disclosure{top:1120px}.cover footer{top:1190px}.card .series{top:88px}.card .rule{top:155px}.card .text{top:200px}.card .body{top:440px;font-size:42px}.card footer{top:1190px}.card .disclosure{top:1125px}.sheet{position:absolute;left:80px;top:285px;width:810px;background:white;color:#222;border-radius:16px;padding:26px;font-size:24px;line-height:1.45}.sheet .field{border-bottom:1px solid #CCC;padding:7px 0}.sheet b{font-size:23px;display:block}.sheet em{font-size:21px;font-style:normal;color:#666}.sheetCta{position:absolute;left:80px;top:1030px;width:810px;font-size:31px;line-height:1.4}.sheetTitle{position:absolute;left:80px;top:190px;font-size:42px;font-weight:800;color:${accent}}${extra}</style>${content}`;}
function text(lines,top){const size=Math.min(76,Math.floor(790/Math.max(...lines.map(x=>[...x].length))));return `<div class="text" style="font-size:${size}px;${top?`top:${top}px`:''}">${lines.map(l=>`<div class="line">${esc(l)}</div>`).join('')}</div>`;}
async function shot(name,content,height=1920,extra=''){
 await page.setViewportSize({width:1080,height});await page.setContent(html(content,height,extra));await page.evaluate(async()=>{await document.fonts.load('850 76px JP');await document.fonts.ready;});
 const bad=await page.evaluate((h)=>[...document.querySelectorAll('.text,.body,.panel,.sheet,.sheetCta,.pain,footer,.series,.disclosure')].flatMap(e=>{const r=e.getBoundingClientRect();const issues=[];if(e.scrollWidth>e.clientWidth+2)issues.push(e.textContent);if(h===1920&&(r.top<192||r.bottom>1440||r.right>918))issues.push('unsafe: '+e.textContent);if(r.bottom>h)issues.push('bottom: '+e.textContent);if(h===1350&&e.classList.contains('body')&&r.bottom>1100)issues.push('body overlaps footer: '+e.textContent);return issues;}),height);
 if (name==='cover.jpg'||name==='cover-b.jpg') {
  const gap=await page.evaluate(()=>document.querySelector('.cover .art').getBoundingClientRect().top-document.querySelector('.cover .text').getBoundingClientRect().bottom);
  if (gap<12) bad.push('insufficient spacing below cover text');
 }
 if(bad.length)throw Error(name+': '+bad.join(' / '));
 await page.screenshot({path:path.join(out,name),type:'jpeg',quality:94});files[name]=crypto.createHash('sha256').update(fs.readFileSync(path.join(out,name))).digest('hex');geometry.push({name,width:1080,height,safe:true});
}
const series=`<div class="series">${esc(s.series)}</div><div class="rule"></div>`;
try{
 // Two cover/first-frame alternatives are review assets, never extra queue items.
 for(const [i,title] of [s.coverTitle,s.alternativeCoverTitle||s.coverTitle].entries()){
  const reelCover=s.type==='reel';
  // Leave room below two lines at the maximum title size on 4:5 covers.
  const coverCss=reelCover?'.cover .series{top:300px}.cover .rule{top:362px}.cover .text{top:400px}.cover .art{top:650px;height:300px}.cover .pain{left:80px;top:1010px;width:810px}.cover .disclosure{top:1230px}.cover footer{top:1310px}':'.cover .text{top:252px;line-height:1.30}.cover .art{top:475px}';
  await shot(i?'cover-b.jpg':'cover.jpg',`<div class="cover">${series}${text(s.hook)}${illustration(s.scene)}<div class="pain" style="font-size:${Math.min(86,Math.floor((reelCover?790:870)/[...title].length))}px">${esc(title)}</div>${label}${footer}</div>`,reelCover?1920:1350,coverCss);
 }
 if(s.type==='reel'){
  let ix=0;
  for(const frame of s.frames){
   const panel=frame.panel?`<div class="panel"><b>${esc(frame.panel.title)}</b><p>${esc(frame.panel.label)}</p><p>${esc(frame.panel.value)}</p><span class="small">記入例・架空のお店 / 項目の説明図</span></div>`:illustration(frame.scene??s.scene);
   await shot(`frame-${ix}.jpg`,series+text(frame.lines)+panel+`<div class="counter">${String(ix+1).padStart(2,'0')} / ${s.frames.length}</div>`+label+footer);ix++;
  }
  await shot('intro-b.jpg',series+text(s.alternativeHook||s.hook)+illustration(s.scene)+label+footer);
  const list=path.join(out,'frames.txt');fs.writeFileSync(list,s.frames.map((f,i)=>`file '${path.resolve(out,`frame-${i}.jpg`)}'\nduration ${f.seconds}\n`).join('')+`file '${path.resolve(out,`frame-${s.frames.length-1}.jpg`)}'\n`);
  const duration=s.frames.reduce((n,f)=>n+f.seconds,0);
  execFileSync('ffmpeg',['-y','-v','error','-f','concat','-safe','0','-i',list,'-t',String(duration),'-r','30','-an','-c:v','libx264','-preset','medium','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',outPath]);
  files['video.mp4']=crypto.createHash('sha256').update(fs.readFileSync(outPath)).digest('hex');fs.unlinkSync(list);
  console.log(JSON.stringify({type:'reel',media:['video.mp4'],duration,coverMs:0,coverFile:'cover.jpg',files,geometry,audio:'silent'}));
 }else if(s.type==='carousel'){
  const media=[];
  for(const [i,slide] of s.slides.entries()){
   const name=`slide-${i+1}.jpg`;media.push(name);
   if(i===0){fs.copyFileSync(path.join(out,'cover.jpg'),path.join(out,name));files[name]=files['cover.jpg'];continue;}
   if(slide.kind==='sheet'){
    const fields=slide.fields.map(([k,v])=>`<div class="field"><b>${esc(k)}</b>${esc(v)}</div>`).join('');
    await shot(name,`<div class="card">${series}<div class="sheetTitle">無料の振り返りシート</div><div class="sheet"><b>記入例・架空のお店</b>${fields}<em>このシートを毎日アプリで回すのがシーンパレット</em></div><div class="sheetCta">DMで「シート」と送ってください。<br>手作業でお送りします。</div>${footer}</div>`,1350);
   }else await shot(name,`<div class="card">${series}${text(slide.lines)}<div class="body">${slide.body.map(t=>`<p>${esc(t)}</p>`).join('')}</div>${label}${footer}</div>`,1350);
  }
  console.log(JSON.stringify({type:'carousel',media,coverFile:'cover.jpg',files,geometry}));
 }else{
  const cover='data:image/jpeg;base64,'+fs.readFileSync(path.join(out,'cover.jpg')).toString('base64');
  await shot('story.jpg',`<img src="${cover}" style="position:absolute;left:80px;top:230px;width:810px;height:1012.5px"><div class="body" style="top:1360px;font-size:28px">${esc(s.storyLine)}</div>`);
  console.log(JSON.stringify({type:'story',media:['story.jpg'],files,geometry}));
 }
}finally{await browser.close();}
