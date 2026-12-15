/* Coalition minutes explorer. Plain JavaScript, no libraries.
   Data: minutes.json, built from the coalition's published minutes by
   the Little Orange Fish site's _editor/tools/build_minutes.py. The text is shown as written. */
(function () {
  'use strict';
  var MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
  var form = document.getElementById('mx-form'), input = document.getElementById('mx-q');
  var yearsBox = document.getElementById('mx-years'), statusEl = document.getElementById('mx-status');
  var results = document.getElementById('mx-results');
  var data = null, year = 'all';

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function niceDate(d) { var p = d.split('-'); return MONTHS[+p[1] - 1] + ' ' + (+p[2]) + ', ' + p[0]; }
  function terms(q) { return q.toLowerCase().split(/\s+/).filter(function (t) { return t.length > 1; }); }
  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function highlight(node, text, ts) {
    if (!ts.length) { node.textContent = text; return; }
    var re = new RegExp('(' + ts.map(esc).join('|') + ')', 'ig'), last = 0, m;
    while ((m = re.exec(text))) {
      if (m.index > last) node.appendChild(document.createTextNode(text.slice(last, m.index)));
      node.appendChild(el('mark', null, m[0]));
      last = m.index + m[0].length;
      if (m[0].length === 0) re.lastIndex++;
    }
    if (last < text.length) node.appendChild(document.createTextNode(text.slice(last)));
  }

  // sec.k, when present, has one letter per paragraph:
  // p paragraph, h sub-heading, b bulleted item (c, d: nested), n numbered item.
  var KIND = { h: 'mx-sub', b: 'mx-li', c: 'mx-li mx-li2', d: 'mx-li mx-li3', n: 'mx-li mx-num' };

  function sectionBlock(sec, ts, open) {
    if (!sec.text.length) {  // a heading the minutes print with nothing under it
      var only = el('p', 'mx-section mx-empty'); highlight(only, sec.heading, ts); return only;
    }
    var d = el('details', 'mx-section');
    if (open) d.open = true;
    var s = el('summary'); highlight(s, sec.heading, ts); d.appendChild(s);
    sec.text.forEach(function (p, i) {
      var para = el('p', sec.k ? KIND[sec.k.charAt(i)] : null); highlight(para, p, ts); d.appendChild(para);
    });
    return d;
  }

  function render() {
    if (!data) return;
    if (!full && input.value.trim()) { statusEl.textContent = 'Searching the minutes…'; return; }
    var ts = terms(input.value), shown = 0, hits = 0;
    results.textContent = '';
    data.meetings.slice().reverse().forEach(function (m) {
      if (year !== 'all' && m.date.slice(0, 4) !== year) return;
      var secs = m.sections.filter(function (s) {
        if (!ts.length) return true;
        var hay = (s.heading + ' ' + s.text.join(' ')).toLowerCase();
        return ts.every(function (t) { return hay.indexOf(t) !== -1; });
      });
      if (!secs.length) return;
      shown++; hits += secs.length;
      var box = el('article', 'mx-meeting');
      box.appendChild(el('h2', null, niceDate(m.date)));
      var src = el('p', 'mx-source');
      var a = el('a', null, m.pdf ? 'Official minutes for this meeting (PDF)' : 'Meeting minutes');
      a.href = m.pdf || '../#minutes';
      if (m.pdf) { a.target = '_blank'; a.rel = 'noopener'; }
      
      src.appendChild(a); box.appendChild(src);
      if (ts.length) box.appendChild(el('p', 'note', secs.length + ' of ' + m.sections.length + ' sections match'));
      secs.forEach(function (s) { box.appendChild(sectionBlock(s, ts, ts.length > 0 && hits <= 3)); });
      results.appendChild(box);
    });
    if (!shown) statusEl.textContent = 'No sections match. Try fewer or different words.';
    else if (ts.length) statusEl.textContent = hits + ' section' + (hits === 1 ? '' : 's') + ' in ' + shown + ' meeting' + (shown === 1 ? '' : 's') + ' mention all of your words. Newest first.';
    else statusEl.textContent = shown + ' meeting' + (shown === 1 ? '' : 's') + ', newest first. Select a section to read it.';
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
        render();
      });
      yearsBox.appendChild(b);
    });
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); render(); });
  var timer; input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(render, 200); });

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
  getJSON('minutes.json').then(function (d) {
    var first = !data; full = true; data = d;
    if (first) yearButtons();
    if (input.value.trim() || first || !results.querySelector('details[open]')) render();
  }).catch(function () {
    statusEl.textContent = 'The minutes could not be loaded. You can read every PDF on the Stay Informed page.';
  });
})();
