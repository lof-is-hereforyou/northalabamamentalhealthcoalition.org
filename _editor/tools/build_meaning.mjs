// Turns every passage of the minutes into numbers the "search by meaning" button compares.
// Usage: node build_vectors.mjs <stay-informed/search folder>
// Writes meaning/passages.json (one [id, text hash] per passage) and meaning/passages.bin (384 small numbers per passage, same order).
import { existsSync, readFileSync as read, writeFileSync as write } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { pathToFileURL } from 'node:url';
const [src] = process.argv.slice(2);
(0, eval)(read(src + '/search-engine.js', 'utf8'));
const S = globalThis.NAMHCSearch, ix = S.build(JSON.parse(read(src + '/minutes.json', 'utf8')), []);
const eng = await import(pathToFileURL(src + '/meaning/engine.js'));
eng.initSync({ module: gunzipSync(read(src + '/meaning/model.bin')) });
// Passages that have not changed since the last run are kept, so a new month takes seconds.
const old = {}; let oldBytes = null, fresh = 0;
if (existsSync(src + '/meaning/passages.bin')) {
  oldBytes = new Int8Array(new Uint8Array(read(src + '/meaning/passages.bin')).buffer);
  JSON.parse(read(src + '/meaning/passages.json', 'utf8')).forEach((r, i) => { old[r.join(' ')] = i; });
}
const rows = [], bytes = new Int8Array(ix.passages.length * 384);
ix.passages.forEach((p, i) => {
  const text = S.meaningText(p), row = [p.id, S.hash(text)], was = old[row.join(' ')];
  rows.push(row);
  if (was !== undefined) { bytes.set(oldBytes.subarray(was * 384, (was + 1) * 384), i * 384); return; }
  const v = eng.embed(text); fresh++;
  for (let k = 0; k < 384; k++) bytes[i * 384 + k] = Math.max(-127, Math.min(127, Math.round(v[k] * 360)));
});
write(src + '/meaning/passages.json', JSON.stringify(rows)); write(src + '/meaning/passages.bin', bytes);
console.log(rows.length + ' passages, ' + fresh + ' new or changed');
