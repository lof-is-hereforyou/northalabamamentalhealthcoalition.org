/* Links to a meeting inside a folded year (for example #materials-2026-12-08) open that year first.
   Links to #latest-meeting (sent in the minutes email, and via /minutes/) land on the latest-meeting card. */
(function () {
  function openTo(hash) {
    if (!hash || hash.length < 2) return;
    var el = document.getElementById(decodeURIComponent(hash.slice(1)));
    if (!el) return;
    var d = el.closest('details');
    if (d && !d.open) { d.open = true; el.scrollIntoView(); }
  }
  window.addEventListener('hashchange', function () { openTo(location.hash); });
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a) openTo(a.getAttribute('href'));
  });
  // Keep linked spots clear of the sticky header, whatever its height on this screen.
  var header = document.querySelector('.site-header');
  function pad() { if (header) document.documentElement.style.scrollPaddingTop = (header.offsetHeight + 16) + 'px'; }
  pad();
  window.addEventListener('resize', pad);
  openTo(location.hash);
  if (location.hash.length > 1) {
    var t = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (t) t.scrollIntoView();
  }
})();
