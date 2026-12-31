/* Ranked word search for the coalition minutes. Plain JavaScript, no libraries,
   nothing leaves the visitor's device. explorer.js draws the results.
   - cuts each section into passages of about 100 words
   - matches whole words and their common endings (house, housing), not letters inside words
   - also looks for the words synonyms.json lists as meaning the same, at a lower weight
   - puts the passages that best cover the search first (BM25 ranking) */
(function (root) {
  'use strict';
  var STOP = {};
  ("a an the of and or to in on at by from with as is are was were be been being do does did how what when where who whom which why my our we you your they them their he she his her it its i me us that this these those there here can could would should will may might am has have had if but not no so than then about into out up over get gets getting got go going for any some someone somebody anyone people person want wants need needs tonight " +
   "won't can't don't doesn't isn't").split(' ').forEach(function (w) { STOP[w] = 1; });
  var SYN = 0.55, GUESS = 0.5;

  function norm(s) { return s.toLowerCase().replace(/[’‘]/g, "'"); }
  function stem(w) {
    w = w.replace(/'s?$/, '').replace(/'/g, '');
    if (w.length <= 3 || /\d/.test(w)) return w;
    if (/ies$/.test(w) && w.length > 4) w = w.slice(0, -3) + 'y';
    else if (/(ss|sh|ch|x|z)es$/.test(w)) w = w.slice(0, -2);
    else if (/s$/.test(w) && !/(ss|us|is)$/.test(w)) w = w.slice(0, -1);
    var m = /^(.{3,})(ing|ed)$/.exec(w);
    if (m && /[aeiouy]/.test(m[1]) && !/eed$/.test(w)) {
      w = m[1];
      if (/([bdfgmnprt])\1$/.test(w)) w = w.slice(0, -1);
    }
    return w.length > 4 ? w.replace(/e$/, '') : w;
  }
  function words(s) { return norm(s).match(/[a-z0-9]+(?:'[a-z]+)*/g) || []; }
  function stems(s) { return words(s).map(stem); }

  function pieces(text) {  // a very long paragraph is cut between sentences
    if (text.split(' ').length <= 140) return [text];
    var out = [], cur = '';
    text.split(/([.!?]["”)]?\s+)/).reduce(function (a, x, i) {
      if (i % 2) a[a.length - 1] += x; else if (x) a.push(x);
      return a;
    }, []).forEach(function (s) {
      if (cur && (cur + s).split(' ').length > 100) { out.push(cur.trim()); cur = s; } else cur += s;
    });
    if (cur.trim()) out.push(cur.trim());
    return out;
  }

  function build(data, synonyms) {
    var passages = [], df = Object.create(null), total = 0;
    data.meetings.forEach(function (m, mi) {
      m.sections.forEach(function (s, si) {
        var cur = null, n = 0;
        function flush() { if (cur) passages.push(cur); cur = null; n = 0; }
        function start(p) { cur = { id: m.date + '/s' + (si + 1) + '/p' + (p + 1), mi: mi, si: si, date: m.date, heading: s.heading, parts: [] }; }
        s.text.forEach(function (t, pi) {
          var ps = pieces(t);
          ps.forEach(function (x, k) {
            var w = x.split(' ').length;
            if (n && n + w > 110) flush();
            if (!cur) start(pi);
            cur.parts.push({ t: x, k: s.k ? s.k.charAt(pi) : 'p', cutBefore: k > 0, cutAfter: k < ps.length - 1 });
            n += w;
          });
        });
        flush();
        if (!s.text.length) { start(0); flush(); }
      });
    });
    passages.forEach(function (p) {
      var head = stems(p.heading), body = [];
      p.parts.forEach(function (x) { body = body.concat(stems(x.t), ['|']); });
      p.seq = ' ' + head.join(' ') + ' | ' + body.join(' ') + ' ';
      p.len = head.length + body.length;
      total += p.len;
      p.tf = Object.create(null);
      head.forEach(function (w) { p.tf[w] = (p.tf[w] || 0) + 1.5; });
      body.forEach(function (w) { if (w !== '|') p.tf[w] = (p.tf[w] || 0) + 1; });
      for (var w in p.tf) df[w] = (df[w] || 0) + 1;
    });
    var groups = (synonyms || []).map(function (g) {
      return g.map(function (t) { return { label: t, key: stems(t).join(' ') }; });
    });
    return { passages: passages, df: df, avg: total / (passages.length || 1), groups: groups, phraseCache: Object.create(null) };
  }

  function count(ix, p, key) {
    if (key.indexOf(' ') === -1) return p.tf[key] || 0;
    var n = 0, at = -1;
    while ((at = p.seq.indexOf(' ' + key + ' ', at + 1)) !== -1) n++;
    return n;
  }
  function docFreq(ix, key) {
    if (key.indexOf(' ') === -1) return ix.df[key] || 0;
    if (!(key in ix.phraseCache)) ix.phraseCache[key] = ix.passages.filter(function (p) { return count(ix, p, key); }).length;
    return ix.phraseCache[key];
  }

  function near(a, b) {  // one letter added, dropped, changed or swapped
    if (Math.abs(a.length - b.length) > 1 || a === b) return false;
    var i = 0, j = 0;
    while (i < a.length && a[i] === b[i]) i++;
    while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
    var ra = a.length - i - j, rb = b.length - i - j;
    return (ra <= 1 && rb <= 1) || (ra === 2 && rb === 2 && a[i] === b[i + 1] && a[i + 1] === b[i]);
  }

  // Turns what was typed into ideas. Each idea lists the terms that count as a match.
  function parse(ix, query) {
    var ideas = [], q = norm(query);
    q = q.replace(/["“]([^"”]+)["”]/g, function (_, p) {  // "exact phrase"
      var key = stems(p).join(' ');
      if (key) ideas.push({ must: true, terms: [{ key: key, label: p, w: 1 }] });
      return ' ';
    });
    var raw = words(q), st = raw.map(stem), used = raw.map(function () { return false; });
    function addSyn(idea, key) {
      ix.groups.forEach(function (g) {
        if (!g.some(function (t) { return t.key === key; })) return;
        g.forEach(function (t) {
          if (!idea.terms.some(function (x) { return x.key === t.key; }) && docFreq(ix, t.key))
            idea.terms.push({ key: t.key, label: t.label, w: SYN, syn: true });
        });
      });
    }
    // phrases from the synonym list first, longest first
    var phrases = [];
    ix.groups.forEach(function (g) { g.forEach(function (t) { if (t.key.indexOf(' ') !== -1 && phrases.indexOf(t.key) === -1) phrases.push(t.key); }); });
    phrases.sort(function (a, b) { return b.split(' ').length - a.split(' ').length; });
    phrases.forEach(function (key) {
      var ks = key.split(' ');
      for (var i = 0; i + ks.length <= st.length; i++) {
        if (ks.every(function (k, j) { return st[i + j] === k && !used[i + j]; })) {
          var idea = { terms: [{ key: key, label: raw.slice(i, i + ks.length).join(' '), w: 1.3 }], at: i };
          ks.forEach(function (k, j) {
            used[i + j] = true;
            if (!STOP[raw[i + j]] && ks.length < 4) idea.terms.push({ key: k, label: raw[i + j], w: 0.45, part: true });
          });
          addSyn(idea, key);
          ideas.push(idea);
        }
      }
    });
    var onlyStop = !ideas.length && raw.every(function (w) { return STOP[w]; });
    raw.forEach(function (w, i) {
      if (used[i] || (STOP[w] && !onlyStop) || (w.length < 2 && !/\d/.test(w))) return;
      var key = st[i];
      if (ideas.some(function (x) { return x.terms[0].key === key; })) return;
      var idea = { terms: [{ key: key, label: w, w: 1 }], at: i };
      addSyn(idea, key);
      if (!docFreq(ix, key) && idea.terms.length === 1) {
        var vocab = Object.keys(ix.df), like = [];
        if (key.length >= 3) like = vocab.filter(function (v) { return v.indexOf(key) === 0; });
        if (!like.length && key.length >= 5) like = vocab.filter(function (v) { return near(key, v); });
        if (!like.length && key.length >= 5) {  // a misspelled word from the synonym list
          ix.groups.forEach(function (g) { g.forEach(function (t) { if (t.key.indexOf(' ') === -1 && near(key, t.key)) addSyn(idea, t.key); }); });
        }
        like.sort(function (a, b) { return ix.df[b] - ix.df[a]; }).slice(0, 4).forEach(function (v) {
          idea.terms.push({ key: v, label: v, w: GUESS, guess: true });
        });
      }
      ideas.push(idea);
    });
    ideas.sort(function (a, b) { return (a.at || 0) - (b.at || 0); });
    return ideas;
  }

  function search(ix, query, keep) {
    var ideas = parse(ix, query), N = ix.passages.length, out = [];
    if (!ideas.length) return { ideas: ideas, results: out };
    var weight = ideas.map(function (idea) {  // how telling an idea is: rarer counts for more
      var d = Math.max.apply(null, idea.terms.map(function (t) { return t.part ? 0 : docFreq(ix, t.key); }));
      return Math.log(1 + (N - d + 0.5) / (d + 0.5));
    });
    var all = weight.reduce(function (a, b) { return a + b; }, 0);
    ix.passages.forEach(function (p) {
      if (keep && !keep(p)) return;
      var score = 0, got = 0, hit = 0, missed = false;
      ideas.forEach(function (idea, k) {
        var best = 0;
        idea.terms.forEach(function (t) {
          var f = count(ix, p, t.key);
          if (!f) return;
          var d = docFreq(ix, t.key), idf = Math.log(1 + (N - d + 0.5) / (d + 0.5));
          best = Math.max(best, t.w * idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * p.len / ix.avg)));
        });
        if (best) { score += best; got += weight[k]; hit++; } else if (idea.must) missed = true;
      });
      if (!hit || missed) return;
      out.push({ passage: p, score: score * Math.pow(got / all, 0.7), share: got / all, hit: hit });
    });
    out.sort(function (a, b) { return b.score - a.score || (a.passage.date < b.passage.date ? 1 : -1); });
    var top = out.length ? out[0].score : 0;
    out = out.filter(function (r) { return r.score >= top * 0.3 && (ideas.length < 3 || r.share >= 0.34); });
    return { ideas: ideas, results: out };
  }

  // [start, end] of every word in text that one of the ideas matched
  function marks(ideas, text) {
    var re = /[a-z0-9]+(?:'[a-z]+)*/g, t = norm(text), ws = [], m, on = [];
    while ((m = re.exec(t))) ws.push({ a: m.index, b: m.index + m[0].length, s: stem(m[0]) });
    ideas.forEach(function (idea) {
      idea.terms.forEach(function (term) {
        var ks = term.key.split(' ');
        for (var i = 0; i + ks.length <= ws.length; i++)
          if (ks.every(function (k, j) { return ws[i + j].s === k; })) on.push([ws[i].a, ws[i + ks.length - 1].b]);
      });
    });
    on.sort(function (a, b) { return a[0] - b[0] || b[1] - a[1]; });
    return on.reduce(function (acc, r) {
      var last = acc[acc.length - 1];
      if (last && r[0] < last[1]) last[1] = Math.max(last[1], r[1]); else acc.push(r.slice());
      return acc;
    }, []);
  }

  // For "search by meaning": the text the AI model reads for a passage, and a short
  // fingerprint of it, so a passage whose text changed is noticed.
  function meaningText(p) {
    return p.heading.replace(/^\d+\.\s*/, '').replace(/^Featured Presentation\s*[–-]\s*/, '') + '. ' + p.parts.map(function (x) { return x.t; }).join(' ');
  }
  function hash(s) {
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    return (h >>> 0).toString(36);
  }

  root.NAMHCSearch = { build: build, search: search, marks: marks, stem: stem, stems: stems, meaningText: meaningText, hash: hash };
})(typeof window !== 'undefined' ? window : globalThis);
