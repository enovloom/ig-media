// Renders every queued post that has a script (scenes.json) but no up-to-date video.
//   node studio/render-queue.mjs        (run from the repository root)
// Looks in queue/ (videos go to media/) and auto/queue/ (videos go to auto/media/).
// For each one it writes <media>/<id>/video.mp4, records <queue>/<id>/render.json, sets the
// cover frame in post.json, and approves the post if it asked for that with "autoApprove".
// Posts that are already published are left alone.
import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const studio = path.join(root, 'studio');
const read = f => fs.readFileSync(f, 'utf8');
const stateFile = path.join(root, 'queue', 'state.json');
const state = fs.existsSync(stateFile) ? JSON.parse(read(stateFile).replace(/^\uFEFF/, '')) : {};
const storyStateFile=path.join(root,'auto/stories/state.json');
const storyState=fs.existsSync(storyStateFile)?JSON.parse(read(storyStateFile).replace(/^\uFEFF/,'')):{};
const held=new Set(fs.existsSync(path.join(root,'auto/hold.json'))?JSON.parse(read(path.join(root,'auto/hold.json'))).hold:[]);
const roots = [['queue', 'media'], ['auto/queue', 'auto/media'], ['auto/stories/queue','auto/stories/media']]
  .map(([q, m]) => ({ queue: path.join(root, q), media: path.join(root, m) }))
  .filter(r => fs.existsSync(r.queue));
const engine = ['template.html', 'render.mjs', 'spec.mjs'].map(f => read(path.join(studio, f))).join('\n');

const rendered = [], failed = [];
for (const { queue, media } of roots) for (const id of fs.readdirSync(queue).sort()) {
  const dir = path.join(queue, id), scenes = path.join(dir, 'scenes.json');
  if (!fs.existsSync(scenes)) continue;
  const currentState=queue.endsWith(path.join('stories','queue'))?storyState:state;
  if (held.has(id)||['published', 'publishing'].includes(currentState[id]?.status)) continue;
  const source = read(scenes);
  let prepared = false, scenepalette = false;
  try { prepared = JSON.parse(source).visualFormat === 'prepared_v1'; scenepalette=JSON.parse(source).visualFormat==='scenepalette_v1'; } catch { /* renderer reports invalid JSON */ }
  const spAssets = ['assets/scenepalette/clinic-scenes.png','assets/scenepalette/lantern.png','fonts/NotoSansJP.ttf'];
  const assetHashes = Object.fromEntries(spAssets.map(f=>[f,crypto.createHash('sha256').update(fs.readFileSync(path.join(studio,f))).digest('hex')]));
  const spEngine=['render-scenepalette.mjs','scenepalette-spec.mjs'].map(f=>read(path.join(studio,f))).join('\n')+spAssets.map(f=>assetHashes[f]).join('');
  const selectedEngine = scenepalette ? spEngine : prepared ? read(path.join(studio, 'render-prepared.mjs')) : engine;
  const hash = crypto.createHash('sha256').update(source + selectedEngine).digest('hex').slice(0, 16);
  const recordFile = path.join(dir, 'render.json');
  const record = fs.existsSync(recordFile) ? JSON.parse(read(recordFile)) : {};
  const video = path.join(media, id, 'video.mp4');
  const oldPost=JSON.parse(read(path.join(dir,'post.json')));
  if (record.hash === hash && !record.error && (oldPost.media||['video.mp4']).every(f=>fs.existsSync(path.join(media,id,f)))) continue;

  console.log(`rendering ${id}`);
  try {
    const out = execFileSync('node', [path.join(studio, scenepalette ? 'render-scenepalette.mjs' : prepared ? 'render-prepared.mjs' : 'render.mjs'), scenes, video], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
    const info = JSON.parse(out.trim().split('\n').pop());
    const postFile = path.join(dir, 'post.json');
    const post = JSON.parse(read(postFile));
    post.type = info.type || 'reel';
    post.media = info.media || ['video.mp4'];
    if(info.coverFile)post.coverFile=info.coverFile;
    post.thumbOffsetMs = info.coverMs;
    if (post.autoApprove) post.approved = true;
    fs.writeFileSync(postFile, JSON.stringify(post, null, 2) + '\n');
    fs.writeFileSync(recordFile, JSON.stringify({ hash, assetHashes: scenepalette ? assetHashes : undefined, duration: info.duration, coverMs: info.coverMs, files:info.files, geometry:info.geometry, audio:info.audio, renderedAt: new Date().toISOString() }, null, 2) + '\n');
    rendered.push(id);
  } catch (e) {
    const msg = String(e.stderr || e.message).trim().slice(0, 2000);
    console.error(`failed ${id}: ${msg}`);
    fs.writeFileSync(recordFile, JSON.stringify({ hash, error: msg, failedAt: new Date().toISOString() }, null, 2) + '\n');
    failed.push(id);
  }
}
console.log(`rendered: ${rendered.join(', ') || 'none'}`);
if (failed.length) { console.log(`failed: ${failed.join(', ')}`); process.exit(1); }
