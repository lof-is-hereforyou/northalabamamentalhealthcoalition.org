/* Partners wall on Resources: one grid of logos, with chips to show one group at a time.
   Without JavaScript every logo shows, and the group names stay available to screen readers. */
(function () {
  var wall = document.querySelector('.partner-wall');
  if (!wall || document.documentElement.classList.contains('lofed-edit')) return;
  var heads = [].slice.call(wall.querySelectorAll('.partner-group'));
  if (heads.length < 2) return;
  var bar = document.createElement('div');
  bar.className = 'partner-chips';
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'Show partners');
  function chip(label, list) {
    var b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.setAttribute('aria-pressed', list ? 'false' : 'true');
    b.addEventListener('click', function () {
      [].forEach.call(bar.children, function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      heads.forEach(function (h) {
        var ul = h.nextElementSibling;
        if (ul) [].forEach.call(ul.children, function (li) { li.hidden = !!list && ul !== list; });
      });
    });
    bar.appendChild(b);
  }
  chip('All', null);
  heads.forEach(function (h) { chip(h.textContent, h.nextElementSibling); });
  wall.parentNode.insertBefore(bar, wall);
})();
