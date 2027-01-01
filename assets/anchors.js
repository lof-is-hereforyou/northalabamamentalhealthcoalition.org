/* Links to a spot on a page.
   - A meeting inside a folded year (for example #materials-2026-12-08) opens that year first.
   - /minutes/ (the link in the minutes email) sends people to #minutes: the top of the
     Meeting minutes section, with its heading and the latest-meeting card in view.
     #latest-meeting, used briefly on 2026-12-15, goes to the same place.
   - The page lands just below the sticky header, whatever its height on this screen, and
     lands again once fonts and images have loaded, unless the visitor has started scrolling. */
(function () {
  var ALIAS = { 'latest-meeting': 'minutes' };
  var header = document.querySelector('.site-header');
  function target(hash) {
    if (!hash || hash.length < 2) return null;
    var id = decodeURIComponent(hash.slice(1));
    return document.getElementById(ALIAS[id] || id);
  }
  function headerH() { return header ? header.offsetHeight : 0; }
  function land(el) {
    var top = el.getBoundingClientRect().top + window.pageYOffset - headerH();
    window.scrollTo({ top: Math.max(0, top), behavior: 'instant' });
  }
  // A section that is still fading in (assets/motion.js) is shown at once, so its
  // final position is the one we scroll to.
  function show(el) {
    var w = el.closest('.wrap') || el.querySelector('.wrap');
    if (w && !w.classList.contains('in')) { w.style.transition = 'none'; w.classList.add('in'); }
  }
  function openTo(hash) {
    var el = target(hash);
    if (!el) return null;
    var d = el.closest('details');
    if (d && !d.open) d.open = true;
    return el;
  }
  function pad() { document.documentElement.style.scrollPaddingTop = headerH() + 'px'; }
  pad();
  window.addEventListener('resize', pad);

  window.addEventListener('hashchange', function () { var el = openTo(location.hash); if (el) { show(el); land(el); } });
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a) return;
    var href = a.getAttribute('href'), el = openTo(href);
    if (!el) return;
    e.preventDefault();
    if (href !== location.hash) history.pushState(null, '', href);
    show(el);
    land(el);
  });

  var first = openTo(location.hash);
  if (!first) return;
  var moved = false;
  ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (t) {
    window.addEventListener(t, function () { moved = true; }, { once: true, passive: true });
  });
  function again() { if (!moved) land(first); }
  again();
  window.addEventListener('load', function () { again(); setTimeout(again, 300); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(again);
})();

/* Stay Informed, "On this page": names the latest minutes, read from the latest-meeting card
   lower on the page, so nobody has to update the date by hand. */
(function () {
  var line = document.querySelector('.on-page .latest-date'), card = document.querySelector('.latest-minutes h3');
  if (line && card) line.textContent = 'Published minutes since 2022. The latest is ' + card.textContent.trim();
})();
