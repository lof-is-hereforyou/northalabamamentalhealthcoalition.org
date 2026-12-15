/* Links to a meeting inside a folded year (for example #materials-2026-12-08) open that year first. */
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
  openTo(location.hash);
})();
