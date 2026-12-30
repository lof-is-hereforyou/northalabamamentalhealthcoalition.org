/* Policy updates on each systems page: the newest items from the public feed for this page's area.
   Feed text is only ever added as text, never as markup. */
(function () {
  'use strict';
  var ul = document.getElementById('area-updates'), note = document.getElementById('area-status');
  function day(s) { return new Date(s.length > 10 ? s : s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }); }
  function add(p, tag, text) { var e = document.createElement(tag); if (text) e.textContent = text; p.appendChild(e); return e; }
  fetch('https://lof-is-hereforyou.github.io/policy-watch/policy-feed.json').then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(function (feed) {
    var hits = (feed.items || []).filter(function (i) { return (i.domain_ids || []).concat(i.system_ids || []).indexOf(ul.dataset.id) >= 0; })
      .sort(function (a, b) { return a.date < b.date ? 1 : -1; }).slice(0, 5);
    note.textContent = hits.length ? '' : 'No items have been sorted into this area yet.';
    hits.forEach(function (i) {
      var li = add(ul, 'li'), t = add(li, 'time', day(i.date)), d = add(li, 'div'), a = add(d, 'a', i.title);
      t.dateTime = i.date;
      if (/^https:\/\//.test(i.source_url)) { a.href = i.source_url; a.target = '_blank'; a.rel = 'noopener'; }
      add(d, 'p', i.type.charAt(0).toUpperCase() + i.type.slice(1) + (i.status ? ' · ' + i.status : ''));
    });
  }).catch(function () { note.textContent = 'The list could not be loaded just now. Please try again later.'; });
})();
