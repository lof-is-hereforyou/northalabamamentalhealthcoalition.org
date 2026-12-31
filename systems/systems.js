/* The systems page: choose a part to see what it affects, and filter the policy list by it.
   The list comes from the public feed; its text is only ever added as text, never as markup. */
(function () {
  'use strict';
  var FEED = 'https://lof-is-hereforyou.github.io/policy-watch/policy-feed.json';
  // Each connection: two system ids, one sentence that reads the same from either side, a longer explanation, and its sources.
  // An asterisk marks one based on outside studies.
  var LINKS = JSON.parse(document.getElementById('sys-links').textContent);
  var TYPES = { bill: 'Bills', rule: 'Federal rules', notice: 'Notices and memos', 'funding notice': 'Funding notices', news: 'News reports' };
  var PAGE = 8;
  var $ = function (id) { return document.getElementById(id); };
  var tiles = [].slice.call(document.querySelectorAll('.sys-pick'));
  var names = {}, about = {}, pages = {}, items = [], chosen = '', shown = PAGE, allPolicies = false;
  var rows = [].slice.call(document.querySelectorAll('#policy-list > li'));
  tiles.forEach(function (t) {
    var id = t.dataset.id, row = document.querySelector('#sys-all li[data-id="' + id + '"]');
    names[id] = t.textContent; about[id] = row.querySelector('p').textContent; pages[id] = row.querySelector('a').getAttribute('href');
  });

  function add(parent, tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    parent.appendChild(e);
    return e;
  }
  function day(s) {
    return new Date(s.length > 10 ? s : s + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }

  // The right side: every system until one is chosen, then that system and each of its connections.
  function panel(near) {
    var box = $('sys-one');
    box.textContent = '';
    box.hidden = !chosen;
    $('sys-all').hidden = !!chosen;
    if (!chosen) return;
    var ids = tiles.map(function (t) { return t.dataset.id; }), linked = ids.filter(function (k) { return near[k]; });
    var head = add(box, 'div', '', 'sys-head');
    var h = add(head, 'h3', names[chosen]);
    h.id = 'sys-name';
    h.tabIndex = -1;
    var back = add(head, 'button', 'Show all systems', 'sys-clear');
    back.type = 'button';
    back.addEventListener('click', function () { var was = chosen; choose(''); toTop($('parts')); pick(was).focus({ preventScroll: true }); });
    add(box, 'p', about[chosen]);
    var p = add(box, 'p', '', 'sys-links');
    add(p, 'a', 'Open the full page').href = pages[chosen];
    add(p, 'a', 'Policy in effect').href = '#in-effect';
    add(p, 'a', 'Policy updates').href = '#changing';
    var bar = add(box, 'div', '', 'sys-count');
    add(bar, 'h4', linked.length + ' direct connections');
    var all = add(bar, 'button', 'Expand all', 'sys-clear');
    all.type = 'button';
    var ul = add(box, 'ul', '', 'sys-links-list'), opens = [];
    function label() { all.textContent = opens.every(function (o) { return o.isOpen(); }) ? 'Collapse all' : 'Expand all'; }
    linked.forEach(function (k) {
      var l = near[k], li = add(ul, 'li'), b = add(li, 'button', '', 'sys-row'), d = add(li, 'div', '', 'sys-more');
      b.type = 'button';
      add(b, 'strong', names[k]);
      add(b, 'span', l[2]);
      d.id = 'more-' + k;
      b.setAttribute('aria-controls', d.id);
      add(d, 'p', l[3]);
      var src = add(d, 'p', l[4].length > 1 ? 'Sources: ' : 'Source: ', 'feed-note');
      l[4].forEach(function (s, i) {
        if (i) src.appendChild(document.createTextNode('; '));
        var a = add(src, 'a', s[0]);
        a.href = s[1]; a.target = '_blank'; a.rel = 'noopener';
      });
      var go = add(add(d, 'p'), 'button', 'Show all connections for ' + names[k], 'sys-jump');
      go.type = 'button';
      go.addEventListener('click', function () { choose(k); show(true); });
      function set(open) { b.setAttribute('aria-expanded', String(open)); d.hidden = !open; }
      set(false);
      opens.push({ set: set, isOpen: function () { return !d.hidden; } });
      b.addEventListener('click', function () { set(d.hidden); label(); });
    });
    all.addEventListener('click', function () {
      var open = all.textContent === 'Expand all';
      opens.forEach(function (o) { o.set(open); });
      label();
    });
    var none = ids.filter(function (k) { return k !== chosen && !near[k]; }).map(function (k) { return names[k]; });
    if (none.length) add(box, 'p', 'No direct connection is documented here for: ' + none.join('; ') + '. That does not mean they are unrelated.', 'feed-note');
    if (linked.some(function (k) { return near[k][2].slice(-1) === '*'; })) add(box, 'p', '* Based on national or out-of-state research. No local data were found.', 'feed-note');
  }

  function pick(id) { return tiles.filter(function (t) { return t.dataset.id === id; })[0]; }
  function headerHeight() { return document.querySelector('.site-header').offsetHeight; }
  function toTop(e) { window.scrollBy({ top: e.getBoundingClientRect().top - headerHeight() - 16, behavior: 'instant' }); }
  // Bring the chosen system's name into view when it is not: below the map on a phone, or scrolled past on a larger screen.
  function show(focus) {
    var h = $('sys-name'), top = $('sys-detail').getBoundingClientRect().top;
    if (top < headerHeight() || top > window.innerHeight * 0.6) toTop($('sys-detail'));
    if (focus) h.focus({ preventScroll: true });
  }

  function choose(id) {
    chosen = id;
    shown = PAGE;
    var near = {};
    LINKS.forEach(function (l) { if (l[0] === id) near[l[1]] = l; if (l[1] === id) near[l[0]] = l; });
    tiles.forEach(function (t) {
      var me = t.dataset.id;
      t.setAttribute('aria-pressed', String(me === id));
      t.classList.toggle('linked', !!near[me]);
      t.classList.toggle('unlinked', !!id && me !== id && !near[me]);
    });
    $('feed-part').value = $('policy-part').value = id;
    allPolicies = false;
    policies();
    panel(near);
    list();
  }

  // The policy list is plain HTML in the page; this only hides the rows that do not match.
  function policies() {
    var level = $('policy-level').value, kind = $('policy-kind').value, n = 0;
    rows.forEach(function (r) {
      var hit = (!chosen || chosen === 'none' || r.dataset.systems.split(' ').indexOf(chosen) >= 0) && (!level || r.dataset.level === level) && (!kind || r.dataset.kind === kind);
      if (hit) n++;
      r.hidden = !hit || (!allPolicies && n > PAGE);
    });
    $('policy-count').textContent = n ? 'Showing ' + (allPolicies ? n : Math.min(PAGE, n)) + ' of ' + n + (n === 1 ? ' policy.' : ' policies.') : 'No policies match this selection.';
    $('policy-more').hidden = allPolicies || n <= PAGE;
  }

  function list() {
    var type = $('feed-type').value, ul = $('feed-list');
    var hits = items.filter(function (i) {
      var parts = (i.domain_ids || []).concat(i.system_ids || []);
      return (!chosen || (chosen === 'none' ? !(i.domain_ids || []).length : parts.indexOf(chosen) >= 0)) && (!type || i.type === type);
    });
    ul.textContent = '';
    hits.slice(0, shown).forEach(function (i) {
      var li = add(ul, 'li'), t = add(li, 'time', day(i.date)), d = add(li, 'div'), a = add(d, 'a', i.title);
      t.dateTime = i.date;
      if (/^https:\/\//.test(i.source_url)) { a.href = i.source_url; a.target = '_blank'; a.rel = 'noopener'; }
      var p = add(d, 'p');
      if (i.status) add(p, 'span', i.status, 'feed-status');
      p.appendChild(document.createTextNode(' ' + i.source + (i.comments_close ? ' · Comments close ' + day(i.comments_close) : '')));
      add(d, 'p', (i.domain_ids || []).concat(i.system_ids || []).map(function (x) { return names[x]; }).join(', ') || 'Not yet classified', 'feed-note');
    });
    $('feed-count').textContent = hits.length ? 'Showing ' + Math.min(shown, hits.length) + ' of ' + hits.length + (hits.length === 1 ? ' item.' : ' items.') : 'No items match this selection.';
    $('feed-more').hidden = hits.length <= shown;
  }

  function start(feed) {
    items = feed.items || [];
    $('feed-checked').textContent = feed.checked_at ? 'Last checked ' + day(feed.checked_at) + '.' : 'The daily check has not started yet.';
    var box = $('feed-sources');
    (feed.sources || []).forEach(function (s) {
      var li = add(box, 'li'), a = add(li, 'a', s.name);
      if (/^https:\/\//.test(s.home)) { a.href = s.home; a.target = '_blank'; a.rel = 'noopener'; }
      li.appendChild(document.createTextNode(' · ' + (s.note || (s.last_checked ? 'last checked ' + day(s.last_checked) : 'not checked yet')) + (s.credit ? ' · ' + s.credit : '')));
    });
    $('feed-tools').hidden = false;
    list();
  }

  tiles.forEach(function (t) { t.addEventListener('click', function () {
    if (chosen === t.dataset.id) return choose('');
    choose(t.dataset.id);
    show(true);
  }); });
  $('sys-map').hidden = false;
  document.querySelector('#parts .js-only').hidden = false;
  tiles.forEach(function (t) { ['feed-part', 'policy-part'].forEach(function (s) { add($(s), 'option', names[t.dataset.id]).value = t.dataset.id; }); });
  add($('feed-part'), 'option', 'Not yet classified').value = 'none';
  Object.keys(TYPES).forEach(function (k) { add($('feed-type'), 'option', TYPES[k]).value = k; });
  $('feed-part').addEventListener('change', function () {
    if (this.value === 'none') { choose(''); chosen = 'none'; this.value = 'none'; list(); } else choose(this.value);
  });
  $('policy-part').addEventListener('change', function () { choose(this.value); });
  ['policy-level', 'policy-kind'].forEach(function (s) { $(s).addEventListener('change', function () { allPolicies = false; policies(); }); });
  $('policy-more').addEventListener('click', function () {
    var next, was = rows.filter(function (r) { return !r.hidden; });
    allPolicies = true;
    policies();
    next = rows.filter(function (r) { return !r.hidden && was.indexOf(r) < 0; })[0];
    if (next) next.querySelector('a').focus();
  });
  $('feed-type').addEventListener('change', function () { shown = PAGE; list(); });
  $('feed-more').addEventListener('click', function () {
    var n = shown; shown += PAGE; list();
    var next = $('feed-list').children[n];
    if (next) next.querySelector('a').focus();
  });
  $('policy-tools').hidden = false;
  var asked = (/[?&]system=([a-z-]+)/.exec(location.search) || [])[1]; // system pages link here with their own system chosen
  if (names[asked]) {
    choose(asked);
    if (location.hash) { var target = $(location.hash.slice(1)); if (target) target.scrollIntoView({ behavior: 'instant' }); }
  } else { panel(); policies(); }
  if (window.POLICY_FEED) start(window.POLICY_FEED);
  else fetch(FEED).then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(start).catch(function () {
    $('feed-checked').textContent = 'The list could not be loaded just now. Please try again later.';
  });
})();
