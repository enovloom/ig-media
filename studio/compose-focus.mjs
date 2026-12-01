// Offline authoring for the focus pilot; publishing still uses reviewed prepared_v1 MP4s.
// node studio/compose-focus.mjs <plan.json> <output.mp4>
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const [planFile, outFile] = process.argv.slice(2);
if (!planFile || !outFile) throw Error('Expected plan.json and output.mp4');
const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
const here = path.dirname(fileURLToPath(import.meta.url));
if (plan.slides?.length !== 5 || plan.slides.some(s => !s.lines?.length || !Number.isFinite(s.seconds) || s.seconds <= 0)) throw Error('Expected five timed slides');
const duration = plan.slides.reduce((n, s) => n + s.seconds, 0);
if (Math.abs(duration - 18) > 0.001) throw Error('This cohort uses 18 seconds');
const esc = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const rich = s => esc(s).replace(/\*([^*]+)\*/g, '<strong>$1</strong>');
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'enovloom-focus-'));
const { chromium } = createRequire(import.meta.url)('playwright');
const browser = await chromium.launch(process.env.CHROMIUM_PATH ? {executablePath: process.env.CHROMIUM_PATH} : {});
const background = 'data:image/png;base64,' + fs.readFileSync(path.join(here, 'assets/focus/desk-background.png')).toString('base64');
const font = 'data:font/ttf;base64,' + fs.readFileSync(path.join(here, 'fonts/NotoSansJP.ttf')).toString('base64');
try {
  const page = await browser.newPage({viewport: {width: 1080, height: 1920}, deviceScaleFactor: 1});
  for (const [i, slide] of plan.slides.entries()) {
    const html = `<!doctype html><meta charset="utf-8"><style>
      @font-face{font-family:NotoJP;src:url('${font}');font-weight:100 900}
      *{box-sizing:border-box}body{margin:0;width:1080px;height:1920px;background:#f3ede3 url('${background}') center/cover no-repeat;font-family:NotoJP,sans-serif;color:#32242e}
      main{position:absolute;left:88px;top:244px;width:844px}
      .brand{font-size:30px;font-weight:700;color:#62585e}.rule{height:5px;width:58px;background:#b85047;margin:28px 0 40px}
      .label{font-size:30px;line-height:1.5;font-weight:700;margin:0 0 32px;color:#62585e}
      .lines{font-size:${slide.fontSize || 86}px;line-height:1.36;font-weight:900;letter-spacing:-1.5px}
      .line{white-space:nowrap}strong{font-weight:900;color:#b54c42}
      .progress{position:absolute;left:88px;top:1334px;display:flex;gap:12px}.progress span{width:49px;height:5px;background:#b8aaa5}.progress .active{background:#b54c42}
      footer{position:absolute;left:88px;top:1371px;background:rgba(249,245,235,.93);padding:10px 14px;font-size:25px;font-weight:700;color:#5d5358}
    </style><main><div class="brand">enovloom / 店長の任せ方</div><div class="rule"></div><p class="label">${esc(slide.label)}</p><div class="lines">${slide.lines.map(t => `<div class="line">${rich(t)}</div>`).join('')}</div></main><div class="progress">${plan.slides.map((_, k) => `<span class="${k <= i ? 'active' : ''}"></span>`).join('')}</div><footer>会話例 / イラストはAI生成</footer>`;
    const htmlFile = path.join(temp, `slide-${i}.html`);
    fs.writeFileSync(htmlFile, html);
    // Render our own in-memory document; it needs no website or local-file URL access.
    await page.setContent(html);
    await page.evaluate(async () => {await document.fonts.load('900 86px NotoJP'); await document.fonts.ready;});
    const overflow = await page.evaluate(() => [...document.querySelectorAll('.line,.label')].filter(e => e.scrollWidth > e.clientWidth || e.getBoundingClientRect().bottom > 1250).map(e => e.textContent));
    if (overflow.length) throw Error(`Slide ${i + 1} text outside safe area: ${overflow.join(' / ')}`);
    await page.screenshot({path: path.join(temp, `slide-${i}.png`)});
  }
} finally { await browser.close(); }
const listFile = path.join(temp, 'frames.txt');
fs.writeFileSync(listFile, plan.slides.map((s, i) => `file '${path.join(temp, `slide-${i}.png`)}'\nduration ${s.seconds}\n`).join('') + `file '${path.join(temp, 'slide-4.png')}'\n`);
fs.mkdirSync(path.dirname(path.resolve(outFile)), {recursive: true});
const pilotAudio = path.join(here, 'prepared/2026-11-30-1200_studio_kakunin.mp4');
execFileSync('ffmpeg', ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', listFile, '-i', pilotAudio, '-map', '0:v:0', '-map', '1:a:0', '-t', '18', '-r', '30', '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart', outFile], {stdio: ['ignore', 'pipe', 'pipe']});
const probe = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_format', '-show_streams', '-of', 'json', outFile], {encoding: 'utf8'}));
if (Math.abs(Number(probe.format.duration) - duration) > .1) throw Error('Rendered duration differs from plan');
console.log(JSON.stringify({duration, coverMs: 0, previewDirectory: temp}));
