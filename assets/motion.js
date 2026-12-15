/* Gentle motion for the NAMHC site (2026-12-15).
   Sections fade up as they scroll into view. Nothing moves for visitors who ask their
   device for reduced motion, and without JavaScript everything simply shows. */
/* Footer: keep the copyright year current. */
(function () {
  var y = document.querySelectorAll('.this-year'), now = String(new Date().getFullYear());
  for (var i = 0; i < y.length; i++) y[i].textContent = now;
})();

(function () {
  var root = document.documentElement;
  if (!('IntersectionObserver' in window)) return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var els = [].slice.call(document.querySelectorAll('main > section:not(.page-title):not(.hero) > .wrap'));
  if (!els.length) return;
  root.classList.add('motion');
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
    });
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
  // A link to a spot on the page (#minutes) shows that section at once, without
  // the fade, so the page lands exactly on it.
  var id = location.hash.length > 1 && decodeURIComponent(location.hash.slice(1));
  var t = id && document.getElementById(id === 'latest-meeting' ? 'minutes' : id);
  els.forEach(function (el) {
    if (t && (el.contains(t) || t.contains(el))) { el.style.transition = 'none'; el.classList.add('in'); }
    else if (el.getBoundingClientRect().top < window.innerHeight * 0.92) el.classList.add('in');
    else io.observe(el);
  });
})();
