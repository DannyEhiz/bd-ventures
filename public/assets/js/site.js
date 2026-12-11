/* BD Ventures — shared behaviour for every page.
   Labels, menu, sticky bars, reveals, enquiry form, AI chat, currency, lightbox,
   calculator, inspection booking, saved-search alerts and sharing.
   The homepage adds its hero and carousel effects in home.js. */
(function(){
  "use strict";
  var root = document.documentElement;
  root.classList.add('js');
  var RM = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var CH = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  var DUR = 400;
  var CFG = window.BD || {};
  function $(sel, ctx){ return (ctx || document).querySelector(sel); }
  function $$(sel, ctx){ return [].slice.call((ctx || document).querySelectorAll(sel)); }
  $$('.yr').forEach(function(e){ e.textContent = new Date().getFullYear(); });

  /* ---------- labels that "decode" on hover ---------- */
  var labels = $$('.t');
  labels.forEach(function(el){ el.dataset.text = el.textContent; });
  function reserve(){
    var w = [];
    labels.forEach(function(el){ el.style.width = ''; });
    labels.forEach(function(el){ w.push(el.getBoundingClientRect().width); });
    labels.forEach(function(el,i){ if (w[i]) el.style.width = (Math.ceil(w[i]*100)/100) + 'px'; });
  }
  function settle(el){
    if (el._raf){ cancelAnimationFrame(el._raf); el._raf = 0; }
    if (el._t){ clearTimeout(el._t); el._t = 0; }
    el.textContent = el.dataset.text;
  }
  function decode(el, dur){
    if (!el) return;
    var text = el.dataset.text, n = text.length;
    settle(el);
    if (RM) return;
    var D = dur || DUR, t0 = performance.now(), lastRoll = 0, rand = new Array(n);
    function roll(){ for (var i=0;i<n;i++) rand[i] = CH.charAt((Math.random()*26)|0); }
    roll();
    function step(now){
      var p = Math.min(1, (now - t0) / D), front = p * n, out = '', i;
      if (now - lastRoll > 45){ roll(); lastRoll = now; }
      for (i = 0; i < n; i++){
        var c = text.charAt(i);
        if (i < front) out += c;
        else if (i < front + 3.6) out += (c === ' ' ? ' ' : rand[i]);
        else break;
      }
      el.textContent = out;
      if (p < 1) el._raf = requestAnimationFrame(step); else settle(el);
    }
    el._raf = requestAnimationFrame(step);
    el._t = setTimeout(function(){ settle(el); }, D + 500);
  }
  $$('a, button').forEach(function(el){
    var t = el.querySelector('.t');
    if (t) el.addEventListener('pointerenter', function(){ decode(t); });
  });

  /* ---------- menu overlay ---------- */
  var ov = document.getElementById('ov');
  var menus = $$('.js-menu');
  var lastFocus = null;
  function setMenu(open){
    ov.classList.toggle('open', open);
    menus.forEach(function(m){ m.setAttribute('aria-expanded', String(open)); });
    document.body.style.overflow = open ? 'hidden' : '';
    if (open){ lastFocus = document.activeElement; setTimeout(function(){ var f = ov.querySelector('ol a'); if (f) f.focus(); }, 60);
      decode(ov.querySelector('.js-close .t')); }
    else if (lastFocus) try { lastFocus.focus(); } catch(e){}
  }
  menus.forEach(function(m){ m.addEventListener('click', function(){ setMenu(true); }); });
  ov.querySelector('.js-close').addEventListener('click', function(){ setMenu(false); });
  $$('a', ov).forEach(function(a){ a.addEventListener('click', function(){ setMenu(false); }); });
  document.addEventListener('keydown', function(e){ if (e.key === 'Escape' && ov.classList.contains('open')) setMenu(false); });

  /* ---------- sticky bar (after the hero) and the phone action bar ---------- */
  var stage = $('.stage');
  var mbar = $('.mbar'), mbarTop = false, mbarHidden = false;
  var mbarLinks = mbar ? $$('a', mbar) : [];
  function updateMbar(){
    if (!mbar) return;
    var show = mbarTop && !mbarHidden;
    mbar.classList.toggle('on', show);
    root.classList.toggle('mbar-on', show);
    mbar.setAttribute('aria-hidden', String(!show));
    mbarLinks.forEach(function(a){ a.tabIndex = show ? 0 : -1; });
  }
  var bar = $('.bar');
  var barLinks = $$('a,button', bar);
  if (stage && 'IntersectionObserver' in window){
    new IntersectionObserver(function(es){
      es.forEach(function(e){
        var show = !e.isIntersecting;
        bar.classList.toggle('on', show);
        bar.setAttribute('aria-hidden', String(!show));
        barLinks.forEach(function(a){ a.tabIndex = show ? 0 : -1; });
        mbarTop = show; updateMbar();
        document.dispatchEvent(new CustomEvent('bd:hero', { detail: e.isIntersecting }));
      });
    }, {threshold:0.12}).observe(stage);
  } else if (!stage){
    var onSc = function(){ var v = scrollY > 420; if (v !== mbarTop){ mbarTop = v; updateMbar(); } };
    addEventListener('scroll', onSc, {passive:true}); onSc();
  }
  /* the phone bar steps aside over the contact form and the booking widget */
  var hideOver = $$('#contact, #book');
  if (hideOver.length && 'IntersectionObserver' in window){
    var vis = new Map();
    var io2 = new IntersectionObserver(function(es){
      es.forEach(function(e){ vis.set(e.target, e.isIntersecting); });
      mbarHidden = [].some.call(hideOver, function(el){ return vis.get(el); }); updateMbar();
    }, {threshold:0.05});
    hideOver.forEach(function(el){ io2.observe(el); });
  }

  /* ---------- scroll reveals + counters ---------- */
  var rvs = $$('.rv, .big, .draw');
  function count(el){
    if (el._done) return; el._done = true;
    var to = +el.dataset.count, t0 = performance.now(), D = 1600;
    (function f(now){ var p = Math.min(1,(now - t0)/D), e = 1 - Math.pow(1 - p, 4);
      el.textContent = Math.round(to * e).toLocaleString(); if (p < 1) requestAnimationFrame(f); })(t0);
  }
  if ('IntersectionObserver' in window && !RM){
    var io = new IntersectionObserver(function(es){
      es.forEach(function(e){
        if (!e.isIntersecting) return;
        var el = e.target, sib = el.parentNode ? [].indexOf.call(el.parentNode.children, el) : 0;
        if (el.classList.contains('rv') && /grid|stats|steps|svc|ticks|pgrid|tgrid|rgrid/.test(el.parentNode.className))
          el.style.transitionDelay = Math.min(sib, 6) * 70 + 'ms';
        el.classList.add('in');
        if (el.querySelector && el.querySelector('[data-count]')) count(el.querySelector('[data-count]'));
        io.unobserve(el);
      });
    }, {rootMargin:'0px 0px -8% 0px', threshold:0.12});
    rvs.forEach(function(el){ io.observe(el); });
  } else {
    rvs.forEach(function(el){ el.classList.add('in'); });
    $$('[data-count]').forEach(function(el){ el.textContent = Number(el.dataset.count).toLocaleString(); });
  }

  /* ---------- small helpers ---------- */
  function postJSON(url, payload){
    var ctl = 'AbortController' in window ? new AbortController() : null;
    var to = setTimeout(function(){ if (ctl) ctl.abort(); }, 25000);
    return fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload), signal: ctl ? ctl.signal : undefined })
      .then(function(r){ return r.json().catch(function(){ return {}; }).then(function(d){ clearTimeout(to); return { ok:r.ok, status:r.status, d:d }; }); },
            function(e){ clearTimeout(to); throw e; });
  }
  function validEmail(v){ return /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(v); }
  function failMsg(el, msg){
    var email = CFG.contactEmail || '';
    el.innerHTML = '';
    el.appendChild(document.createTextNode(msg + (email ? ' You can also email ' : '')));
    if (email){ var a = document.createElement('a'); a.href = 'mailto:' + email; a.textContent = email; el.appendChild(a); el.appendChild(document.createTextNode('.')); }
  }

  /* ---------- enquiry form -> POST /api/enquiry ---------- */
  var form = document.getElementById('enq');
  if (form){
    var fStarted = Date.now();
    var fBtn = form.querySelector('button[type=submit]'), fLabel = fBtn.querySelector('.bl');
    var fOk = form.querySelector('.ok'), fErr = form.querySelector('.err');
    var fv = function(id){ var el = document.getElementById(id); return el ? el.value.trim() : ''; };
    form.addEventListener('submit', function(e){
      e.preventDefault();
      form.classList.remove('failed');
      $$('.fld.bad', form).forEach(function(f){ f.classList.remove('bad'); });
      var name = fv('f-name'), email = fv('f-email');
      if (name.length < 2){ document.getElementById('f-name').parentNode.classList.add('bad'); document.getElementById('f-name').focus(); return; }
      if (!validEmail(email)){ document.getElementById('f-email').parentNode.classList.add('bad'); document.getElementById('f-email').focus(); return; }
      var payload = { name:name, email:email, phone:fv('f-phone'), interest:fv('f-int'), budget:fv('f-bud'),
                      property:fv('f-prop'), listing:form.dataset.listing || '', message:fv('f-msg'), company:fv('f-hp'), started:fStarted };
      fBtn.disabled = true; fLabel.textContent = 'SENDING…';
      postJSON('/api/enquiry', payload).then(function(res){
        if (res.ok && res.d.ok){
          form.classList.add('sent');
          fOk.textContent = 'Thank you, ' + name.split(' ')[0] + '. Your enquiry has reached our team and an advisor will reply to ' + email + ' within one working day.';
          var keep = fv('f-prop'); form.reset(); fStarted = Date.now(); document.getElementById('f-prop').value = keep;
        } else { form.classList.add('failed'); failMsg(fErr, res.d.error || 'Sorry, your enquiry could not be sent just now.'); }
      }).catch(function(){ form.classList.add('failed'); failMsg(fErr, 'Sorry, we couldn’t reach our server.'); })
        .then(function(){ fBtn.disabled = false; fLabel.textContent = 'SEND ENQUIRY'; });
    });
  }

  /* ---------- currency: show naira prices in $ or £ ---------- */
  var FX = CFG.fx || {};
  var SYM = { NGN:'₦', USD:'$', GBP:'£' };
  var cur = 'NGN';
  try { cur = localStorage.getItem('bd-cur') || 'NGN'; } catch(e){}
  if (!SYM[cur] || (cur !== 'NGN' && !FX[cur])) cur = 'NGN';
  function fmt(ngn, full, c){
    c = c || cur;
    var v = c === 'NGN' ? ngn : ngn * FX[c], s = SYM[c];
    if (full) return s + Math.round(v).toLocaleString('en-GB');
    if (v >= 1e9) return s + (v / 1e9).toFixed(2).replace(/\.?0+$/, '') + 'B';
    if (v >= 1e6) return s + (v / 1e6).toFixed(v >= 1e8 ? 0 : 1).replace(/\.0$/, '') + 'M';
    if (v >= 1e4 && c !== 'NGN') return s + (v / 1e3).toFixed(v >= 1e5 ? 0 : 1).replace(/\.0$/, '') + 'K';
    return s + Math.round(v).toLocaleString('en-GB');
  }
  function paint(){
    $$('[data-ngn]').forEach(function(el){
      var n = parseFloat(el.dataset.ngn); if (!isFinite(n)) return;
      var txt = (el.dataset.pre || '') + fmt(n, el.dataset.full === '1') + (el.dataset.suf || '');
      el.textContent = txt;
      if (cur !== 'NGN') el.title = (el.dataset.pre || '') + fmt(n, true, 'NGN') + (el.dataset.suf || '') + ' · approx. at today’s rate';
      else el.removeAttribute('title');
    });
    $$('.cur button').forEach(function(b){ b.setAttribute('aria-pressed', String(b.dataset.cur === cur)); });
    $$('[data-fx-note]').forEach(function(n){ n.hidden = cur === 'NGN'; });
    document.dispatchEvent(new CustomEvent('bd:currency', { detail: cur }));
  }
  $$('.cur button').forEach(function(b){
    b.addEventListener('click', function(){
      if (b.dataset.cur !== 'NGN' && !FX[b.dataset.cur]) return;
      cur = b.dataset.cur; try { localStorage.setItem('bd-cur', cur); } catch(e){}
      paint();
    });
  });
  paint();

  /* ---------- lightbox for galleries, floor plans and project photos ---------- */
  var lb = null, lbItems = [], lbI = 0;
  function lbBuild(){
    lb = document.createElement('div');
    lb.className = 'lb'; lb.setAttribute('role','dialog'); lb.setAttribute('aria-modal','true'); lb.setAttribute('aria-label','Photo viewer');
    lb.innerHTML = '<figure><img alt=""><figcaption></figcaption></figure>' +
      '<button type="button" class="lb-x" aria-label="Close">×</button>' +
      '<button type="button" class="lb-p" aria-label="Previous photo"><svg><use href="#arrow"/></svg></button>' +
      '<button type="button" class="lb-n" aria-label="Next photo"><svg><use href="#arrow"/></svg></button><span class="lb-c"></span>';
    document.body.appendChild(lb);
    lb.querySelector('.lb-x').addEventListener('click', lbClose);
    lb.querySelector('.lb-p').addEventListener('click', function(){ lbGo(-1); });
    lb.querySelector('.lb-n').addEventListener('click', function(){ lbGo(1); });
    lb.addEventListener('click', function(e){ if (e.target === lb || e.target.tagName === 'FIGURE') lbClose(); });
    var sx = 0;
    lb.addEventListener('touchstart', function(e){ sx = e.touches[0].clientX; }, {passive:true});
    lb.addEventListener('touchend', function(e){ var dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 50) lbGo(dx < 0 ? 1 : -1); }, {passive:true});
  }
  function lbShow(){
    var it = lbItems[lbI], img = lb.querySelector('img');
    img.src = it.href; img.alt = it.dataset.caption || '';
    lb.querySelector('figcaption').textContent = it.dataset.caption || '';
    lb.querySelector('.lb-c').textContent = (lbI + 1) + ' / ' + lbItems.length;
    lb.classList.toggle('single', lbItems.length < 2);
    var nx = lbItems[(lbI + 1) % lbItems.length]; if (nx) (new Image()).src = nx.href;
  }
  function lbGo(d){ lbI = (lbI + d + lbItems.length) % lbItems.length; lbShow(); }
  function lbOpen(group, start){
    if (!lb) lbBuild();
    lbItems = $$('[data-lightbox="' + group + '"]'); lbI = Math.max(0, lbItems.indexOf(start));
    lastFocus = document.activeElement;
    lb.classList.add('open'); document.body.style.overflow = 'hidden'; lbShow();
    lb.querySelector('.lb-x').focus();
  }
  function lbClose(){ lb.classList.remove('open'); document.body.style.overflow = ''; if (lastFocus) try { lastFocus.focus(); } catch(e){} }
  document.addEventListener('click', function(e){
    var a = e.target.closest && e.target.closest('[data-lightbox], [data-lightbox-open]');
    if (!a) return;
    e.preventDefault();
    if (a.dataset.lightboxOpen){ var first = $('[data-lightbox="' + a.dataset.lightboxOpen + '"]'); if (first) lbOpen(a.dataset.lightboxOpen, first); }
    else lbOpen(a.dataset.lightbox, a);
  });
  document.addEventListener('keydown', function(e){
    if (!lb || !lb.classList.contains('open')) return;
    if (e.key === 'Escape') lbClose();
    if (e.key === 'ArrowRight') lbGo(1);
    if (e.key === 'ArrowLeft') lbGo(-1);
  });

  /* ---------- mortgage / payment plan calculator ---------- */
  $$('[data-calc]').forEach(function(box){
    var inputs = {}; $$('[data-k]', box).forEach(function(i){ inputs[i.dataset.k] = i; });
    var outs = {}; $$('[data-r]', box).forEach(function(o){ outs[o.dataset.r] = o; });
    var labels = {}; $$('[data-o]', box).forEach(function(o){ labels[o.dataset.o] = o; });
    function mode(){ return box.dataset.mode; }
    function num(v){ return parseFloat(String(v).replace(/[^\d.]/g, '')) || 0; }
    function set(k, v){ outs[k].dataset.ngn = Math.max(0, v); outs[k].dataset.full = '1'; }
    function calc(){
      var price = num(inputs.price.value), dep = +inputs.dep.value, rate = +inputs.rate.value, yrs = +inputs.yrs.value, mo = +inputs.mo.value;
      labels.dep.textContent = dep + '%'; labels.rate.textContent = rate + '% a year'; labels.yrs.textContent = yrs + (yrs === 1 ? ' year' : ' years');
      labels.mo.textContent = mo + ' months';
      var deposit = price * dep / 100, loan = price - deposit;
      if (mode() === 'plan'){
        set('deposit', deposit); set('balance', loan); set('monthly', loan / mo); set('total', price);
      } else {
        var r = rate / 100 / 12, n = yrs * 12;
        var m = r ? loan * r / (1 - Math.pow(1 + r, -n)) : loan / n;
        set('deposit', deposit); set('loan', loan); set('monthly', m); set('interest', m * n - loan); set('total', m * n + deposit);
      }
      paint();
    }
    inputs.price.addEventListener('input', function(){
      var digits = inputs.price.value.replace(/[^\d]/g, '').slice(0, 13);
      inputs.price.value = digits ? Number(digits).toLocaleString('en-GB') : '';
      calc();
    });
    ['dep','rate','yrs','mo'].forEach(function(k){ inputs[k].addEventListener('input', calc); });
    $$('[data-tab]', box).forEach(function(t){
      t.addEventListener('click', function(){
        box.dataset.mode = t.dataset.tab;
        $$('[data-tab]', box).forEach(function(x){ x.setAttribute('aria-selected', String(x === t)); });
        calc();
      });
    });
    calc();
  });

  /* ---------- inspection booking ---------- */
  var book = document.getElementById('book');
  if (book){
    var bForm = $('form', book), bDays = $('.b-days', book), bTimes = $('.b-times', book);
    var bOk = $('.ok', book), bErr = $('.err', book), bBtn = $('button[type=submit]', book);
    var bStarted = Date.now(), chosen = { day:'', time:'' };
    var avail = [];
    try { avail = JSON.parse($('#book-slots').textContent); } catch(e){}
    function times(day){
      bTimes.innerHTML = '';
      var d = avail.filter(function(x){ return x.date === day; })[0];
      if (!d) return;
      d.slots.forEach(function(s){
        var b = document.createElement('button'); b.type = 'button'; b.textContent = s.time; b.disabled = !s.free;
        b.setAttribute('aria-pressed', 'false');
        if (!s.free) b.title = 'Already booked';
        b.addEventListener('click', function(){
          chosen.time = s.time;
          $$('button', bTimes).forEach(function(x){ x.setAttribute('aria-pressed', String(x === b)); });
          $('.b-when', book).textContent = d.label + ' at ' + s.time;
        });
        bTimes.appendChild(b);
      });
    }
    $$('button', bDays).forEach(function(b){
      b.addEventListener('click', function(){
        chosen.day = b.dataset.day; chosen.time = '';
        $$('button', bDays).forEach(function(x){ x.setAttribute('aria-pressed', String(x === b)); });
        $('.b-when', book).textContent = 'Now pick a time';
        times(b.dataset.day);
      });
    });
    var firstDay = $('button:not([disabled])', bDays); if (firstDay) firstDay.click();
    bForm.addEventListener('submit', function(e){
      e.preventDefault();
      book.classList.remove('failed');
      var g = function(n){ var el = bForm.elements[n]; return el ? String(el.value).trim() : ''; };
      if (!chosen.day || !chosen.time){ book.classList.add('failed'); bErr.textContent = 'Please choose a day and a time.'; return; }
      if (g('name').length < 2){ bForm.elements.name.focus(); book.classList.add('failed'); bErr.textContent = 'Please enter your name.'; return; }
      if (!validEmail(g('email'))){ bForm.elements.email.focus(); book.classList.add('failed'); bErr.textContent = 'Please enter a valid email address.'; return; }
      if (g('phone').replace(/\D/g, '').length < 7){ bForm.elements.phone.focus(); book.classList.add('failed'); bErr.textContent = 'Please add a phone number so the advisor can reach you on the day.'; return; }
      var modeEl = bForm.querySelector('input[name=mode]:checked');
      bBtn.disabled = true;
      postJSON('/api/bookings', { listing: book.dataset.listing, day: chosen.day, time: chosen.time, mode: modeEl ? modeEl.value : 'in_person',
        name: g('name'), email: g('email'), phone: g('phone'), message: g('message'), company: g('company'), started: bStarted })
        .then(function(res){
          if (res.ok && res.d.ok){
            book.classList.add('sent');
            bOk.textContent = 'Request received for ' + res.d.when + '. We’ve emailed ' + g('email') + ' a copy, and an advisor will confirm shortly.';
            bForm.reset(); bStarted = Date.now();
            var tb = $('button[aria-pressed=true]', bTimes); if (tb){ tb.disabled = true; tb.setAttribute('aria-pressed','false'); }
            chosen.time = '';
          } else { book.classList.add('failed'); failMsg(bErr, res.d.error || 'Sorry, that booking could not be made.'); }
        }).catch(function(){ book.classList.add('failed'); failMsg(bErr, 'Sorry, we couldn’t reach our server.'); })
        .then(function(){ bBtn.disabled = false; });
    });
  }

  /* ---------- search page: apply filters as they change; email alerts ---------- */
  var sf = document.getElementById('search');
  if (sf){
    $$('select', sf).forEach(function(s){ s.addEventListener('change', function(){ sf.requestSubmit ? sf.requestSubmit() : sf.submit(); }); });
    sf.addEventListener('submit', function(){ $$('select, input', sf).forEach(function(el){ if (!el.value) el.disabled = true; }); });
  }
  var af = document.getElementById('alert-form');
  if (af){
    af.addEventListener('submit', function(e){
      e.preventDefault();
      var em = af.elements.email.value.trim(), box = af.parentNode;
      box.classList.remove('failed', 'sent');
      if (!validEmail(em)){ af.elements.email.focus(); box.classList.add('failed'); $('.err', box).textContent = 'Please enter a valid email address.'; return; }
      if (!af.elements.consent.checked){ box.classList.add('failed'); $('.err', box).textContent = 'Please tick the box to agree to alert emails.'; return; }
      var btn = $('button', af); btn.disabled = true;
      postJSON('/api/alerts', { email: em, filters: JSON.parse(af.dataset.filters || '{}'), started: +af.dataset.started || 0, company: af.elements.company.value })
        .then(function(res){
          if (res.ok && res.d.ok){ box.classList.add('sent'); $('.ok', box).textContent = res.d.message; af.reset(); }
          else { box.classList.add('failed'); failMsg($('.err', box), res.d.error || 'Sorry, that didn’t work.'); }
        }).catch(function(){ box.classList.add('failed'); failMsg($('.err', box), 'Sorry, we couldn’t reach our server.'); })
        .then(function(){ btn.disabled = false; });
    });
  }

  /* ---------- share a property ---------- */
  $$('[data-share]').forEach(function(b){
    b.addEventListener('click', function(){
      var data = { title: document.title, url: location.href.split('#')[0] };
      if (navigator.share){ navigator.share(data).catch(function(){}); return; }
      if (navigator.clipboard){ navigator.clipboard.writeText(data.url).then(function(){ var t = b.querySelector('.bl') || b; var o = t.textContent; t.textContent = 'LINK COPIED'; setTimeout(function(){ t.textContent = o; }, 1800); }); }
    });
  });

  /* ---------- load embeds (map, 3D tour) only when asked or scrolled near ---------- */
  $$('[data-embed]').forEach(function(box){
    function load(){
      if (box.dataset.loaded) return; box.dataset.loaded = '1';
      var f = document.createElement('iframe');
      f.src = box.dataset.embed; f.loading = 'lazy'; f.title = box.dataset.title || '';
      f.setAttribute('allowfullscreen', ''); f.allow = 'fullscreen; xr-spatial-tracking; accelerometer; gyroscope';
      f.referrerPolicy = 'strict-origin-when-cross-origin';
      box.innerHTML = ''; box.appendChild(f);
    }
    var b = $('button', box); if (b) b.addEventListener('click', load);
    if (box.dataset.auto && 'IntersectionObserver' in window){
      var o = new IntersectionObserver(function(es){ if (es[0].isIntersecting){ load(); o.disconnect(); } }, { rootMargin: '300px' });
      o.observe(box);
    }
  });

  /* ---------- BD ASSISTANT (AI chat -> POST /api/chat) ---------- */
  (function(){
    var chat = document.getElementById('chat');
    if (!chat) return;
    var log = $('.chat-log', chat), chips = $('.chat-chips', chat);
    var cform = $('.chat-in', chat), ta = $('textarea', cform), send = $('button', cform);
    var stat = $('.chat-top small span', chat), human = $('.js-human', chat);
    var fabs = $$('.js-chat');
    /* Visitors don't sign in: this browser keeps a random conversation id, and the server keeps the
       conversation, so it resumes on the next visit and the team can reply in it. The id is remembered
       for 90 days counted from the visitor's last message: every message restarts the count. */
    var STORE = 'bd-chat', KEEP = 90 * 864e5;
    /* st.mode: new (hasn't chosen yet) | ai (BD Assistant) | waiting (chose the owner, no reply yet) | human (owner replied)
       st.n: id of the newest message this browser has; st.live: the server has this conversation */
    function blank(sid){ return { v:2, sid:sid || '', msgs:[], n:0, mode:'new', at:Date.now(), live:false, start:'', name:'' }; }
    var st = blank();
    var busy = false, chatFocus = null, pollT = null, unread = 0, preview = false, aiOn = true, idCtx = 'new';
    var idForm = $('.chat-id', chat), idErr = $('.id-err', idForm), idBack = $('.id-back', idForm), idGo = $('.id-go', idForm);
    var pickAI = $('.js-pick-ai', chat), pickOwner = $('.js-pick-owner', chat), title = $('#chat-h', chat);
    try {
      var saved = JSON.parse(localStorage.getItem(STORE) || 'null');
      if (saved && saved.sid && Date.now() - (saved.at || 0) < KEEP){
        if (saved.v === 2) st = saved;
        else {                                       // saved by the previous version: keep the conversation, re-read it
          st = blank(saved.sid); st.at = saved.at; st.mode = saved.mode || 'ai'; st.start = 'ai'; st.live = !!saved.n;
        }
      }
      ['bd-chat-v1','bd-chat-sid'].forEach(function(k){ sessionStorage.removeItem(k); });
    } catch(e){}
    function newSid(){
      var a = new Uint8Array(16); (window.crypto || {}).getRandomValues ? crypto.getRandomValues(a) : a.forEach(function(_, i){ a[i] = Math.random() * 256; });
      var name = st.name;
      st = blank([].map.call(a, function(x){ return ('0' + x.toString(16)).slice(-2); }).join(''));
      st.name = name || '';
      save();
    }
    if (!st.sid) newSid();
    function touch(){ st.at = Date.now(); save(); }   // the visitor used the chat: restart the 90 days
    function save(){ try { var c = {}; for (var k in st) c[k] = st[k]; c.msgs = st.msgs.slice(-80); localStorage.setItem(STORE, JSON.stringify(c)); } catch(e){} }

    function esc(t){ return t.replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
    function inline(t){
      t = esc(t);
      t = t.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
      t = t.replace(/\[([^\]]+)\]\(((?:https:\/\/|\/)[^\s)]+)\)/g, function(_, txt, url){
        var ext = /^https:/.test(url) && url.indexOf(location.host) < 0;
        return '<a href="' + url + '"' + (ext ? ' target="_blank" rel="noopener nofollow"' : '') + '>' + txt + '</a>';
      });
      t = t.replace(/(^|[\s(])(https:\/\/[^\s<)]+[^\s<).,])/g, '$1<a href="$2" target="_blank" rel="noopener nofollow">$2</a>');
      return t;
    }
    function md(text){
      var out = [], list = null;
      text.replace(/\r/g,'').split('\n').forEach(function(line){
        var m = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
        if (m){ if (!list){ list = []; } list.push('<li>' + inline(m[1]) + '</li>'); return; }
        if (list){ out.push('<ul>' + list.join('') + '</ul>'); list = null; }
        line = line.replace(/^#{1,6}\s+/, '');
        if (line.trim()) out.push('<p>' + inline(line) + '</p>');
      });
      if (list) out.push('<ul>' + list.join('') + '</ul>');
      return out.join('');
    }
    function bubble(role, text){
      var d = document.createElement('div');
      d.className = 'msg ' + ({ user:'u', agent:'team', note:'note' }[role] || 'a');
      if (role === 'user' || role === 'note') d.textContent = text;
      else {
        d.innerHTML = md(text);
        if (role === 'agent'){ var who = document.createElement('small'); who.className = 'who'; who.textContent = 'BD VENTURES TEAM'; d.insertBefore(who, d.firstChild); }
      }
      log.appendChild(d); return d;
    }
    function scroll(){ log.scrollTop = log.scrollHeight; }
    var WELCOME = 'Hello, I’m **BD Assistant**, BD Ventures’ AI. Ask me about our properties, buying, renting or investing in Nigerian property, or current market prices in any area: I check live data from Nigeria Property Centre. Tap **Chat with a human** below at any time to talk to a person.';
    function view(v){ chat.dataset.view = v; }
    function paintMode(){
      var owner = st.mode === 'waiting' || st.mode === 'human';
      var t = { new:'Choose who to chat with', ai:'AI · online · live market prices', waiting:'A team member will reply here',
                human:'Chatting with a human' }[st.mode] || '';
      if (stat) stat.textContent = t;
      if (title) title.textContent = st.mode === 'ai' ? 'BD Assistant' : 'BD Ventures';
      chat.dataset.mode = st.mode;
      ta.placeholder = owner ? 'Write your message…' : 'Ask about homes or prices…';
      if (human){ human.textContent = owner ? 'ASK BD ASSISTANT (AI)' : 'CHAT WITH A HUMAN'; human.hidden = owner && !aiOn; }
      if (pickAI){ pickAI.disabled = !aiOn; $('small', pickAI).textContent = aiOn ? 'Instant answers on our homes, prices and areas, with live market data. Any time, day or night.' : 'Offline right now. Please chat with a human.'; }
    }
    function render(){
      log.innerHTML = '';
      if (st.mode === 'new'){ view('pick'); paintMode(); return; }
      if (chat.dataset.view === 'pick') view('chat');
      if (st.start !== 'owner') bubble('assistant', WELCOME);
      st.msgs.forEach(function(m){ bubble(m.role, m.content); });
      chips.hidden = st.msgs.length > 0 || st.mode !== 'ai';
      paintMode(); scroll();
    }
    function offline(msg){
      var d = document.createElement('div'); d.className = 'msg e';
      d.textContent = msg + ' ';
      var b = document.createElement('button'); b.type = 'button'; b.textContent = 'Use the enquiry form instead';
      b.addEventListener('click', toForm);
      d.appendChild(document.createElement('br')); d.appendChild(b);
      log.appendChild(d); scroll();
    }
    function setBadge(){ fabs.forEach(function(b){ b.classList.toggle('has-new', unread > 0); b.setAttribute('data-new', unread || ''); }); }

    /* fetch messages the server has that this browser hasn't shown yet */
    var chain = Promise.resolve();
    function sync(){ chain = chain.then(doSync, doSync); return chain; }   // one at a time, always from the latest message
    function doSync(){
      if (preview || !st.live) return Promise.resolve();
      return fetch('/api/chat/' + st.sid + '?since=' + st.n, { cache:'no-store' }).then(function(r){
        if (r.status === 404){ newSid(); render(); return null; }      // the conversation was deleted: start again
        return r.ok ? r.json() : null;
      }).then(function(d){
        if (!d) return;
        var open = chat.classList.contains('open');
        $$('.pending', log).forEach(function(p){ p.remove(); });
        (d.messages || []).forEach(function(m){
          st.msgs.push(m);
          if (open) bubble(m.role, m.content);
          else if (m.role === 'agent' || m.role === 'assistant') unread++;
        });
        var was = st.mode;
        st.n = d.n; st.mode = d.mode || st.mode; if (d.name) st.name = d.name;
        if (d.messages && d.messages.length){ save(); if (open){ chips.hidden = true; scroll(); } }
        if (was !== st.mode) save();
        /* BD Assistant handed the chat to the owner: ask for a name if we don't have one */
        if (was === 'ai' && st.mode === 'waiting' && !st.name && open) showId('handoff');
        paintMode(); setBadge();
      }).catch(function(){});
    }
    function schedule(){
      clearTimeout(pollT);
      var open = chat.classList.contains('open'), recent = Date.now() - st.at < 864e5;
      var wait = document.hidden ? 0 : open ? (st.mode === 'ai' ? 8000 : 4000) : (st.mode !== 'ai' && recent ? 30000 : 0);
      if (wait && st.live) pollT = setTimeout(function(){ if (busy) schedule(); else sync().then(schedule); }, wait);
    }
    document.addEventListener('visibilitychange', function(){ if (!document.hidden && st.live) sync().then(schedule); else schedule(); });

    /* choosing who to talk to */
    function showId(ctx){
      idCtx = ctx;
      idBack.textContent = ctx === 'handoff' ? 'SKIP' : 'BACK';
      idErr.hidden = true;
      idForm.elements.name.value = idForm.elements.name.value || st.name || '';
      view('id');
      setTimeout(function(){ idForm.elements[idForm.elements.name.value ? 'contact' : 'name'].focus(); }, 60);
    }
    function chooseAI(){
      if (!aiOn || busy) return;
      if (st.mode === 'new'){ st.mode = 'ai'; st.start = 'ai'; touch(); render(); ta.focus(); return; }
      busy = true;
      postJSON('/api/chat/' + st.sid + '/ai', {}).then(function(res){
        if (!res.ok) throw { soft: res.d.error };
        st.mode = 'ai'; touch(); return sync();
      }).catch(function(err){ offline(err && err.soft ? err.soft : 'Sorry, that didn’t work. Please try again.'); })
        .then(function(){ busy = false; paintMode(); chips.hidden = true; schedule(); ta.focus(); });
    }
    function chooseOwner(){
      if (busy || preview) return;
      showId(st.mode === 'new' ? 'new' : 'switch');
    }
    idForm.addEventListener('submit', function(e){
      e.preventDefault();
      var name = idForm.elements.name.value.trim(), contact = idForm.elements.contact.value.trim();
      var bad = name.length < 2 ? 'Please enter your name.' :
        contact && !validEmail(contact) && contact.replace(/\D/g, '').length < 7 ? 'Please enter a phone number or an email address, or leave it empty.' : '';
      if (bad){ idErr.textContent = bad; idErr.hidden = false; return; }
      if (busy) return;
      busy = true; idGo.disabled = true; idErr.hidden = true;
      var first = st.mode === 'new';
      postJSON('/api/chat/' + st.sid + '/owner', { name:name, contact:contact, page:location.pathname }).then(function(res){
        if (!res.ok) throw { soft: res.d.error || 'Sorry, that didn’t work. Please try again.' };
        st.live = true; st.name = name; st.mode = res.d.mode || 'waiting';
        if (first) st.start = 'owner';
        touch(); render(); view('chat');
        return sync();
      }).then(function(){ ta.focus(); }, function(err){
        idErr.textContent = err && err.soft ? err.soft : 'Sorry, we couldn’t connect. Please try again.'; idErr.hidden = false;
      }).then(function(){ busy = false; idGo.disabled = false; schedule(); });
    });
    idBack.addEventListener('click', function(){ view(st.mode === 'new' ? 'pick' : 'chat'); if (st.mode !== 'new') ta.focus(); });
    if (pickAI) pickAI.addEventListener('click', chooseAI);
    if (pickOwner) pickOwner.addEventListener('click', chooseOwner);

    function setOpen(open){
      if (open){
        chatFocus = document.activeElement;
        chat.hidden = false;
        requestAnimationFrame(function(){ chat.classList.add('open'); });
        root.classList.add('chat-open');
        fabs.forEach(function(b){ b.setAttribute('aria-expanded','true'); });
        unread = 0; setBadge();
        render();
        if (st.mode !== 'new' && matchMedia('(pointer:fine)').matches) setTimeout(function(){ ta.focus(); }, 60);
        fetch('/api/config', { cache:'no-store' }).then(function(r){ return r.json(); }).catch(function(){ return null; }).then(function(c){
          if (!c){ preview = true; if (!chat.dataset.warned){ chat.dataset.warned = '1'; view('chat'); offline('The chat works on the live website. It isn’t available in this preview.'); } return; }
          aiOn = !!c.chat; paintMode();
          if (st.live) sync().then(schedule); else schedule();
        });
      } else {
        chat.classList.remove('open');
        root.classList.remove('chat-open');
        fabs.forEach(function(b){ b.setAttribute('aria-expanded','false'); });
        setTimeout(function(){ if (!chat.classList.contains('open')) chat.hidden = true; }, 380);
        if (chatFocus && chatFocus.focus) chatFocus.focus();
        schedule();
      }
    }
    function toForm(){
      var m = document.getElementById('f-msg');
      var lastQ = st.msgs.filter(function(x){ return x.role === 'user'; }).pop();
      if (m && !m.value && lastQ) m.value = 'I was asking in the chat: “' + lastQ.content.slice(0, 300) + '”';
      setOpen(false);
      var c = document.getElementById('contact');
      if (c) c.scrollIntoView({ behavior: RM ? 'auto' : 'smooth' });
      else location.href = '/#contact';
      setTimeout(function(){ var n = document.getElementById('f-name'); if (n) n.focus({ preventScroll:true }); }, RM ? 0 : 700);
    }
    function ask(q){
      q = q.trim();
      if (!q || busy || preview || st.mode === 'new') return;
      busy = true; chips.hidden = true; touch();
      var mine = bubble('user', q); mine.classList.add('pending');
      ta.value = ''; grow(); send.disabled = true;
      if (st.mode === 'ai'){
        var t = document.createElement('div'); t.className = 'typing pending';
        t.innerHTML = '<span><i></i><i></i><i></i></span>Checking…';
        log.appendChild(t);
      }
      scroll();
      var failed = null;
      postJSON('/api/chat', { message: q, sid: st.sid, page: location.pathname }).then(function(res){
        if (res.ok) st.live = true;
        else { failed = res.d.error || 'Sorry, something went wrong. Please try again.'; if (res.status === 429 || res.status === 400) ta.value = q; }
      }, function(){ failed = 'Sorry, we couldn’t connect. Please try again.'; ta.value = q; })
      .then(sync)
      .then(function(){
        $$('.pending', log).forEach(function(p){ p.remove(); });
        if (failed) offline(failed);
        busy = false; grow(); send.disabled = !ta.value.trim(); schedule();
      });
    }
    function grow(){ ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 132) + 'px'; }
    ta.addEventListener('input', function(){ grow(); send.disabled = busy || !ta.value.trim(); });
    ta.addEventListener('keydown', function(e){ if (e.key === 'Enter' && !e.shiftKey && !e.isComposing){ e.preventDefault(); ask(ta.value); } });
    cform.addEventListener('submit', function(e){ e.preventDefault(); ask(ta.value); });
    $$('button', chips).forEach(function(b){ b.addEventListener('click', function(){ ask(b.textContent); }); });
    fabs.forEach(function(b){ b.addEventListener('click', function(){ if (ov.classList.contains('open')) setMenu(false); setOpen(true); }); });
    $('.chat-x', chat).addEventListener('click', function(){ setOpen(false); });
    $('.chat-new', chat).addEventListener('click', function(){
      if (busy) return;
      if (st.live && !window.confirm('Start a new conversation? This one will no longer be shown on this device.')) return;
      newSid(); delete chat.dataset.warned; render();
    });
    if (human) human.addEventListener('click', function(){ if (st.mode === 'ai') chooseOwner(); else chooseAI(); });
    var form = $('.js-advisor', chat); if (form) form.addEventListener('click', toForm);
    document.addEventListener('keydown', function(e){ if (e.key === 'Escape' && chat.classList.contains('open')) setOpen(false); });
    paintMode();
    /* a returning visitor talking to the owner: check once for replies */
    if (st.live && st.mode !== 'ai') sync().then(schedule);
  })();

  /* ---------- shared API for home.js ---------- */
  window.BDUI = { RM: RM, decode: decode, settle: settle, reserve: reserve, labels: labels, setMenu: setMenu };

  /* sub-pages: settle labels once fonts are in (the homepage does its own entrance) */
  if (!stage){
    var fin = function(){ reserve(); root.classList.remove('anim'); };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fin); else addEventListener('load', fin);
    var rt; addEventListener('resize', function(){ clearTimeout(rt); rt = setTimeout(reserve, 160); });
  }
})();
