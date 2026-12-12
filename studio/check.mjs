// Checks one or more reel scripts without rendering them.
//   node studio/check.mjs queue/<id>/scenes.json [...]
import fs from 'node:fs';
import { checkSpec } from './spec.mjs';
import { checkScenePalette } from './scenepalette-spec.mjs';

let bad = 0;
for (const file of process.argv.slice(2)) {
  let problems;
  try { const spec=JSON.parse(fs.readFileSync(file, 'utf8')); problems = spec.visualFormat === 'scenepalette_v1' ? checkScenePalette(spec) : checkSpec(spec); }
  catch (e) { problems = ['cannot read: ' + e.message]; }
  if (problems.length) { bad++; console.log(`NG ${file}\n- ${problems.join('\n- ')}`); }
  else console.log(`OK ${file}`);
}
process.exit(bad ? 1 : 0);
