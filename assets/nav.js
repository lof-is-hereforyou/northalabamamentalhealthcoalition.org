/* Phone menu for the NAMHC site (2026-12-15).
   On narrow screens the main menu folds behind a "Menu" button next to the logo; Get Involved
   stays visible. Without JavaScript the button stays hidden and the menu simply shows as a list. */
(function () {
  var btn = document.querySelector('.nav-toggle');
  var nav = document.getElementById('main-nav');
  if (!btn || !nav) return;
  // Only with the stylesheet that knows the menu (an old cached copy would show a bare button).
  if (!getComputedStyle(document.documentElement).getPropertyValue('--nav-menu').trim()) return;
  var root = document.documentElement, label = btn.querySelector('.nav-toggle-label');
  root.classList.add('js-nav');
  btn.hidden = false;

  function isOpen() { return btn.getAttribute('aria-expanded') === 'true'; }
  function set(open, focusBack) {
    btn.setAttribute('aria-expanded', String(open));
    root.classList.toggle('nav-open', open);
    if (label) label.textContent = open ? 'Close' : 'Menu';
    if (open) {
      var first = nav.querySelector('a');
      if (first) first.focus();
    } else if (focusBack) {
      btn.focus();
    }
  }
  btn.addEventListener('click', function () { set(!isOpen(), false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && isOpen()) { set(false, true); }
  });
  document.addEventListener('click', function (e) {
    if (isOpen() && !nav.contains(e.target) && !btn.contains(e.target)) set(false, false);
  });
  nav.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('a') && isOpen()) set(false, false);
  });
  // Tabbing past the last link closes the menu.
  nav.addEventListener('focusout', function (e) {
    if (isOpen() && e.relatedTarget && !nav.contains(e.relatedTarget) && e.relatedTarget !== btn) set(false, false);
  });
  // Back on a wide screen, the menu is just the menu again.
  var wide = window.matchMedia('(min-width: 60.01rem)');
  (wide.addEventListener ? wide.addEventListener.bind(wide, 'change') : wide.addListener.bind(wide))(function () { if (wide.matches && isOpen()) set(false, false); });
})();
