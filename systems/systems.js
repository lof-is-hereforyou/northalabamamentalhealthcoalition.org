/* The systems page: choose a part to see what it affects, and filter the policy list by it.
   The list comes from the public feed; its text is only ever added as text, never as markup. */
(function () {
  'use strict';
  var FEED = 'https://lof-is-hereforyou.github.io/policy-watch/policy-feed.json';
  // Each connection is one sentence that reads the same from either side; an asterisk marks one based on outside studies.
  var LINKS = JSON.parse(document.getElementById('sys-links').textContent);
  var TYPES = { bill: 'Bills', rule: 'Federal rules', notice: 'Notices and memos', 'funding notice': 'Funding notices', news: 'News reports' };
  var PAGE = 8;
  var $ = function (id) { return document.getElementById(id); };
  var tiles = [].slice.call(document.querySelectorAll('.sys-tile'));
  var names = {}, about = {}, pages = {}, items = [], chosen = '', shown = PAGE, allPolicies = false;
  var rows = [].slice.call(document.querySelectorAll('#policy-list > li'));
  tiles.forEach(function (t) { names[t.dataset.id] = t.querySelector('strong').textContent; about[t.dataset.id] = t.querySelector('span').textContent; pages[t.dataset.id] = t.parentNode.querySelector('.sys-open').getAttribute('href'); });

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

  function panel(near) {
    var box = $('sys-panel');
    box.textContent = '';
    if (!chosen) {
      add(box, 'p', 'Select a box. Each connected box will then show how the two affect each other, and both policy lists below will be filtered to match.');
      return;
    }
    var count = Object.keys(near).length;
    add(box, 'h3', names[chosen] + ': ' + count + ' direct connections');
    add(box, 'p', 'Each outlined box states its connection to ' + names[chosen].charAt(0).toLowerCase() + names[chosen].slice(1) + '.' + (count < tiles.length - 1 ? ' A box without an outline has no direct connection documented here. That does not mean the two are unrelated.' : ''));
    if (Object.keys(near).some(function (k) { return near[k].slice(-1) === '*'; })) add(box, 'p', '* Based on research conducted outside Alabama. No local data were found.', 'feed-note');
    var p = add(box, 'p');
    add(p, 'a', 'Open the page').href = pages[chosen];
    p.appendChild(document.createTextNode(', '));
    add(p, 'a', 'view policy in effect').href = '#in-effect';
    p.appendChild(document.createTextNode(', '));
    add(p, 'a', 'view policy updates').href = '#changing';
    p.appendChild(document.createTextNode(' or '));
    var b = add(p, 'button', 'clear selection', 'impact-more');
    b.type = 'button';
    b.style.margin = '0';
    b.addEventListener('click', function () { var t = chosen; choose(''); tiles.filter(function (x) { return x.dataset.id === t; })[0].focus(); });
  }

  function choose(id) {
    chosen = id;
    shown = PAGE;
    var near = {};
    LINKS.forEach(function (l) { if (l[0] === id) near[l[1]] = l[2]; if (l[1] === id) near[l[0]] = l[2]; });
    tiles.forEach(function (t) {
      var me = t.dataset.id, span = t.querySelector('span');
      t.setAttribute('aria-pressed', String(me === id));
      t.classList.toggle('linked', !!near[me]);
      t.classList.toggle('unlinked', !!id && me !== id && !near[me]);
      span.textContent = !id || me === id ? about[me] : near[me] || 'No direct connection documented.';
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
    var top = t.getBoundingClientRect().top;
    choose(chosen === t.dataset.id ? '' : t.dataset.id);
    window.scrollBy(0, t.getBoundingClientRect().top - top); // the text above changes length; keep the box in place
  }); });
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
