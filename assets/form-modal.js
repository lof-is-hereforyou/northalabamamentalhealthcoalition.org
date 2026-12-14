/* Opens the coalition's Google Form in a pop-up over the page.
   Any link with data-form-modal opens it; the link itself still goes to the
   form, so it works without JavaScript or if the pop-up is blocked.
   Uses the native <dialog>: Esc closes it and focus stays inside while open. */
(function () {
  'use strict';
  if (typeof HTMLDialogElement !== 'function') return;  // old browsers: plain link
  var dlg, frame, opener;

  function build() {
    dlg = document.createElement('dialog');
    dlg.className = 'form-modal';
    dlg.setAttribute('aria-labelledby', 'form-modal-title');
    dlg.innerHTML =
      '<div class="form-modal-top">' +
        '<h2 id="form-modal-title">Contact the coalition</h2>' +
        '<button type="button" class="form-modal-close" aria-label="Close">&times;</button>' +
      '</div>' +
      '<iframe title="Contact the North Alabama Mental Health Coalition" loading="lazy"></iframe>' +
      '<p class="note form-modal-alt">Form not loading? <a target="_blank" rel="noopener">Open it in Google Forms</a>.</p>';
    document.body.appendChild(dlg);
    frame = dlg.querySelector('iframe');
    dlg.querySelector('.form-modal-close').addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });  // click on the backdrop
    dlg.addEventListener('close', function () {
      document.documentElement.classList.remove('form-modal-open');
      if (opener) opener.focus();
    });
  }

  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[data-form-modal]');
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    if (document.documentElement.classList.contains('lofed-edit')) return;  // Sitebuilder edit mode
    e.preventDefault();
    if (!dlg) build();
    var url = a.href.split('?')[0];
    if (frame.getAttribute('src') !== url + '?embedded=true') frame.setAttribute('src', url + '?embedded=true');
    dlg.querySelector('.form-modal-alt a').href = url;
    opener = a;
    document.documentElement.classList.add('form-modal-open');
    dlg.showModal();
    dlg.querySelector('.form-modal-close').focus();
  });
})();
