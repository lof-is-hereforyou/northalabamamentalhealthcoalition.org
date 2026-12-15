/* Next coalition meeting (2026-12-15).
   Works out the next 2nd Tuesday at 11:00 AM and shows it in each .meeting-box, with
   Add to calendar links. Without JavaScript the box keeps its "2nd Tuesday" sentence.

   If a meeting moves or is cancelled, add its month here (then publish):
     '2027-03': '2027-03-17'      moved to another day (same 11:00 AM time)
     '2027-03': '2027-03-17 13:00' moved day and time (24-hour clock)
     '2027-07': 'cancelled'       no meeting that month */
var NAMHC_MEETING_CHANGES = {
};

(function () {
  var boxes = document.querySelectorAll('.meeting-box');
  if (!boxes.length) return;
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var LENGTH_MIN = 90;   // 11:00-12:00 meeting, then 30 minutes of collaboration and action planning
  var PLACE = 'Community Room, WellStone, 4040 Memorial Parkway SW, Huntsville, AL 35802';
  function pad(n) { return (n < 10 ? '0' : '') + n; }

  function meetingIn(y, m) {           // m is 0-11; returns {y, m, d, h, min} or null
    var key = y + '-' + pad(m + 1), ch = NAMHC_MEETING_CHANGES[key];
    if (ch === 'cancelled') return null;
    if (ch) {
      var p = ch.match(/^(\d{4})-(\d\d)-(\d\d)(?: (\d\d?):(\d\d))?$/);
      if (p) return { y: +p[1], m: +p[2] - 1, d: +p[3], h: p[4] ? +p[4] : 11, min: p[5] ? +p[5] : 0 };
    }
    var first = new Date(y, m, 1).getDay();
    return { y: y, m: m, d: 1 + ((2 - first + 7) % 7) + 7, h: 11, min: 0 };
  }

  var now = new Date(), next = null;
  for (var i = 0; i < 14 && !next; i++) {
    var y = now.getFullYear() + Math.floor((now.getMonth() + i) / 12), m = (now.getMonth() + i) % 12;
    var mt = meetingIn(y, m);
    if (mt && new Date(mt.y, mt.m, mt.d, mt.h, mt.min + LENGTH_MIN) > now) next = mt;
  }
  if (!next) return;

  var start = new Date(next.y, next.m, next.d, next.h, next.min);
  var end = new Date(start.getTime() + LENGTH_MIN * 60000);
  var h12 = ((next.h + 11) % 12) + 1, ampm = next.h < 12 ? 'AM' : 'PM';
  var endMain = new Date(start.getTime() + 60 * 60000);
  var eh = endMain.getHours(), eh12 = ((eh + 11) % 12) + 1;
  // Date and time are kept whole (no-break spaces), so a narrow card breaks between them, never inside.
  var dateText = DAYS[start.getDay()] + ', ' + MONTHS[next.m] + ' ' + next.d + ', ' + next.y;
  var timeText = h12 + ':' + pad(next.min) + '\u00a0' + ampm + '\u00a0–\u00a0' + eh12 + ':' + pad(endMain.getMinutes()) + '\u00a0' + (eh < 12 ? 'AM' : 'PM');
  function stamp(t) { return t.getFullYear() + pad(t.getMonth() + 1) + pad(t.getDate()) + 'T' + pad(t.getHours()) + pad(t.getMinutes()) + '00'; }
  var title = 'North Alabama Mental Health Coalition meeting';
  var details = 'Monthly NAMHC meeting, 11:00 AM to 12:00 PM, followed by 30 minutes of collaboration and action planning. Open to anyone committed to improving mental health care. https://northalabamamentalhealthcoalition.org/';
  var google = 'https://calendar.google.com/calendar/render?action=TEMPLATE&text=' + encodeURIComponent(title) +
    '&dates=' + stamp(start) + '/' + stamp(end) + '&ctz=America/Chicago&location=' + encodeURIComponent(PLACE) +
    '&details=' + encodeURIComponent(details);
  var ics = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//NAMHC//Next meeting//EN', 'BEGIN:VEVENT',
    'UID:namhc-' + stamp(start) + '@northalabamamentalhealthcoalition.org', 'DTSTAMP:' + stamp(now),
    'DTSTART;TZID=America/Chicago:' + stamp(start), 'DTEND;TZID=America/Chicago:' + stamp(end),
    'SUMMARY:' + title, 'LOCATION:' + PLACE.replace(/,/g, '\\,'), 'DESCRIPTION:' + details.replace(/,/g, '\\,'),
    'END:VEVENT', 'END:VCALENDAR'].join('\r\n');
  var icsHref = 'data:text/calendar;charset=utf-8,' + encodeURIComponent(ics);

  // Search engines: describe the next meeting as an event (only once per page).
  if (!document.getElementById('namhc-event-ld')) {
    var iso = function (t) { return t.getFullYear() + '-' + pad(t.getMonth() + 1) + '-' + pad(t.getDate()) + 'T' + pad(t.getHours()) + ':' + pad(t.getMinutes()) + ':00'; };
    var tz = -start.getTimezoneOffset(), off = (tz >= 0 ? '+' : '-') + pad(Math.floor(Math.abs(tz) / 60)) + ':' + pad(Math.abs(tz) % 60);
    var ld = document.createElement('script');
    ld.type = 'application/ld+json'; ld.id = 'namhc-event-ld';
    ld.textContent = JSON.stringify({
      '@context': 'https://schema.org', '@type': 'Event', name: title,
      description: 'Monthly meeting, 11:00 AM to 12:00 PM, followed by 30 minutes of collaboration and action planning. Open to anyone committed to improving mental health care.',
      startDate: iso(start) + off, endDate: iso(end) + off,
      eventAttendanceMode: 'https://schema.org/OfflineEventAttendanceMode', eventStatus: 'https://schema.org/EventScheduled',
      isAccessibleForFree: true,
      location: { '@type': 'Place', name: 'Community Room, WellStone',
        address: { '@type': 'PostalAddress', streetAddress: '4040 Memorial Parkway SW', addressLocality: 'Huntsville', addressRegion: 'AL', postalCode: '35802', addressCountry: 'US' } },
      organizer: { '@type': 'Organization', name: 'North Alabama Mental Health Coalition', url: 'https://northalabamamentalhealthcoalition.org/' }
    });
    document.head.appendChild(ld);
  }

  [].forEach.call(boxes, function (box) {
    var when = box.querySelector('.next-date');
    if (when) {
      var txt = when.querySelector('.next-date-text');
      txt.textContent = '';
      var d = document.createElement('span'); d.className = 'nd-date'; d.textContent = dateText;
      var tm = document.createElement('span'); tm.className = 'nd-time'; tm.textContent = timeText;
      txt.appendChild(d); txt.appendChild(document.createTextNode(' ')); txt.appendChild(tm);
      when.hidden = false;
    }
    var add = box.querySelector('.add-to-calendar');
    if (add) {
      add.querySelector('.cal-google').href = google;
      var a = add.querySelector('.cal-ics');
      a.href = icsHref;
      a.setAttribute('download', 'namhc-meeting-' + next.y + '-' + pad(next.m + 1) + '-' + pad(next.d) + '.ics');
      add.hidden = false;
    }
  });
})();
