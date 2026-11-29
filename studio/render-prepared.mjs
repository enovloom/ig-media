// Preserve an already reviewed video through the normal render/approval pipeline.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
const [specPath, outputPath] = process.argv.slice(2);
if (!specPath || !outputPath) throw Error('Expected scenes.json and output.mp4');
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const p = spec.prepared;
if (spec.visualFormat !== 'prepared_v1' || !p ||
    !/^[A-Za-z0-9_-]+\.mp4$/.test(p.file) || !/^[a-f0-9]{64}$/.test(p.sha256)) {
  throw Error('Invalid prepared video reference');
}
const source = path.join(path.dirname(fileURLToPath(import.meta.url)), 'prepared', p.file);
const bytes = fs.readFileSync(source);
if (crypto.createHash('sha256').update(bytes).digest('hex') !== p.sha256) {
  throw Error('Prepared video checksum mismatch');
}
const probe = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-show_format', '-of', 'json', source], {encoding:'utf8'}));
const video = probe.streams.filter(s => s.codec_type === 'video');
const duration = Number(probe.format.duration);
if (video.length !== 1 || video[0].codec_name !== 'h264' || video[0].width !== 1080 ||
    video[0].height !== 1920 || !Number.isFinite(duration) || duration < 12 || duration > 40 ||
    !Number.isFinite(p.coverMs) || p.coverMs < 0 || p.coverMs >= duration * 1000) {
  throw Error('Prepared video format or cover is invalid');
}
fs.mkdirSync(path.dirname(path.resolve(outputPath)), {recursive:true});
fs.copyFileSync(source, outputPath);
console.log(JSON.stringify({duration, coverMs:p.coverMs}));
