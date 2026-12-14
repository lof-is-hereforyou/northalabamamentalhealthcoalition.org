/* "Making an impact" cards on the About page: every card the same size,
   with a "Read more" button that opens the full text.
   Without JavaScript the cards simply show all their text. */
(function () {
  var list = document.querySelector('.impact');
  if (!list || document.documentElement.classList.contains('lofed-edit')) return;
  list.classList.add('impact-clamped');
  list.querySelectorAll('.impact-body').forEach(function (body) {
    var li = body.parentNode;
    if (body.scrollHeight <= body.clientHeight + 2) { li.classList.add('impact-short'); return; }
    var title = (li.querySelector('h3') || {}).textContent || '';
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'impact-more';
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-controls', body.id);
    btn.innerHTML = 'Read more<span class="visually-hidden"> about ' + title.replace(/[<&]/g, '') + '</span>';
    btn.addEventListener('click', function () {
      var open = btn.getAttribute('aria-expanded') === 'true';
      btn.setAttribute('aria-expanded', String(!open));
      li.classList.toggle('is-open', !open);
      btn.firstChild.nodeValue = open ? 'Read more' : 'Show less';
    });
    li.appendChild(btn);
  });
})();
