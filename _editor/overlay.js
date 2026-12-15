/* NAMHC site editor (copy of the Little Orange Fish one): in-page controls.
   Loaded only by the local editor (editor.py). Never saved into the pages. */
(function () {
  'use strict';
  var PAGE = document.currentScript.getAttribute('data-page');
  var API = '/__editor/api/';
  var mode = 'edit';
  try { mode = localStorage.getItem('lofed-mode') || 'edit'; } catch (e) {}
  var editing = null;
  var status = null;

  // ---------- helpers
  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k.slice(0, 2) === 'on') n.addEventListener(k.slice(2), attrs[k]);
      else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) n.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return n;
  }
  function norm(s) { return (s || '').replace(/\s+/g, ' ').trim(); }
  function digits(s) { return (s || '').replace(/\D/g, ''); }
  function post(name, body) {
    return fetch(API + name, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-LOF-Editor': '1' },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json(); })
      .catch(function () { return { ok: false, message: 'The editor is not responding. Is its Terminal window still open?' }; });
  }
  function get(name) {
    return fetch(API + name, { cache: 'no-store' }).then(function (r) { return r.json(); });
  }
  function inUI(node) { return node && node.closest && node.closest('.lofed'); }

  // ---------- toast
  var toastTimer;
  var toastBox = el('div', { 'class': 'lofed lofed-toast', role: 'status', 'aria-live': 'polite' });
  toastBox.addEventListener('click', function () { toastBox.className = 'lofed lofed-toast'; });
  function toast(msg, bad) {
    toastBox.textContent = msg;
    toastBox.className = 'lofed lofed-toast lofed-show' + (bad ? ' lofed-bad' : '');
    // Problems: dark red text on a pale card, above any open dialog, kept until
    // clicked so long messages (git output) can be read in full.
    var css = bad ? { background: '#FEF2F2', color: '#7F1D1D', border: '2px solid #B91C1C', zIndex: '2147483003',
      pointerEvents: 'auto', cursor: 'pointer', whiteSpace: 'pre-wrap', maxHeight: '45vh', overflow: 'auto', fontSize: '15px' }
      : { background: '', color: '', border: '', zIndex: '', pointerEvents: '', cursor: '', whiteSpace: '', maxHeight: '', overflow: '', fontSize: '' };
    for (var k in css) toastBox.style[k] = css[k];
    toastBox.title = bad ? 'Click to close' : '';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastBox.className = 'lofed lofed-toast'; }, bad ? 60000 : 3500);
  }

  // ---------- modal
  var modalWrap = null;
  function closeModal() { if (modalWrap) { modalWrap.remove(); modalWrap = null; } }
  function modal(title, body, buttons) {
    closeModal();
    var foot = el('div', { 'class': 'lofed-foot' }, buttons);
    var box = el('div', { 'class': 'lofed-box', role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
      [el('h2', { text: title }), body, foot]);
    modalWrap = el('div', { 'class': 'lofed lofed-modal' }, [box]);
    modalWrap.addEventListener('mousedown', function (e) { if (e.target === modalWrap) closeModal(); });
    document.body.appendChild(modalWrap);
    var first = box.querySelector('input, textarea, button');
    if (first) first.focus();
    return box;
  }
  function btn(label, onclick, kind) {
    return el('button', { type: 'button', 'class': 'lofed-btn' + (kind ? ' lofed-' + kind : ''), text: label, onclick: onclick });
  }
  function ask(title, lines, yesLabel) {
    return new Promise(function (resolve) {
      var body = el('div', {}, lines.map(function (l) { return el('p', { text: l }); }));
      modal(title, body, [
        btn('Cancel', function () { closeModal(); resolve(false); }),
        btn(yesLabel || 'Confirm', function () { closeModal(); resolve(true); }, 'primary')
      ]);
    });
  }

  // ---------- toolbar
  var countLabel = el('span', { 'class': 'lofed-count', text: '' });
  var modeBtn = btn('', function () { setMode(mode === 'edit' ? 'browse' : 'edit'); });
  var fx = true;
  try { fx = localStorage.getItem('lofed-fx') !== 'off'; } catch (e) {}
  var fxBtn = btn('', function () { setFx(!fx); });
  var undoBtn = btn('Undo', doUndo);
  var staleNote = el('span', { 'class': 'lofed-stale', hidden: '', text: 'The Sitebuilder was updated. Double-click edit.command again, then reload this page.' });
  var bar = el('div', { 'class': 'lofed lofed-bar' }, [
    el('strong', { text: 'NAMHC Sitebuilder' }),
    modeBtn,
    fxBtn,
    countLabel,
    staleNote,
    el('span', { 'class': 'lofed-gap' }),
    undoBtn,
    btn('Minutes & resources', function () { location.href = '/__editor/desk#' + (location.pathname.indexOf('/resources/') === 0 ? 'resources' : 'minutes'); }),
    btn('Changes', showChanges),
    btn('Publish to staging', showPublish, 'primary'),
    btn('Go live', showGoLive, 'danger')
  ]);

  function setMode(m) {
    mode = m;
    try { localStorage.setItem('lofed-mode', m); } catch (e) {}
    document.documentElement.classList.toggle('lofed-edit', m === 'edit');
    modeBtn.textContent = m === 'edit' ? 'Editing: click text, a photo, or point at a link' : 'Browsing: links work normally';
    modeBtn.className = 'lofed-btn lofed-mode' + (m === 'edit' ? ' lofed-on' : '');
    modeBtn.title = m === 'edit' ? 'Click text or a photo to edit it. Select words and choose Add link to make a link. Point at a link and choose Change link or Remove link. Switch to browsing so links can be clicked (or hold Cmd and click a link).' : 'Switch to editing';
    if (m !== 'edit') hideChip();
  }

  // Scroll effects (for example the home page mission zoom) run in the Sitebuilder by default, so what
  // you edit is what visitors see. Switch them off to edit a section without it moving.
  function setFx(on) {
    fx = on;
    try { localStorage.setItem('lofed-fx', on ? 'on' : 'off'); } catch (e) {}
    document.documentElement.classList.toggle('lofed-fxoff', !on);
    fxBtn.textContent = on ? 'Scroll effects: on' : 'Scroll effects: off';
    fxBtn.className = 'lofed-btn lofed-mode' + (on ? ' lofed-on' : '');
    fxBtn.title = on ? 'Scroll effects show as visitors will see them. Switch off to edit a section without it moving.' : 'Switch on to see scroll effects as visitors will.';
  }

  function refresh() {
    return get('status').then(function (s) {
      status = s;
      var n = s.changed.length;
      var parts = [];
      if (n) parts.push(n + ' file' + (n === 1 ? '' : 's') + ' changed, not published');
      else if (s.unpushed) parts.push('Saved versions waiting to publish');
      else parts.push('Everything is published to staging');
      if (s.branch !== 'staging') parts.push('WARNING: on branch "' + s.branch + '"');
      countLabel.textContent = parts.join(' · ');
      var stale = !s.build || s.build !== s.disk_build;
      staleNote.hidden = !stale;
      if (stale) hideChip();
      undoBtn.disabled = !s.can_undo;
      return s;
    }).catch(function () { countLabel.textContent = 'Editor not responding'; });
  }

  // ---------- text editing
  function startEdit(span) {
    if (editing) return;
    editing = span;
    span.setAttribute('data-lof-orig', span.textContent);
    try { span.contentEditable = 'plaintext-only'; } catch (e) { span.contentEditable = 'true'; }
    if (span.contentEditable !== 'plaintext-only') span.contentEditable = 'true';
    span.classList.add('lofed-editing');
    span.focus();
  }
  function stopEdit(span, text) {
    span.contentEditable = 'false';
    span.removeAttribute('contenteditable');
    span.classList.remove('lofed-editing');
    if (text !== undefined) span.textContent = text;
    span.removeAttribute('data-lof-orig');
    editing = null;
  }
  function finishEdit(span, cancel) {
    var orig = span.getAttribute('data-lof-orig');
    if (orig === null) return;
    var text = norm(span.textContent);
    if (cancel || text === norm(orig)) { stopEdit(span, orig); return; }
    if (!text) {
      stopEdit(span, orig);
      toast('Text can’t be left empty. Removing a piece of the page is a structural change; ask Claude.', true);
      return;
    }
    span.contentEditable = 'false';
    span.classList.remove('lofed-editing');
    var link = span.getAttribute('data-lof-link');
    var gate = Promise.resolve(true);
    if ((link === 'tel' || link === 'sms') && digits(text) && digits(text) !== digits(orig)) {
      gate = ask('Change this phone number?', [
        'Was: ' + norm(orig),
        'Now: ' + text,
        'The link will ' + (link === 'sms' ? 'text ' : 'dial ') + digits(text) + '. Check the number carefully: people use these in a crisis.',
        span.hasAttribute('data-lof-shared') ? 'This number appears on every page and will change on all of them.' : ''
      ].filter(Boolean), 'Yes, change the number');
    } else if (link === 'mailto' && /@/.test(orig) && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(text)) {
      gate = ask('Change this email address?', ['Was: ' + norm(orig), 'Now: ' + text, 'The link will send mail to the new address.'], 'Yes, change it');
    }
    gate.then(function (go) {
      if (!go) { stopEdit(span, orig); return; }
      post('text', { page: PAGE, key: span.getAttribute('data-lof-t'), old: norm(orig), 'new': text }).then(function (res) {
        if (!res.ok) { stopEdit(span, orig); toast(res.message, true); return; }
        stopEdit(span, text);
        if (res.href) { var a = span.closest('a'); if (a) a.setAttribute('href', res.href); }
        toast(res.message);
        refresh();
      });
    });
  }

  document.addEventListener('click', function (e) {
    if (inUI(e.target) || mode !== 'edit') return;
    if (e.metaKey || e.ctrlKey) return;               // Cmd-click follows links
    var span = e.target.closest('[data-lof-t]');
    if (span) {
      e.preventDefault(); e.stopPropagation();
      hideChip();
      var selNow = window.getSelection();
      if (!editing && selNow && !selNow.isCollapsed && span.contains(selNow.anchorNode)) return;   // a drag-select: leave it for Add link
      if (editing && editing !== span) editing.blur();
      if (editing !== span) startEdit(span);
      return;
    }
    var img = e.target.closest('img[data-lof-i]');
    if (img) { e.preventDefault(); e.stopPropagation(); showImage(img); return; }
    if (editing) return;
  }, true);
  document.addEventListener('focusout', function (e) {
    if (editing && e.target === editing) finishEdit(editing, false);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalWrap && !editing) { closeModal(); return; }
    if (!editing || e.target !== editing) return;
    if (e.key === 'Enter') { e.preventDefault(); editing.blur(); }
    if (e.key === 'Escape') { e.preventDefault(); var s = editing; finishEdit(s, true); s.blur(); }
  });
  document.addEventListener('paste', function (e) {
    if (!editing || e.target !== editing && !editing.contains(e.target)) return;
    e.preventDefault();
    var t = norm((e.clipboardData || window.clipboardData).getData('text/plain'));
    var sel = window.getSelection();
    if (!sel.rangeCount) return;
    sel.deleteFromDocument();
    sel.getRangeAt(0).insertNode(document.createTextNode(t));
    sel.collapseToEnd();
  });

  // ---------- links: change where a link goes
  var chipFor = null, chipTimer;
  var chip = el('button', { type: 'button', 'class': 'lofed lofed-chip', text: 'Change link', hidden: '',
    onclick: function () { var a = chipFor; hideChip(); if (a) showLink(a); } });
  var rmChip = el('button', { type: 'button', 'class': 'lofed lofed-chip', text: 'Remove link', hidden: '',
    onclick: function () { var a = chipFor; hideChip(); if (a) removeLink(a); } });
  function hideChip() {
    clearTimeout(chipTimer);
    if (chipFor) chipFor.classList.remove('lofed-linkhot');
    chipFor = null; chip.hidden = true; rmChip.hidden = true;
  }
  function removable(a) {
    return (a.getAttribute('data-lof-a') || '').indexOf('main:') === 0 && !a.hasAttribute('data-lof-ashared') &&
      !a.querySelector('img') && !/\bbtn\b|button/.test(a.className);
  }
  function removeLink(a) {
    var label = norm(a.textContent);
    var scheme = (a.getAttribute('href') || '').split(':')[0].toLowerCase();
    var lines = ['“' + (label.length > 90 ? label.slice(0, 90) + '…' : label) + '” will stay on the page as plain words and stop linking.'];
    if (scheme === 'tel' || scheme === 'sms') lines.push('This is a phone link. People may rely on it in a crisis, so check that the number is shown elsewhere.');
    ask('Remove this link?', lines, 'Yes, remove the link').then(function (go) {
      if (!go) return;
      post('unlink', { page: PAGE, key: a.getAttribute('data-lof-a'), old: a.getAttribute('href') }).then(function (res) {
        if (!res.ok) { toast(res.message, true); return; }
        toast(res.message);
        setTimeout(function () { location.reload(); }, 500);
      });
    });
  }
  function showChip(a) {
    clearTimeout(chipTimer);
    if (chipFor === a) return;
    if (chipFor) chipFor.classList.remove('lofed-linkhot');
    chipFor = a; a.classList.add('lofed-linkhot');
    chip.hidden = false;
    var r = a.getBoundingClientRect();
    var top = r.top - chip.offsetHeight + 2;
    if (top < 4) top = Math.min(r.bottom - 2, window.innerHeight - chip.offsetHeight - 70);
    var left = Math.max(4, Math.min(r.right - chip.offsetWidth, window.innerWidth - chip.offsetWidth - 4));
    chip.style.top = top + 'px'; chip.style.left = left + 'px';
    if (removable(a)) {
      rmChip.hidden = false;
      var rl = left - rmChip.offsetWidth - 4;
      if (rl < 4) rl = left + chip.offsetWidth + 4;
      rmChip.style.top = top + 'px'; rmChip.style.left = rl + 'px';    } else { rmChip.hidden = true; }
  }
  document.addEventListener('mouseover', function (e) {
    if (mode !== 'edit' || modalWrap || editing) return;
    if (e.target === chip || e.target === rmChip) { clearTimeout(chipTimer); return; }
    var a = e.target.closest && e.target.closest('a[data-lof-a]');
    if (a) showChip(a);
    else if (chipFor) { clearTimeout(chipTimer); chipTimer = setTimeout(hideChip, 450); }
  });
  window.addEventListener('scroll', hideChip, true);

  function destShown(a) {
    var raw = a.getAttribute('href') || '';
    if (/^(mailto:|tel:)/i.test(raw)) return raw.replace(/^[a-z]+:/i, '').split('?')[0];
    if (/^(https?:|sms:|#)/i.test(raw)) return raw;
    try { var u = new URL(a.href); return decodeURI(u.pathname) + u.hash; } catch (e) { return raw; }
  }
  var pageList = null;
  function showLink(a) {
    var shared = a.hasAttribute('data-lof-ashared');
    var label = norm(a.textContent) || 'image link';
    var cur = destShown(a);
    var input = el('input', { type: 'text', 'class': 'lofed-input', value: cur, spellcheck: 'false', autocomplete: 'off' });
    var pick = el('select', { 'class': 'lofed-input' }, [el('option', { value: '', text: 'Pick a page on this site…' })]);
    (pageList ? Promise.resolve({ pages: pageList }) : get('pages')).then(function (r) {
      pageList = r.pages;
      pageList.forEach(function (p) { pick.appendChild(el('option', { value: p.path, text: p.label + '  (' + p.path + ')' })); });
    }).catch(function () {});
    pick.addEventListener('change', function () { if (pick.value) { input.value = pick.value; input.focus(); } });
    function save() {
      var val = input.value.trim();
      if (val === cur) { closeModal(); return; }
      var isPhone = /^(tel:|sms:)?\+?[\d\s().-]+$/i.test(val) && digits(val).length >= 3;
      var gate = isPhone
        ? ask('Make this a phone link?', ['“' + label + '” will dial or text ' + digits(val) + '.', 'Check the number carefully: people use these in a crisis.'], 'Yes, use this number')
        : Promise.resolve(true);
      gate.then(function (go) {
        if (!go) { showLink(a); return; }
        post('link', { page: PAGE, key: a.getAttribute('data-lof-a'), old: a.getAttribute('href'), 'new': val }).then(function (res) {
          if (!res.ok) { toast(res.message, true); return; }
          closeModal();
          a.setAttribute('href', res.href);
          if (res.external) { a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener'); }
          else if (res.was_external) { a.removeAttribute('target'); a.removeAttribute('rel'); }
          toast(res.message);
          refresh();
        });
      });
    }
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); save(); } });
    var body = el('div', {}, [
      el('p', {}, ['Link: ', el('strong', { text: '“' + (label.length > 90 ? label.slice(0, 90) + '…' : label) + '”' })]),
      el('label', { 'class': 'lofed-field' }, ['Where it goes ', input]),
      el('label', { 'class': 'lofed-field' }, ['Or choose ', pick]),
      el('p', { 'class': 'lofed-hint', text: 'Type or paste a web address (https://…), an email address or a phone number, or pick a page on this site. Links to other websites open in a new tab. To change the words of a link, close this and click the words.' }),
      shared ? el('p', { 'class': 'lofed-hint lofed-sharednote', text: 'This link is in the header or footer. It will change on every page.' }) : null
    ]);
    modal('Change link', body, [btn('Cancel', closeModal), btn('Save', save, 'primary')]);
    input.select();
  }

  // ---------- links: turn selected words into a link
  var pendingSel = null, selTimer;
  var addChip = el('button', { type: 'button', 'class': 'lofed lofed-chip', text: 'Add link', hidden: '',
    onmousedown: function (e) { e.preventDefault(); },
    onclick: function () { var p = pendingSel; hideAdd(); if (p) showAddLink(p); } });
  function hideAdd() { pendingSel = null; addChip.hidden = true; }
  function spanOf(n) { var e = n && (n.nodeType === 1 ? n : n.parentElement); return e && e.closest ? e.closest('[data-lof-t]') : null; }
  function updateAdd() {
    if (mode !== 'edit' || modalWrap) { hideAdd(); return; }
    var sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) { hideAdd(); return; }
    var r = sel.getRangeAt(0), sp = spanOf(r.startContainer);
    if (!sp || sp !== spanOf(r.endContainer) || inUI(sp) || (sp.getAttribute('data-lof-t') || '').indexOf('main:') !== 0 || sp.closest('a')) { hideAdd(); return; }
    if (editing === sp && sp.textContent !== sp.getAttribute('data-lof-orig')) { hideAdd(); return; }   // unsaved typing: offsets would be wrong
    if (!norm(r.toString())) { hideAdd(); return; }
    var pre = document.createRange(); pre.selectNodeContents(sp); pre.setEnd(r.startContainer, r.startOffset);
    var start = pre.toString().length;
    pendingSel = { key: sp.getAttribute('data-lof-t'), run: sp.textContent, start: start, end: start + r.toString().length, text: r.toString() };
    var b = r.getBoundingClientRect();
    addChip.hidden = false;
    var top = b.top - addChip.offsetHeight - 6;
    if (top < 4) top = Math.min(b.bottom + 6, window.innerHeight - addChip.offsetHeight - 70);
    addChip.style.top = top + 'px';
    addChip.style.left = Math.max(4, Math.min(b.left, window.innerWidth - addChip.offsetWidth - 4)) + 'px';
  }
  document.addEventListener('selectionchange', function () { clearTimeout(selTimer); selTimer = setTimeout(updateAdd, 120); });
  window.addEventListener('scroll', hideAdd, true);

  function showAddLink(p) {
    var label = norm(p.text);
    var input = el('input', { type: 'text', 'class': 'lofed-input', value: '', placeholder: 'https://…', spellcheck: 'false', autocomplete: 'off' });
    var pick = el('select', { 'class': 'lofed-input' }, [el('option', { value: '', text: 'Pick a page on this site…' })]);
    (pageList ? Promise.resolve({ pages: pageList }) : get('pages')).then(function (r) {
      pageList = r.pages;
      pageList.forEach(function (q) { pick.appendChild(el('option', { value: q.path, text: q.label + '  (' + q.path + ')' })); });
    }).catch(function () {});
    pick.addEventListener('change', function () { if (pick.value) { input.value = pick.value; input.focus(); } });
    function save() {
      var val = input.value.trim();
      if (!val) { toast('Type where the link should go, or pick a page.', true); return; }
      var isPhone = /^(tel:|sms:)?\+?[\d\s().-]+$/i.test(val) && digits(val).length >= 3;
      var gate = isPhone
        ? ask('Make this a phone link?', ['“' + label + '” will dial or text ' + digits(val) + '.', 'Check the number carefully: people use these in a crisis.'], 'Yes, use this number')
        : Promise.resolve(true);
      gate.then(function (go) {
        if (!go) { showAddLink(p); return; }
        post('addlink', { page: PAGE, key: p.key, run: p.run, start: p.start, end: p.end, 'new': val }).then(function (res) {
          if (!res.ok) { toast(res.message, true); return; }
          closeModal();
          toast(res.message);
          setTimeout(function () { location.reload(); }, 500);
        });
      });
    }
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); save(); } });
    var body = el('div', {}, [
      el('p', {}, ['Words: ', el('strong', { text: '“' + (label.length > 90 ? label.slice(0, 90) + '…' : label) + '”' })]),
      el('label', { 'class': 'lofed-field' }, ['Where it goes ', input]),
      el('label', { 'class': 'lofed-field' }, ['Or choose ', pick]),
      el('p', { 'class': 'lofed-hint', text: 'Type or paste a web address (https://…), an email address or a phone number, or pick a page on this site. Links to other websites open in a new tab.' })
    ]);
    modal('Add link', body, [btn('Cancel', closeModal), btn('Add link', save, 'primary')]);
  }

  // ---------- image replacement
  function showImage(img) {
    var w = parseInt(img.getAttribute('width'), 10) || img.naturalWidth || 1100;
    var h = parseInt(img.getAttribute('height'), 10) || img.naturalHeight || 733;
    var srcAttr = img.getAttribute('src').split('?')[0];
    var isLogo = /\/sponsors\//.test(srcAttr);
    var chosen = null;
    var canvas = el('canvas', { 'class': 'lofed-canvas' });
    canvas.width = w; canvas.height = h;
    var ctx = canvas.getContext('2d');
    var fx = 0.5, fy = 0.5;

    function draw() {
      var source = chosen || img;
      var sw = source.naturalWidth, sh = source.naturalHeight;
      ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, w, h);
      if (!sw || !sh) return;
      if (isLogo && chosen) {
        var k = Math.min(w / sw, h / sh);
        ctx.drawImage(source, (w - sw * k) / 2, (h - sh * k) / 2, sw * k, sh * k);
      } else {
        var s = Math.max(w / sw, h / sh);
        var dw = sw * s, dh = sh * s;
        ctx.drawImage(source, (w - dw) * fx, (h - dh) * fy, dw, dh);
      }
    }
    var alt = el('input', { type: 'text', 'class': 'lofed-input', value: img.getAttribute('alt') || '', maxlength: '200' });
    var file = el('input', { type: 'file', accept: 'image/*' });
    var sx = el('input', { type: 'range', min: '0', max: '100', value: '50' });
    var sy = el('input', { type: 'range', min: '0', max: '100', value: '50' });
    var sliders = el('div', { 'class': 'lofed-sliders', hidden: '' }, [
      el('label', {}, ['Shift left / right ', sx]), el('label', {}, ['Shift up / down ', sy])
    ]);
    sx.addEventListener('input', function () { fx = sx.value / 100; draw(); });
    sy.addEventListener('input', function () { fy = sy.value / 100; draw(); });
    file.addEventListener('change', function () {
      var f = file.files[0];
      if (!f) return;
      var url = URL.createObjectURL(f);
      var im = new Image();
      im.onload = function () { chosen = im; if (!isLogo) sliders.hidden = false; draw(); };
      im.onerror = function () { toast('That file could not be read as an image. Try a JPG or PNG.', true); };
      im.src = url;
    });
    var body = el('div', {}, [
      canvas,
      el('p', { 'class': 'lofed-hint', text: isLogo
        ? 'A new logo is fitted inside this ' + w + ' × ' + h + ' box on white.'
        : 'A new photo is cropped to fill this ' + w + ' × ' + h + ' shape. Use the sliders to choose what stays in view.' }),
      el('label', { 'class': 'lofed-field' }, ['Choose a new image (optional) ', file]),
      sliders,
      el('label', { 'class': 'lofed-field' }, ['Description for screen readers ', alt])
    ]);
    modal('Replace photo', body, [
      btn('Cancel', closeModal),
      btn('Save', function () {
        var data = null;
        if (chosen) { draw(); data = canvas.toDataURL('image/jpeg', 0.86); }
        post('image', { page: PAGE, key: img.getAttribute('data-lof-i'), old_src: srcAttr, alt: alt.value, data: data }).then(function (res) {
          if (!res.ok) { toast(res.message, true); return; }
          closeModal();
          img.setAttribute('alt', res.alt);
          if (data) { img.setAttribute('src', res.src); }
          toast(res.message);
          refresh();
        });
      }, 'primary')
    ]);
    if (img.complete) draw(); else img.addEventListener('load', draw);
  }

  // ---------- changes, undo, discard
  function describe(entry) {
    if (entry.kind === 'link') return entry.page + ': link “' + entry.note + '” ' + entry.old + ' → ' + entry['new'];
    if (entry.kind === 'image') return entry.page + ': photo ' + entry.old + ' → ' + entry['new'] + (entry.note ? ' (' + entry.note + ')' : '');
    return entry.page + ': “' + entry.old + '” → “' + entry['new'] + '”' + (entry.note ? ' (' + entry.note + ')' : '');
  }
  function summaryText(s) {
    var lines = ['Unpublished website edits (' + new Date().toLocaleString() + '):'];
    s.log.forEach(function (e) { lines.push('- ' + describe(e)); });
    if (!s.log.length) s.changed.forEach(function (f) { lines.push('- changed file: ' + f); });
    return lines.join('\n');
  }
  function showChanges() {
    refresh().then(function (s) {
      if (!s) return;
      var list = el('ul', { 'class': 'lofed-list' });
      s.log.slice().reverse().forEach(function (e) { list.appendChild(el('li', {}, [el('span', { 'class': 'lofed-time', text: e.time + ' ' }), describe(e)])); });
      var files = el('p', { 'class': 'lofed-hint', text: s.changed.length ? 'Files changed: ' + s.changed.join(', ') : 'No unpublished changes.' });
      var body = el('div', {}, [s.log.length ? list : null, files]);
      modal('Unpublished changes', body, [
        s.changed.length ? btn('Discard all…', function () {
          ask('Discard every unpublished change?', ['This returns all pages and photos to the last published version. It cannot be undone.'], 'Discard all').then(function (go) {
            if (!go) return;
            post('discard').then(function (res) { toast(res.message, !res.ok); if (res.ok) setTimeout(function () { location.reload(); }, 600); });
          });
        }, 'danger') : null,
        s.changed.length ? btn('Copy summary for Claude', function () {
          var text = summaryText(s);
          (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(
            function () { toast('Summary copied. Paste it to Claude and ask for a review.'); },
            function () { toast('Could not copy automatically.', true); });
        }) : null,
        btn('Close', closeModal, 'primary')
      ]);
    });
  }
  function doUndo() {
    post('undo').then(function (res) { toast(res.message, !res.ok); if (res.ok) setTimeout(function () { location.reload(); }, 500); });
  }

  // ---------- publish and go live
  function checkList(results) {
    var ul = el('ul', { 'class': 'lofed-list' });
    results.forEach(function (r) { ul.appendChild(el('li', { 'class': 'lofed-' + r.level }, [(r.page ? r.page + ': ' : '') + r.msg])); });
    return ul;
  }
  function showPublish() {
    Promise.all([refresh(), get('check')]).then(function (both) {
      var s = both[0], results = both[1].results;
      var errors = results.filter(function (r) { return r.level === 'error'; });
      if (errors.length) {
        modal('Not ready to publish', el('div', {}, [
          el('p', { text: 'These problems must be fixed first. Nothing was published.' }), checkList(errors)
        ]), [
          btn('Copy for Claude', function () {
            var t = 'Website pre-publish checks failed:\n' + errors.map(function (r) { return '- ' + (r.page ? r.page + ': ' : '') + r.msg; }).join('\n');
            if (navigator.clipboard) navigator.clipboard.writeText(t).then(function () { toast('Copied.'); });
          }),
          btn('Close', closeModal, 'primary')
        ]);
        return;
      }
      if (!s.changed.length && !s.unpushed) { toast('There is nothing new to publish.'); return; }
      var def = s.log.length === 1 ? describe(s.log[0]).slice(0, 120) : 'Content edits: ' + (s.log.length || s.changed.length) + ' change' + ((s.log.length || s.changed.length) === 1 ? '' : 's');
      var note = el('textarea', { 'class': 'lofed-input', rows: '2' });
      note.value = def;
      var body = el('div', {}, [
        el('p', { text: 'All checks passed: crisis bar on every page, matching header and footer, no broken links, photo descriptions present, phone links correct.' }),
        s.log.length ? el('ul', { 'class': 'lofed-list' }, s.log.map(function (e) { return el('li', { text: describe(e) }); })) : null,
        el('label', { 'class': 'lofed-field' }, ['Note for the version history ', note]),
        el('p', { 'class': 'lofed-hint', text: 'This saves a version and pushes it to the staging branch on GitHub. It does not change the live website.' })
      ]);
      modal('Publish to staging', body, [
        btn('Cancel', closeModal),
        btn('Publish to staging', function () {
          post('publish', { note: note.value }).then(function (res) {
            closeModal();
            if (res.ok) { toast(res.message); refresh(); }
            else modal('Publish failed', el('pre', { 'class': 'lofed-pre', text: res.message }), [btn('Close', closeModal, 'primary')]);
          });
        }, 'primary')
      ]);
    });
  }
  function showGoLive() {
    refresh().then(function (s) {
      if (!s) return;
      if (s.changed.length || s.unpushed) { toast('Publish to staging first. Go live only promotes what is already on staging.', true); return; }
      var input = el('input', { type: 'text', 'class': 'lofed-input', placeholder: 'GO LIVE' });
      var body = el('div', {}, [
        el('p', { text: 'This copies everything on staging to the live branch (main). GitHub Pages publishes that branch, so within a minute or two this is what the public sees.' }),
        el('p', { text: s.live_behind ? 'Staging is ' + s.live_behind + ' version' + (s.live_behind === 1 ? '' : 's') + ' ahead of live.' : 'Live already matches staging.' }),
        el('label', { 'class': 'lofed-field' }, ['Type GO LIVE to confirm ', input])
      ]);
      modal('Go live', body, [
        btn('Cancel', closeModal),
        btn('Go live', function () {
          post('golive', { confirm: input.value.trim() }).then(function (res) {
            if (!res.ok) { toast(res.message, true); return; }
            closeModal(); toast(res.message); refresh();
          });
        }, 'danger')
      ]);
    });
  }

  // ---------- start
  document.body.appendChild(bar);
  document.body.appendChild(toastBox);
  document.body.appendChild(chip);
  document.body.appendChild(rmChip);
  document.body.appendChild(addChip);
  document.documentElement.classList.add('lofed-active');
  setMode(mode);
  setFx(fx);
  refresh();
})();
