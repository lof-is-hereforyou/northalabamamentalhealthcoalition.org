/* Calendar page: on narrow screens show the calendar as a list (agenda view); the month grid is too cramped on a phone. */
(function () {
  var f = document.querySelector('.calendar-embed');
  if (!f || !window.matchMedia || !window.matchMedia('(max-width: 40rem)').matches) return;
  f.src = f.src.replace('mode=MONTH', 'mode=AGENDA');
})();
