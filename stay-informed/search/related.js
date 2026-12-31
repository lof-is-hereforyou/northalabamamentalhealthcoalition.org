/* Links a passage of the minutes to the systems pages and to the policy lists. No AI, and no list of links to keep.
   Everything is worked out in the visitor's browser from the current sources each time:
   - minutes.json: the minutes themselves
   - /systems/index.html: the systems, their names and pages, and the Policy in effect list
   - the public policy feed: Policy updates
   Two small files steer it: systems-words.json (the words that point to each system) and
   systems-fixes.json (corrections to single passages). */
(function (root) {
  'use strict';
  var NEED = 3, MOST = 3;

  function times(text, key) { var n = 0, at = -1; while ((at = text.indexOf(' ' + key + ' ', at + 1)) >= 0) n++; return n; }

  function build(words, fixes, stems) {
    function keys(list) { return (list || []).map(function (t) { return stems(t).join(' '); }).filter(Boolean); }
    return {
      ignore: keys(words.ignore),
      fixes: (fixes || []).map(function (f) { return { date: f.date, key: stems(f.words).join(' '), drop: f.drop || [], add: f.add || [] }; }).filter(function (f) { return f.key; }),
      systems: Object.keys(words.systems).map(function (id) {
        var terms = [], seen = {};
        [['clear', 2], ['weak', 1]].forEach(function (kind) {
          keys(words.systems[id][kind[0]]).forEach(function (key) { if (!seen[key]) { seen[key] = 1; terms.push({ key: key, w: kind[1] }); } });
        });
        return { id: id, terms: terms };
      })
    };
  }

  // The systems a passage is about, strongest first. The heading alone is enough only when it holds two clear words. A word inside a longer matched phrase is not counted twice.
  function tag(list, passage) {
    var seq = passage.seq;
    list.ignore.forEach(function (k) { seq = seq.split(' ' + k + ' ').join(' _ '); });
    var cut = seq.indexOf(' | ') + 2;
    var head = seq.slice(0, cut), body = seq.slice(cut);
    var out = list.systems.map(function (s) {
      var hits = s.terms.map(function (t) {
        var b = times(body, t.key);
        return { key: t.key, w: t.w, body: b, n: b + times(head, t.key) };
      }).filter(function (t) { return t.n; });
      var score = 0, why = [];
      if (!passage.parts.length || hits.some(function (t) { return t.body; }) || hits.filter(function (t) { return t.w === 2; }).length > 1) hits.forEach(function (t) {
        var n = hits.reduce(function (n, o) { return n - (o !== t && (' ' + o.key + ' ').indexOf(' ' + t.key + ' ') >= 0 ? o.n : 0); }, t.n);
        if (n <= 0) return;
        score += t.w * (n > 1 ? 1.5 : 1);
        why.push(t.key);
      });
      return { id: s.id, score: score, why: why };
    }).filter(function (s) { return s.score >= NEED; }).sort(function (a, b) { return b.score - a.score; });
    var fix = list.fixes.filter(function (f) { return f.date === passage.date && times(passage.seq, f.key); });
    fix.forEach(function (f) {
      out = out.filter(function (s) { return f.drop.indexOf(s.id) < 0 && f.add.indexOf(s.id) < 0; });
      out = f.add.map(function (id) { return { id: id, score: 99, why: ['fix'] }; }).concat(out);
    });
    return out.slice(0, MOST);
  }

  // Policies are searched with the same engine as the minutes.
  function policyIndex(policies, synonyms) {
    return NAMHCSearch.build({ meetings: policies.map(function (p) { return { date: p.date || '', sections: [{ heading: p.title, text: p.text ? [p.text] : [] }] }; }) }, synonyms);
  }
  // Policies that hold every idea in the search, best first. Close spellings and parts of a phrase do not count here.
  function matching(ix, policies, query) {
    var seen = {}, found = NAMHCSearch.search(ix, query);
    function alike(a, b) { return ix.groups.some(function (g) { var k = g.map(function (t) { return t.key; }); return k.indexOf(a) >= 0 && k.indexOf(b) >= 0; }); }
    function holds(p) {
      return found.ideas.every(function (i) { return i.terms.some(function (t) { return (!t.part || alike(i.terms[0].key, t.key)) && !t.guess && times(p.seq, t.key); }); });
    }
    return found.results.filter(function (r) { return holds(r.passage) && !seen[r.passage.mi] && (seen[r.passage.mi] = 1); })
      .map(function (r) { return policies[r.passage.mi]; });
  }
  // How many telling words a policy shares with a passage. Used only to order a system's policies.
  function closeness(ix, passage) {
    var N = ix.passages.length, out = {};
    ix.passages.forEach(function (p) {
      var s = 0;
      for (var w in p.tf) if (passage.tf[w] && w.length > 3 && ix.df[w] < N * 0.2) s += Math.log(N / ix.df[w]) * (p.tf[w] >= 1.5 ? 1.5 : 1);
      out[p.mi] = Math.max(out[p.mi] || 0, s / Math.sqrt(p.len));
    });
    return out;
  }

  // Reads the systems and the Policy in effect list out of the systems page.
  function readSystems(html, base) {
    var doc = new DOMParser().parseFromString(html, 'text/html'), names = {}, pages = {};
    doc.querySelectorAll('#sys-all li[data-id]').forEach(function (li) {
      var a = li.querySelector('a');
      names[li.dataset.id] = a.textContent; pages[li.dataset.id] = new URL(a.getAttribute('href'), base).href;
    });
    var policies = [].map.call(doc.querySelectorAll('#policy-list > li'), function (li) {
      var a = li.querySelector('a'), since = li.querySelector('.policy-since'), text = li.querySelector('div > p:not(.feed-note)');
      return { title: a.textContent, url: a.href, text: text ? text.textContent : '', since: since ? since.textContent : '', level: li.dataset.level, ids: li.dataset.systems.split(' ') };
    });
    return { names: names, pages: pages, policies: policies };
  }

  root.NAMHCRelated = { build: build, tag: tag, policyIndex: policyIndex, matching: matching, closeness: closeness, readSystems: readSystems };
})(typeof window !== 'undefined' ? window : globalThis);
