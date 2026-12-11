/* BD Ventures admin: confirm dialogs, phone menu, clickable rows, local times, drag-and-drop uploads */
(function () {
  'use strict';
  document.addEventListener('click', function (e) {
    var c = e.target.closest('[data-confirm]');
    if (c && !window.confirm(c.getAttribute('data-confirm'))) { e.preventDefault(); e.stopPropagation(); return; }
    var row = e.target.closest('tr.rowlink');
    if (row && !e.target.closest('a,button,input,select,textarea,label,form')) { location.href = row.dataset.href; }
  }, true);

  var btn = document.querySelector('.navbtn'), side = document.getElementById('side'), scrim = document.querySelector('.scrim');
  var setNav = function (open) {
    side.classList.toggle('open', open); if (scrim) scrim.hidden = !open;
    btn.setAttribute('aria-expanded', open ? 'true' : 'false'); document.body.classList.toggle('nav-open', open);
  };
  if (btn && side) {
    btn.addEventListener('click', function () { setNav(!side.classList.contains('open')); });
    if (scrim) scrim.addEventListener('click', function () { setNav(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setNav(false); });
  }

  // times are stored in UTC; show them in the viewer's own time zone
  var fmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  document.querySelectorAll('time[data-local]').forEach(function (t) {
    var d = new Date(t.getAttribute('datetime'));
    if (!isNaN(d)) { t.textContent = fmt.format(d); t.title = d.toString(); }
  });

  // drag files onto the upload box; show how many are chosen
  document.querySelectorAll('.drop').forEach(function (drop) {
    var input = drop.querySelector('input[type=file]'), label = drop.querySelector('span'), orig = label.textContent;
    input.addEventListener('change', function () {
      label.textContent = input.files.length ? input.files.length + ' file' + (input.files.length > 1 ? 's' : '') + ' chosen: press Upload' : orig;
    });
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function () { drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) {
      e.preventDefault();
      if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; input.dispatchEvent(new Event('change')); }
    });
  });

  // live conversation: show new visitor messages without reloading, send replies without leaving the page
  var tr = document.getElementById('transcript');
  if (tr) {
    var WHO = (document.querySelector('.chat-who h1') || {}).textContent || 'Visitor';
    var LABEL = { user: WHO, assistant: 'BD Assistant (AI)', agent: 'You', note: 'Note' };
    var empty = tr.querySelector('li.note:only-child');
    var n = parseInt(tr.dataset.n, 10) || 0, onl = document.querySelector('[data-online]');
    var tfmt = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });
    var down = function () { tr.scrollTop = tr.scrollHeight; };
    var shown = {};
    tr.querySelectorAll('li[data-id]').forEach(function (li) { shown[li.dataset.id] = 1; });
    var add = function (m) {
      if (m.id && shown[m.id]) return;          // already on screen
      if (m.id) shown[m.id] = 1;
      var li = document.createElement('li'); li.className = m.role; if (m.id) li.dataset.id = m.id;
      var b = document.createElement('b'); b.textContent = LABEL[m.role] || m.role;
      var d = document.createElement('div'); d.className = 'pre'; d.textContent = m.content;
      li.appendChild(b); li.appendChild(d);
      if (m.at) { var t = document.createElement('time'); t.textContent = tfmt.format(new Date(m.at)); li.appendChild(t); }
      tr.appendChild(li);
    };
    tr.querySelectorAll('time[data-short]').forEach(function (t) { var d = new Date(t.getAttribute('datetime')); if (!isNaN(d)) t.textContent = tfmt.format(d); });
    down();
    var busy = false, again = false;
    var poll = function () {
      if (document.hidden) return;
      if (busy) { again = true; return; }        // one check at a time; run once more when it finishes
      busy = true;
      fetch(tr.dataset.poll + '?since=' + n, { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
        if (!d) return;
        if (d.messages.length) { if (empty) { empty.remove(); empty = null; } d.messages.forEach(add); down(); }
        if (onl) onl.hidden = !d.online;
        var pill = document.querySelector('[data-mode-pill]');
        n = Math.max(n, d.n);
        if (pill && pill.dataset.mode !== d.mode) { pill.dataset.mode = d.mode; pill.textContent = { ai: 'BD Assistant', waiting: 'Waiting for you', human: 'Chatting with you' }[d.mode] || d.mode; pill.className = 'pill ' + ({ human: 'st-confirmed', waiting: 'st-requested' }[d.mode] || ''); }
      }).catch(function () {}).then(function () { busy = false; if (again) { again = false; poll(); } });
    };
    setInterval(poll, 4000);
    var form = document.getElementById('reply'), box = form && form.querySelector('textarea');
    if (form) {
      box.addEventListener('keydown', function (e) { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : form.submit(); } });
      form.addEventListener('submit', function (e) {
        var copy = form.querySelector('[name=email_copy]');
        if (copy && copy.checked) return;            // normal post, so the email result can be shown
        e.preventDefault();
        if (!box.value.trim()) return;
        var btn = form.querySelector('button'); btn.disabled = true;
        fetch(form.action, { method: 'POST', body: new FormData(form), headers: { Accept: 'application/json' }, credentials: 'same-origin' })
          .then(function (r) { if (!r.ok) throw r; box.value = ''; poll(); })
          .catch(function () { alert('The reply could not be sent. Refresh the page and try again.'); })
          .then(function () { btn.disabled = false; box.focus(); });
      });
    }
  }

  // inbox: "5m ago" times, and refresh the list every 15 s so new chats and messages appear without reloading
  var rtf = window.Intl && Intl.RelativeTimeFormat ? new Intl.RelativeTimeFormat(undefined, { numeric: 'auto', style: 'short' }) : null;
  var dfmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
  var ago = function (root) {
    root.querySelectorAll('time[data-ago]').forEach(function (t) {
      var d = new Date(t.getAttribute('datetime')); if (isNaN(d)) return;
      var s = (Date.now() - d) / 1000;
      t.textContent = s < 60 ? 'now' : !rtf ? dfmt.format(d) : s < 3600 ? rtf.format(-Math.round(s / 60), 'minute')
        : s < 86400 ? rtf.format(-Math.round(s / 3600), 'hour') : s < 7 * 86400 ? rtf.format(-Math.round(s / 86400), 'day') : dfmt.format(d);
      t.title = d.toLocaleString();
    });
  };
  ago(document);
  var live = document.querySelector('[data-live-list]');
  if (live) {
    var url = location.href;
    setInterval(function () {
      if (document.hidden) return;
      fetch(url, { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.ok ? r.text() : null; }).then(function (html) {
        if (!html) return;
        var fresh = new DOMParser().parseFromString(html, 'text/html').getElementById('inbox');
        var cur = document.getElementById('inbox');
        if (fresh && cur && fresh.innerHTML !== cur.innerHTML) { cur.innerHTML = fresh.innerHTML; ago(cur); }
      }).catch(function () {});
    }, 15000);
  }

  // stop double submits on slow uploads
  document.querySelectorAll('form').forEach(function (f) {
    f.addEventListener('submit', function () {
      var b = f.querySelector('button[type=submit],button:not([type])');
      if (f.classList.contains('upload') && b) { setTimeout(function () { b.disabled = true; b.textContent = 'Uploading…'; }, 0); }
    });
  });
})();
