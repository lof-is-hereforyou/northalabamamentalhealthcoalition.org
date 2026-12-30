/* "Search by meaning": loaded and run only when a visitor presses the button.
   A small open-source AI model (Ternlight, MIT licence, meaning/LICENSE.txt) turns the search
   into numbers on the visitor's own device and compares them with the passages, which were
   prepared ahead by _editor/tools/build_meaning.mjs. It writes no text; it only picks passages. */
(function () {
  'use strict';
  var DIM = 384, base = document.currentScript.src.replace(/[^/]*$/, '') + 'meaning/', ready = null;

  function get(file) { return fetch(base + file).then(function (r) { if (!r.ok) throw new Error(file); return r; }); }

  function model(progress) {
    return Promise.all([import(base + 'engine.js'), get('model.bin')]).then(function (got) {
      var reader = got[1].body.getReader(), parts = [], n = 0;
      function pump() {
        return reader.read().then(function (x) {
          if (x.done) return new Blob(parts);
          parts.push(x.value); n += x.value.length; progress(n);
          return pump();
        });
      }
      return pump().then(function (blob) {
        return new Response(blob.stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
      }).then(function (bytes) { return got[0].default({ module_or_path: bytes }); }).then(function () { return got[0]; });
    });
  }

  function load(ix, progress) {
    if (ready) return ready;
    ready = Promise.all([
      model(progress),
      get('passages.json').then(function (r) { return r.json(); }),
      get('passages.bin').then(function (r) { return r.arrayBuffer(); })
    ]).then(function (got) {
      var eng = got[0], nums = new Int8Array(got[2]), at = {};
      got[1].forEach(function (row, i) { at[row[0] + ' ' + row[1]] = i; });
      var vecs = ix.passages.map(function (p) {
        if (!p.parts.length) return null;
        var text = NAMHCSearch.meaningText(p), i = at[p.id + ' ' + NAMHCSearch.hash(text)];
        var v = i === undefined ? eng.embed(text) : nums.subarray(i * DIM, (i + 1) * DIM);  // new minutes: work it out here
        var s = 0; for (var k = 0; k < DIM; k++) s += v[k] * v[k];
        return { v: v, len: Math.sqrt(s) || 1 };
      });
      return { embed: eng.embed, vecs: vecs };
    });
    ready.catch(function () { ready = null; });  // let the visitor try again
    return ready;
  }

  // Up to 5 passages closest in meaning, one per section, leaving out what skip() names.
  function find(ix, query, skip, progress) {
    return load(ix, progress).then(function (m) {
      var q = m.embed(query), scored = [], out = [], seen = {}, best = 0;
      m.vecs.forEach(function (x, i) {
        if (!x) return;
        var s = 0; for (var k = 0; k < DIM; k++) s += x.v[k] * q[k];
        s /= x.len; best = Math.max(best, s); scored.push([s, ix.passages[i]]);
      });
      scored.sort(function (a, b) { return b[0] - a[0]; });
      scored.some(function (x) {
        var key = x[1].mi + '/' + x[1].si;
        if (x[0] < 0.33 || x[0] < best * 0.7) return true;
        if (!seen[key] && !skip(x[1])) { seen[key] = 1; out.push({ passage: x[1], more: 0, score: x[0] }); }
        return out.length === 5;
      });
      return out;
    });
  }

  window.NAMHCMeaning = { find: find, works: typeof WebAssembly === 'object' && typeof DecompressionStream === 'function', isLoaded: function () { return !!ready; } };
})();
