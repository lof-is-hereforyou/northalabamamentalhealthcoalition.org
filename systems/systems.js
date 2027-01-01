/* The systems page: choose a part to see what it affects, and filter the policy list by it.
   The list comes from the public feed; its text is only ever added as text, never as markup. */
(function () {
  'use strict';
  var FEED = 'https://lof-is-hereforyou.github.io/policy-watch/policy-feed.json';
  // Each connection: two system ids, one sentence that reads the same from either side, a longer explanation, its sources,
  // and sometimes a key figure. An asterisk at the end of the sentence marks one based on national or out-of-state studies.
  // Visitors never see the asterisk: the map draws a dashed line and the list adds a short note.
  var LINKS = JSON.parse(document.getElementById('sys-links').textContent);
  var FIGURES = JSON.parse(document.getElementById('sys-figures').textContent);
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

  var GROUPS = [['foundation', 'Foundational systems'], ['care', 'Continuum of care'], ['system', 'Intersecting systems']];
  var near = {}, second = '', unsorted = false, lines = [], openers = {}, parts = {};

  function pick(id) { return tiles.filter(function (t) { return t.dataset.id === id; })[0]; }
  function group(id) { return GROUPS.filter(function (g) { return pick(id).classList.contains(g[0]); })[0][0]; }
  function national(l) { return l[2].slice(-1) === '*'; }
  function sentence(l) { return l[2].replace(/\*$/, ''); }
  function button(parent, text, cls, act) {
    var b = add(parent, 'button', text, cls);
    b.type = 'button';
    b.addEventListener('click', act);
    return b;
  }
  function icon(id) { return pick(id).querySelector('svg').cloneNode(true); }
  function sourceLine(parent, list) {
    var p = add(parent, 'p', list.length > 1 ? 'Sources: ' : 'Source: ', 'feed-note');
    list.forEach(function (s, i) {
      if (i) p.appendChild(document.createTextNode('; '));
      var a = add(p, 'a', s[0]);
      a.href = s[1]; a.target = '_blank'; a.rel = 'noopener';
    });
  }
  function figure(parent, f) {
    var d = add(parent, 'p', '', 'sys-figure');
    add(d, 'strong', f[0]);
    d.appendChild(document.createTextNode(' '));
    add(d, 'span', f[1]);
  }

  // The map: one curve for each connection, drawn behind the buttons and bent toward the middle.
  var box = $('sys-lines').viewBox.baseVal;
  LINKS.forEach(function (l) {
    var a = pick(l[0]).dataset, b = pick(l[1]).dataset, bend = function (p, q, middle) { return (p + q) / 2 * 0.35 + middle * 0.65; };
    var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', 'M' + a.x + ' ' + a.y + ' Q' + bend(+a.x, +b.x, box.width / 2) + ' ' + bend(+a.y, +b.y, box.height / 2) + ' ' + b.x + ' ' + b.y);
    $('sys-lines').appendChild(path);
    lines.push(path);
  });
  // over: the system under the pointer, or holding keyboard focus
  function draw(over) {
    $('sys-map').classList.toggle('chosen', !!chosen); // the symbol stays while someone points, and makes room for the lines on a click
    LINKS.forEach(function (l, i) {
      var other = l[0] === chosen ? l[1] : l[1] === chosen ? l[0] : '', cls = '';
      if (chosen) cls = !other ? 'off' : group(other) + ' on' + (other === (over || second) ? ' strong' : over || second ? ' soft' : '');
      else if (over) cls = l[0] === over || l[1] === over ? 'on ' + group(l[0] === over ? l[1] : l[0]) : 'off';
      if (national(l)) cls += ' national';
      lines[i].setAttribute('class', cls);
      if (/strong/.test(cls)) $('sys-lines').appendChild(lines[i]); // the brightest line goes on top
    });
    // The line above the map says what to do next, or describes what is under the pointer or selected.
    var to = over && over !== chosen ? over : second, say = $('sys-caption');
    var name = function (id) { add(say, 'strong', names[id], group(id)); }, words = function (t) { say.appendChild(document.createTextNode(t)); };
    var line = function (t) { words(' '); add(say, 'span', t); };
    say.textContent = '';
    // On a phone the map is a list and the line stays the same, so the buttons below it never move.
    var small = getComputedStyle($('sys-lines')).display === 'none';
    if (small || (!chosen && !over)) { add(say, 'strong', 'Select a system'); words(' to see how it connects to the others.'); }
    else if (!chosen) { name(over); line(about[over] + '.'); }
    else if (to) { name(chosen); words(' and '); name(to); line(near[to] ? sentence(near[to]) : 'No direct connection is documented here.'); }
    else { name(chosen); line('Select another system to see how the two connect, or click an empty area to clear.'); }
  }

  // Opens one connection, in the list and on the map. An empty id closes it.
  function pair(id) {
    second = id;
    if (id) tabTo(group(id));
    Object.keys(openers).forEach(function (k) { openers[k](k === id); });
    tiles.forEach(function (t) {
      t.classList.toggle('paired', !!id && t.dataset.id === id);
      t.classList.toggle('dim', !!id && t.dataset.id !== id && t.dataset.id !== chosen);
    });
    draw();
    address();
  }
  // Keeps the web address in step, so a link to it opens the same view.
  function address() {
    try { history.replaceState(null, '', location.pathname + (chosen ? '?system=' + chosen + (second ? '&with=' + second : '') : '') + location.hash); } catch (e) { /* not available in some previews */ }
  }

  function count(link, n, word) { link.textContent = word + (n ? ' (' + n + ')' : ''); }
  function counts() {
    if (!$('go-policy')) return;
    count($('go-policy'), rows.filter(function (r) { return r.dataset.systems.split(' ').indexOf(chosen) >= 0; }).length, 'Policy in effect');
    count($('go-updates'), items.filter(function (i) { return (i.domain_ids || []).concat(i.system_ids || []).indexOf(chosen) >= 0; }).length, 'Policy updates');
  }

  function panel() {
    var box = $('sys-one');
    box.textContent = '';
    $('sys-detail').scrollTop = 0;
    openers = {};
    box.hidden = !chosen;
    $('sys-start').hidden = !box.hidden;
    if (box.hidden) return;
    var g = group(chosen), head = add(box, 'div', '', 'sys-head'), top = add(head, 'div', '', 'sys-top ' + g);
    add(top, 'p', GROUPS.filter(function (x) { return x[0] === g; })[0][1], 'sys-kind');
    button(top, 'Start over', 'sys-clear', restart);
    var h = add(head, 'h3', names[chosen]);
    h.id = 'sys-name';
    h.tabIndex = -1;
    add(box, 'p', about[chosen] + '.', 'sys-about');
    var f = FIGURES[chosen], card = add(box, 'div', '', 'sys-fact ' + g);
    figure(card, f);
    sourceLine(card, [f[2]]);
    var p = add(box, 'p', '', 'sys-links'), go = add(p, 'a', 'Open the full page', 'btn');
    go.href = pages[chosen];
    var both = add(p, 'span');
    [['go-policy', '#in-effect'], ['go-updates', '#changing']].forEach(function (x) { var a = add(both, 'a'); a.id = x[0]; a.href = x[1]; });
    counts();
    // The connections, one kind of system at a time
    var ids = tiles.map(function (t) { return t.dataset.id; }), linked = ids.filter(function (k) { return near[k]; });
    add(box, 'h4', 'Connections');
    var tabs = add(box, 'div', '', 'sys-tabs');
    parts = {};
    GROUPS.forEach(function (x) {
      var mine = linked.filter(function (k) { return group(k) === x[0]; });
      var tab = button(tabs, x[1].replace(' systems', ''), x[0], function () { tabTo(x[0]); }), ul = add(box, 'ul', '', 'sys-links-list ' + x[0]);
      add(tab, 'span', String(mine.length));
      mine.forEach(function (k) { row(ul, k); });
      parts[x[0]] = [tab, ul];
    });
    tabTo('foundation');
    box.style.setProperty('--head', head.offsetHeight + 'px'); // the tabs stay just below the name
    var none = ids.filter(function (k) { return k !== chosen && !near[k]; }).map(function (k) { return names[k]; });
    if (none.length) add(box, 'p', 'No direct connection is documented here for: ' + none.join('; ') + '. That does not mean they are unrelated.', 'feed-note');
  }

  // Opening one connection closes another. Hold the row that was clicked where it is.
  function toggle(k) {
    var r = $('row-' + k), was = r.getBoundingClientRect().top;
    pair(second === k ? '' : k);
    move(r.getBoundingClientRect().top - was, 'instant');
    if (second) showPair(k);
  }
  function tabTo(g) {
    Object.keys(parts).forEach(function (k) { parts[k][0].setAttribute('aria-pressed', String(k === g)); parts[k][1].hidden = k !== g; });
  }
  function row(ul, k) {
    var l = near[k], li = add(ul, 'li'), b = button(li, '', 'sys-row', function () { toggle(k); }), d = add(li, 'div', '', 'sys-more');
    b.appendChild(icon(k));
    var words = add(b, 'span');
    add(words, 'strong', names[k]);
    words.appendChild(document.createTextNode(' '));
    add(words, 'span', sentence(l));
    if (national(l)) add(words, 'small', ' National or out-of-state research. No local data found.');
    d.id = 'more-' + k;
    b.id = 'row-' + k;
    b.setAttribute('aria-controls', d.id);
    if (l[5]) figure(d, l[5]);
    add(d, 'p', l[3]);
    sourceLine(d, l[4]);
    button(add(d, 'p'), 'Switch to ' + names[k], 'sys-jump', function () { choose(k); show(true); });
    openers[k] = function (open) { b.setAttribute('aria-expanded', String(open)); d.hidden = !open; li.classList.toggle('open', open); };
    openers[k](false);
    b.addEventListener('mouseenter', function () { draw(k); });
    b.addEventListener('mouseleave', function () { draw(); });
  }

  function restart() {
    var was = chosen;
    choose('');
    if (!beside()) toTop($('sys-explore'));
    pick(was).focus({ preventScroll: true });
  }
  function headerHeight() { return document.querySelector('.site-header').offsetHeight; }
  function toTop(e) { window.scrollBy({ top: e.getBoundingClientRect().top - headerHeight() - 16, behavior: 'instant' }); }
  // On a wide screen the panel sits beside the map and scrolls by itself, so the page never moves.
  function beside() { return getComputedStyle($('sys-detail')).overflowY === 'auto'; }
  function move(by, how) {
    (beside() ? $('sys-detail') : window).scrollBy({ top: by, behavior: how || (matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth') });
  }
  // On a small screen the panel is below the map: go to it only when it is out of view.
  function show(focus) {
    var top = $('sys-detail').getBoundingClientRect().top;
    if (!beside() && (top < headerHeight() || top > window.innerHeight * 0.8)) toTop($('sys-detail'));
    if (focus) $('sys-name').focus({ preventScroll: true });
  }
  // Bring one open connection into view, moving only as far as needed.
  function showPair(id) {
    var r = $('row-' + id);
    if (!r) return;
    var view = $('sys-detail').getBoundingClientRect(), wide = beside(), at = r.getBoundingClientRect().top;
    var room = at - (wide ? view.top + document.querySelector('.sys-head').offsetHeight + document.querySelector('.sys-tabs').offsetHeight : headerHeight() + $('sys-name').offsetHeight + 8);
    var below = r.parentNode.getBoundingClientRect().bottom + 8 - (wide ? view.bottom : window.innerHeight);
    if (room < 0 || below > 0) move(room < 0 ? room : Math.min(room, below));
  }

  function choose(id) {
    chosen = id;
    unsorted = false;
    second = '';
    shown = PAGE;
    near = {};
    LINKS.forEach(function (l) { if (l[0] === id) near[l[1]] = l; if (l[1] === id) near[l[0]] = l; });
    tiles.forEach(function (t) {
      var me = t.dataset.id;
      t.setAttribute('aria-pressed', String(me === id));
      t.classList.remove('paired', 'dim');
      t.classList.toggle('unlinked', !!id && me !== id && !near[me]);
    });
    draw();
    address();
    $('feed-part').value = $('policy-part').value = id;
    allPolicies = false;
    policies();
    panel();
    list();
  }

  // Keyword search in the two policy lists. It uses the minutes search's engine (search-engine.js), and that search's list
  // of related words (synonyms.json), which is loaded the first time someone uses a keyword field.
  // It looks in the text a visitor can see, except the dates and the system names, which have their own filters.
  var finder = window.NAMHCSearch, related = null, lists = {};
  function bills(s) { // "H.R. 5434", "HR 5434" and "HR5434" are all read as "hr 5434"
    return s.replace(/\b([hs])\.\s?(?=r)/gi, '$1').replace(/\b([hs]j?(?:r|res|b)?)\.?\s?(?=\d)/gi, '$1 ');
  }
  function textNodes(li) {
    var walk = document.createTreeWalker(li, NodeFilter.SHOW_TEXT), out = [], n;
    while ((n = walk.nextNode())) if (!n.parentNode.matches('time, .policy-since, .feed-note')) out.push(n);
    return out;
  }
  function policyText(li) { return textNodes(li).map(function (n) { return n.data; }).join(' '); }
  function itemText(i) { return [i.title, i.status, i.source].join(' '); }

  // Returns null when nothing is typed, or the terms to highlight and a test for each row (by its place in the list).
  function keyword(which, all, text) {
    var typed = $(which + '-words').value.trim();
    if (!typed || !finder) return null;
    if (!lists[which]) {
      var ix = finder.build({ meetings: all.map(function (x) { return { sections: [{ heading: '', text: [bills(text(x))] }] }; }) }, related);
      var seqs = all.map(function () { return ''; });
      ix.passages.forEach(function (p) { seqs[p.mi] += p.seq; });
      lists[which] = { ix: ix, seqs: seqs };
    }
    var list = lists[which];
    var ideas = finder.search(list.ix, bills(typed)).ideas.map(function (idea) {
      var key = idea.terms[0].key;
      var group = list.ix.groups.filter(function (g) { return g.some(function (t) { return t.key === key; }); });
      return {
        // One word of a known phrase is not enough by itself, unless the word is also listed as meaning the same.
        // A number has to be the one typed, or start with it, never a close one.
        terms: idea.terms.filter(function (t) {
          if (t.part) return group.some(function (g) { return g.some(function (x) { return x.key === t.key; }); });
          return !(t.guess && /^\d+$/.test(key) && t.key.indexOf(key) !== 0);
        }),
        parts: idea.terms.filter(function (t) { return t.part; })
      };
    });
    if (!ideas.length) return null;
    return {
      typed: typed,
      ideas: ideas,
      fits: function (n) {
        var has = function (t) { return list.seqs[n].indexOf(' ' + t.key + ' ') >= 0; };
        return ideas.every(function (i) { return i.terms.some(has) || (i.parts.length > 1 && i.parts.every(has)); });
      }
    };
  }
  function highlight(li, search) {
    [].slice.call(li.querySelectorAll('mark')).forEach(function (m) { var p = m.parentNode; m.replaceWith(m.textContent); p.normalize(); });
    if (search) textNodes(li).forEach(function (n) {
      finder.marks(search.ideas, n.data).reverse().forEach(function (r) { // from the end, so earlier places stay right
        var word = n.splitText(r[0]), m = document.createElement('mark');
        word.splitText(r[1] - r[0]);
        word.replaceWith(m);
        m.appendChild(word);
      });
    });
  }
  function none(what, search, others) {
    return 'No ' + what + ' match ' + (search ? '\u201c' + search.typed + '\u201d' + (others ? ' with the other filters you selected.' : '.') : 'this selection.');
  }
  // Runs a moment after the typing stops.
  function onWords(which, run) {
    var box = $(which + '-words'), wait;
    if (!finder) { box.parentNode.hidden = true; return; }
    box.addEventListener('input', function () { clearTimeout(wait); wait = setTimeout(run, 250); });
    box.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter') return;
      clearTimeout(wait);
      run();
      if (matchMedia('(pointer: coarse)').matches) box.blur(); // puts the phone's keyboard away
    });
    box.addEventListener('focus', function () {
      if (related) return;
      related = [];
      fetch('../stay-informed/search/synonyms.json').then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(function (s) {
        related = s.groups;
        lists = {};
        if ($('policy-words').value) policies();
        if ($('feed-words').value) list();
      }).catch(function () { /* the search still works, without related words */ });
    });
  }

  // The policy list is plain HTML in the page; this only hides the rows that do not match.
  function policies() {
    var level = $('policy-level').value, kind = $('policy-kind').value, n = 0;
    var search = keyword('policy', rows, policyText);
    rows.forEach(function (r, at) {
      var hit = (!chosen || r.dataset.systems.split(' ').indexOf(chosen) >= 0) && (!level || r.dataset.level === level) && (!kind || r.dataset.kind === kind) && (!search || search.fits(at));
      if (hit) n++;
      r.hidden = !hit || (!allPolicies && n > PAGE);
      highlight(r, hit && search);
    });
    $('policy-count').textContent = n ? 'Showing ' + (allPolicies ? n : Math.min(PAGE, n)) + ' of ' + n + (n === 1 ? ' policy.' : ' policies.') : none('policies', search, chosen || level || kind);
    $('policy-more').hidden = allPolicies || n <= PAGE;
  }

  function list() {
    var type = $('feed-type').value, ul = $('feed-list'), search = keyword('feed', items, itemText);
    var hits = items.filter(function (i, at) {
      var parts = (i.domain_ids || []).concat(i.system_ids || []);
      return (unsorted ? !(i.domain_ids || []).length : !chosen || parts.indexOf(chosen) >= 0) && (!type || i.type === type) && (!search || search.fits(at));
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
      highlight(li, search);
    });
    $('feed-count').textContent = hits.length ? 'Showing ' + Math.min(shown, hits.length) + ' of ' + hits.length + (hits.length === 1 ? ' item.' : ' items.') : none('items', search, chosen || unsorted || type);
    $('feed-more').hidden = hits.length <= shown;
  }

  function start(feed) {
    items = feed.items || [];
    delete lists.feed;
    $('feed-checked').textContent = feed.checked_at ? 'Last checked ' + day(feed.checked_at) + '.' : 'The daily check has not started yet.';
    var box = $('feed-sources');
    (feed.sources || []).forEach(function (s) {
      var li = add(box, 'li'), a = add(li, 'a', s.name);
      if (/^https:\/\//.test(s.home)) { a.href = s.home; a.target = '_blank'; a.rel = 'noopener'; }
      li.appendChild(document.createTextNode(' · ' + (s.note || (s.last_checked ? 'last checked ' + day(s.last_checked) : 'not checked yet')) + (s.credit ? ' · ' + s.credit : '')));
    });
    $('feed-tools').hidden = false;
    counts();
    list();
  }

  // First choice: a system. Second choice: how the two connect. The chosen system again: start over.
  tiles.forEach(function (t) {
    var id = t.dataset.id;
    t.addEventListener('click', function () {
      if (chosen === id) return choose('');
      if (!chosen) { choose(id); show(false); return; }
      if (second === id) return pair('');
      pair(near[id] ? id : '');
      if (near[id]) showPair(id); else draw(id);
    });
    t.addEventListener('mouseenter', function () { draw(id); });
    t.addEventListener('mouseleave', function () { draw(); });
    t.addEventListener('focus', function () { if (t.matches(':focus-visible')) draw(id); });
    t.addEventListener('blur', function () { draw(); });
  });
  [].slice.call(document.querySelectorAll('.sys-topic')).forEach(function (t) {
    t.addEventListener('click', function () {
      choose(t.dataset.a);
      pair(t.dataset.b);
      $('row-' + t.dataset.b).focus({ preventScroll: true });
      showPair(t.dataset.b);
    });
  });
  $('sys-explore').addEventListener('keydown', function (e) { if (e.key === 'Escape' && chosen) restart(); });
  // A click on an empty part of this section clears the selection.
  $('parts').addEventListener('click', function (e) {
    if (chosen && !e.target.closest('#sys-detail, a, button, summary, #sys-all') && !String(window.getSelection())) choose('');
  });
  $('sys-explore').hidden = false;
  $('sys-all').open = false;
  tiles.forEach(function (t) { ['feed-part', 'policy-part'].forEach(function (s) { add($(s), 'option', names[t.dataset.id]).value = t.dataset.id; }); });
  add($('feed-part'), 'option', 'Not yet classified').value = 'none';
  Object.keys(TYPES).forEach(function (k) { add($('feed-type'), 'option', TYPES[k]).value = k; });
  $('feed-part').addEventListener('change', function () {
    if (this.value === 'none') { choose(''); unsorted = true; this.value = 'none'; list(); } else choose(this.value);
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
  onWords('policy', function () { allPolicies = false; policies(); });
  onWords('feed', function () { shown = PAGE; list(); });
  $('policy-tools').hidden = false;
  var asked = (/[?&]system=([a-z-]+)/.exec(location.search) || [])[1]; // system pages link here with their own system chosen
  var also = (/[?&]with=([a-z-]+)/.exec(location.search) || [])[1];
  if (names[asked]) {
    choose(asked);
    if (near[also]) pair(also);
    if (!location.hash) { toTop($('sys-explore')); if (second) showPair(second); }
    if (location.hash) { var target = $(location.hash.slice(1)); if (target) target.scrollIntoView({ behavior: 'instant' }); }
  } else { draw(); panel(); policies(); }
  if (window.POLICY_FEED) start(window.POLICY_FEED);
  else fetch(FEED).then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(start).catch(function () {
    $('feed-checked').textContent = 'The list could not be loaded just now. Please try again later.';
  });
})();
