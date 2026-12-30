/* Coalition minutes explorer: draws the page. search-engine.js does the searching.
   Data: minutes.json, built from the coalition's published minutes by
   the Little Orange Fish site's _editor/tools/build_minutes.py. The text is shown as written. */
(function () {
  'use strict';
  var MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  var form = document.getElementById('mx-form'), input = document.getElementById('mx-q');
  var yearsBox = document.getElementById('mx-years'), statusEl = document.getElementById('mx-status');
  var results = document.getElementById('mx-results');
  var STEP = 10, data = null, index = null, year = 'all', sort = 'best', limit = STEP;

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function niceDate(d) { var p = d.split('-'); return MONTHS[+p[1] - 1] + ' ' + (+p[2]) + ', ' + p[0]; }
  function highlight(node, text, ideas) {
    var last = 0;
    (ideas.length ? NAMHCSearch.marks(ideas, text) : []).forEach(function (r) {
      if (r[0] > last) node.appendChild(document.createTextNode(text.slice(last, r[0])));
      node.appendChild(el('mark', null, text.slice(r[0], r[1])));
      last = r[1];
    });
    if (last < text.length) node.appendChild(document.createTextNode(text.slice(last)));
  }

  // sec.k, when present, has one letter per paragraph:
  // p paragraph, h sub-heading, b bulleted item (c, d: nested), n numbered item.
  var KIND = { h: 'mx-sub', b: 'mx-li', c: 'mx-li mx-li2', d: 'mx-li mx-li3', n: 'mx-li mx-num' };

  function sectionBlock(sec, ts, label) {
    if (!sec.text.length) {  // a heading the minutes print with nothing under it
      var only = el('p', 'mx-section mx-empty'); highlight(only, sec.heading, ts); return only;
    }
    var d = el('details', 'mx-section');
    var s = el('summary'); if (label) s.textContent = label; else highlight(s, sec.heading, ts); d.appendChild(s);
    sec.text.forEach(function (p, i) {
      var para = el('p', sec.k ? KIND[sec.k.charAt(i)] : null); highlight(para, p, ts); d.appendChild(para);
    });
    return d;
  }

  function source(m) {
    var src = el('p', 'mx-source');
    var a = el('a', null, m.pdf ? 'Official minutes for this meeting (PDF)' : 'Meeting minutes');
    a.href = m.pdf || '../#minutes';
    if (m.pdf) { a.target = '_blank'; a.rel = 'noopener'; }
    src.appendChild(a);
    return src;
  }

  // No search typed: every meeting with its headings, newest first.
  function browse() {
    var shown = 0;
    data.meetings.slice().reverse().forEach(function (m) {
      if (year !== 'all' && m.date.slice(0, 4) !== year) return;
      shown++;
      var box = el('article', 'mx-meeting');
      box.appendChild(el('h2', null, niceDate(m.date)));
      box.appendChild(source(m));
      m.sections.forEach(function (s) { box.appendChild(sectionBlock(s, [])); });
      results.appendChild(box);
    });
    statusEl.textContent = shown + ' meeting' + (shown === 1 ? '' : 's') + ', newest first. Select a section to read it.';
  }

  // One result: the passage that matches best, then the whole section on request.
  function resultBlock(r, ideas) {
    var p = r.passage, m = data.meetings[p.mi], sec = m.sections[p.si];
    var box = el('article', 'mx-meeting mx-hit');
    var h = el('h2'); highlight(h, sec.heading.replace(/^\d+\.\s*/, ''), ideas); box.appendChild(h);
    box.appendChild(el('p', 'mx-date', niceDate(m.date) + ' meeting'));
    if (p.parts.length) {
      var q = el('div', 'mx-section mx-passage');
      p.parts.forEach(function (x) {
        var para = el('p', KIND[x.k] || null);
        highlight(para, (x.cutBefore ? '… ' : '') + x.t + (x.cutAfter ? ' …' : ''), ideas);
        q.appendChild(para);
      });
      box.appendChild(q);
    }
    var shown = p.parts.reduce(function (n, x) { return n + x.t.length; }, 0);
    if (sec.text.join('').length > shown + 5)
      box.appendChild(sectionBlock(sec, ideas, 'Read the whole section' + (r.more ? ' (' + r.more + ' more matching passage' + (r.more === 1 ? '' : 's') + ')' : '')));
    box.appendChild(source(m));
    return box;
  }

  function quoted(list) { return list.map(function (t) { return '“' + t + '”'; }).join(', '); }

  function searchFor(q) {
    var found = NAMHCSearch.search(index, q, year === 'all' ? null : function (p) { return p.date.slice(0, 4) === year; });
    var ideas = found.ideas, bySec = {}, hits = [];
    if (!ideas.length) { browse(); return; }
    found.results.forEach(function (r) {
      var key = r.passage.mi + '/' + r.passage.si;
      if (bySec[key]) bySec[key].more++; else { bySec[key] = { passage: r.passage, more: 0 }; hits.push(bySec[key]); }
    });
    if (sort === 'new') hits.sort(function (a, b) { return b.passage.mi - a.passage.mi || a.passage.si - b.passage.si; });

    var also = [], guess = [];
    ideas.forEach(function (i) { i.terms.forEach(function (t) {
      var list = t.guess ? guess : t.syn ? also : null;
      if (list && list.indexOf(t.label) === -1) list.push(t.label);
    }); });
    if (!hits.length) {
      statusEl.textContent = 'Nothing in the minutes matches' + (year === 'all' ? '' : ' in ' + year) + '. Try a simpler word' + (year === 'all' ? '.' : ', or choose All years.');
      meaningBox(q, {});
      return;
    }
    statusEl.textContent = hits.length + ' section' + (hits.length === 1 ? '' : 's') + ' of the minutes match' + (hits.length === 1 ? 'es' : '') + '.';
    var bar = el('div', 'mx-tools');
    if (hits.length > 1) {
      var pick = el('div', 'mx-sort'); pick.setAttribute('role', 'group'); pick.setAttribute('aria-label', 'Order of results');
      [['best', 'Best match first'], ['new', 'Newest first']].forEach(function (o) {
        var b = el('button', 'mx-year', o[1]); b.type = 'button';
        b.setAttribute('aria-pressed', sort === o[0] ? 'true' : 'false');
        b.addEventListener('click', function () {
          sort = o[0]; limit = STEP; render();
          var again = results.querySelector('.mx-sort [aria-pressed="true"]'); if (again) again.focus();
        });
        pick.appendChild(b);
      });
      bar.appendChild(pick);
    }
    if (guess.length) bar.appendChild(el('p', 'note', 'No exact match for part of your search. Showing close spellings: ' + quoted(guess) + '.'));
    if (also.length) bar.appendChild(el('p', 'note', 'Also looked for ' + quoted(also.slice(0, 8)) + (also.length > 8 ? ' and similar words' : '') + '.'));
    if (bar.children.length) results.appendChild(bar);
    hits.slice(0, limit).forEach(function (r) { results.appendChild(resultBlock(r, ideas)); });
    if (hits.length > limit) {
      var more = el('button', 'btn mx-more', 'Show more results'); more.type = 'button';
      more.addEventListener('click', function () {
        var at = limit; limit += STEP; render();
        var next = results.querySelectorAll('.mx-hit')[at]; if (next) { next.tabIndex = -1; next.focus(); }
      });
      results.appendChild(more);
    }
    var shownNow = {};
    hits.slice(0, limit).forEach(function (r) { shownNow[r.passage.mi + '/' + r.passage.si] = 1; });
    meaningBox(q, shownNow);
  }

  // The optional AI search. Nothing is downloaded until the button is pressed.
  function meaningBox(q, shown) {
    if (!window.NAMHCMeaning || !NAMHCMeaning.works) return;
    var box = el('section', 'mx-meaning'), wasYear = year;
    box.appendChild(el('h2', null, 'Not finding it?'));
    var btn = el('button', 'btn', 'Search by meaning'); btn.type = 'button';
    var say = el('p', 'note', ''); say.setAttribute('aria-live', 'polite');
    box.appendChild(el('p', null, 'This looks for passages on a similar topic that use different words.'));
    box.appendChild(btn);
    box.appendChild(el('p', 'note', 'Uses a small AI model that runs on your device: about a 7 MB download, only if you press the button. Your search is not sent anywhere. The AI only picks passages; it does not write or change the minutes. It can miss things or show passages that are off topic.'));
    box.appendChild(say);
    btn.addEventListener('click', function () {
      if (btn.getAttribute('aria-disabled')) return;
      btn.setAttribute('aria-disabled', 'true');
      say.textContent = NAMHCMeaning.isLoaded() ? 'Searching…' : 'Downloading the model…';
      var told = 0;
      NAMHCMeaning.find(index, q, function (p) {
        return shown[p.mi + '/' + p.si] || (wasYear !== 'all' && p.date.slice(0, 4) !== wasYear);
      }, function (n) {
        var mb = Math.floor(n / 1e6);
        if (mb >= told + 2) { told = mb; say.textContent = 'Downloading the model… ' + mb + ' of about 7 MB'; }
      }).then(function (hits) {
        btn.remove();
        say.textContent = hits.length ? hits.length + ' passage' + (hits.length === 1 ? '' : 's') + ' picked by AI. Check that they fit what you need.' : 'Nothing else in the minutes looks close in meaning.';
        hits.forEach(function (r) { box.appendChild(resultBlock(r, [])); });
      }).catch(function () {
        btn.removeAttribute('aria-disabled');
        say.textContent = 'The AI model could not be loaded. The results above are not affected. You can try again.';
      });
    });
    results.appendChild(box);
  }

  function render() {
    if (!data) return;
    var q = input.value.trim();
    if (q && !index) { statusEl.textContent = 'Searching the minutes…'; return; }
    results.textContent = '';
    if (q) searchFor(q); else browse();
  }

  function yearButtons() {
    var ys = ['all'];
    data.meetings.forEach(function (m) { var y = m.date.slice(0, 4); if (ys.indexOf(y) === -1) ys.push(y); });
    ys.forEach(function (y) {
      var b = el('button', 'mx-year', y === 'all' ? 'All years' : y);
      b.type = 'button';
      b.setAttribute('aria-pressed', y === year ? 'true' : 'false');
      b.addEventListener('click', function () {
        year = y;
        Array.prototype.forEach.call(yearsBox.children, function (c) { c.setAttribute('aria-pressed', c === b ? 'true' : 'false'); });
        limit = STEP; render();
      });
      yearsBox.appendChild(b);
    });
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); clearTimeout(timer); limit = STEP; render(); });
  var timer; input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { limit = STEP; render(); }, 250); });

  // Show the meetings and their headings at once from the small index, then load the full text
  // (about 600 KB) in the background. A search waits for the full text.
  var full = false, q0 = new URLSearchParams(location.search).get('q');
  if (q0) input.value = q0;
  function getJSON(u) { return fetch(u).then(function (r) { if (!r.ok) throw new Error(); return r.json(); }); }
  getJSON('minutes-index.json').then(function (d) {
    if (full) return;
    data = d; yearButtons();
    if (!input.value.trim()) render(); else statusEl.textContent = 'Searching the minutes…';
  }).catch(function () {});
  Promise.all([
    getJSON('minutes.json'),
    getJSON('synonyms.json').catch(function () { return { groups: [] }; })  // the search still works without the list
  ]).then(function (got) {
    var first = !data; full = true; data = got[0];
    index = NAMHCSearch.build(data, got[1].groups);
    if (first) yearButtons();
    if (input.value.trim() || first || !results.querySelector('details[open]')) render();
  }).catch(function () {
    statusEl.textContent = 'The minutes could not be loaded. You can read every PDF on the Stay Informed page.';
  });
})();
