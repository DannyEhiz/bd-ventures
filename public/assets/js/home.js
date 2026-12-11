/* BD Ventures — homepage only: hero films and chapters, parallax, manifesto, process line,
   film band, featured-listings carousel and service image peek. Needs site.js (window.BDUI). */
(function(){
  "use strict";
  var UI = window.BDUI || {};
  var root = document.documentElement;
  var RM = UI.RM, decode = UI.decode, settle = UI.settle, reserve = UI.reserve, labels = UI.labels || [];

  /* ---------- 2. HERO PARALLAX ---------- */
  var stage = document.querySelector('.stage');
  var bg = document.querySelector('.bg');
  var tx = 0, ty = 0, cx = 0, cy = 0, running = false, heroVisible = true;
  function tick(){
    cx += (tx - cx) * 0.045; cy += (ty - cy) * 0.045;
    var w = innerWidth, h = innerHeight;
    var dx = -cx * w * 0.0156, dy = -cy * h * 0.015;
    var cover = 2 * Math.max(Math.abs(dx) / w, Math.abs(dy) / h);
    var sc = 1 + cover + 0.014 * Math.max(0, cy);
    bg.style.transform = 'translate3d(' + dx.toFixed(2) + 'px,' + dy.toFixed(2) + 'px,0) scale(' + sc.toFixed(4) + ')';
    if (Math.abs(tx - cx) < 0.0004 && Math.abs(ty - cy) < 0.0004){ running = false; return; }
    requestAnimationFrame(tick);
  }
  function wake(){ if (!running && !RM && motionOn){ running = true; requestAnimationFrame(tick); } }
  addEventListener('pointermove', function(e){
    if (e.pointerType === 'touch' || !heroVisible) return;
    tx = (e.clientX / innerWidth) * 2 - 1; ty = (e.clientY / innerHeight) * 2 - 1; wake();
  }, {passive:true});
  document.addEventListener('pointerleave', function(){ tx = 0; ty = 0; wake(); });

  /* ---------- 3. MOTION TOGGLE ---------- */
  var motionOn = !RM;
  var mbtn = document.querySelector('.motion');
  var scenes = [].slice.call(document.querySelectorAll('.bg video'));
  function applyMotion(){
    mbtn.setAttribute('aria-pressed', String(motionOn));
    mbtn.classList.toggle('off', !motionOn);
    var t = mbtn.querySelector('.t'); t.dataset.text = motionOn ? 'MOTION ON' : 'MOTION OFF'; decode(t);
    scenes.forEach(function(v){
      if (!v.classList.contains('on')) return;
      if (motionOn && heroVisible){ var p = v.play(); if (p && p.catch) p.catch(function(){}); } else v.pause();
    });
    if (!motionOn){ tx = ty = 0; bg.style.transform = ''; cx = cy = 0; }
  }
  mbtn.addEventListener('click', function(){ motionOn = !motionOn; applyMotion(); });
  if (RM){ motionOn = false; mbtn.classList.add('off'); mbtn.setAttribute('aria-pressed','false'); mbtn.querySelector('.t').dataset.text = 'MOTION OFF'; mbtn.querySelector('.t').textContent = 'MOTION OFF'; scenes[0].removeAttribute('autoplay'); scenes[0].pause(); }

  /* ---------- 4. CHAPTERS ---------- */
  var COPY = {
    vision: ['Ground worth ', 'building on',
      'BD Ventures develops, sells and manages considered homes and commercial spaces. From the first viewing to the day you collect your keys, one team carries your project and answers to you.'],
    design: ['Design that ', 'earns its place',
      'We shape every building around its street, its light and the people who will live in it, so it still feels right long after the scaffolding comes down.'],
    craft: ['Built once, ', 'built properly',
      'Our site teams test every joint, finish and fitting before a key changes hands. Quality isn’t a phase of the project; it’s the standard we hold from foundation to handover.'],
    living: ['Spaces you ', 'grow into',
      'Light-filled rooms, generous storage and outdoor space you’ll actually use. We plan homes around how families really live, today and ten years from now.'],
    value: ['Value that ', 'holds its ground',
      'Each location is chosen for access, infrastructure and long-term demand, so your home is also a sound investment, whether you live in it, let it or pass it on.'],
    legacy: ['Rooted in ', 'trust',
      'BD Ventures was founded on a simple promise: tell clients the truth, deliver what we sign for and stand behind it after handover. Every project still starts there.']
  };
  var hero = document.querySelector('.hero');
  var rises = [].slice.call(hero.querySelectorAll('.hrise'));
  var blurb = hero.querySelector('.blurb');
  var chapter = 'vision', swapT = 0;
  function showScene(v){
    if (!v.getAttribute('src')){ v.preload = 'auto'; v.src = v.dataset.src; v.load(); }
    function go(){
      if (v.dataset.chapter !== chapter) return;
      try { v.currentTime = 0; } catch(err){}
      if (motionOn){ var pr = v.play(); if (pr && pr.catch) pr.catch(function(){}); }
      scenes.forEach(function(o){
        if (o === v){ o.classList.add('on'); return; }
        if (!o.classList.contains('on')) return;
        o.classList.remove('on');
        setTimeout(function(){ if (!o.classList.contains('on')) o.pause(); }, 950);
      });
    }
    if (v.readyState >= 3) go(); else v.addEventListener('canplay', go, { once: true });
  }
  function showChapter(id){
    if (!COPY[id] || id === chapter) return;
    chapter = id;
    scenes.forEach(function(v){ if (v.dataset.chapter === id) showScene(v); });
    var c = COPY[id];
    clearTimeout(swapT);
    hero.classList.add('swapping');
    swapT = setTimeout(function(){
      rises[0].textContent = c[0]; rises[1].textContent = c[1]; blurb.textContent = c[2];
      void hero.offsetWidth;
      hero.classList.remove('swapping');
    }, RM ? 0 : 500);
  }
  var rail = document.querySelector('.index');
  var chapterLinks = [].slice.call(rail.querySelectorAll('a'));
  function selectChapter(a){
    chapterLinks.forEach(function(x){ x.parentNode.classList.remove('on'); x.removeAttribute('aria-current'); });
    a.parentNode.classList.add('on'); a.setAttribute('aria-current', 'true');
    decode(a.querySelector('.t'));
    showChapter(a.getAttribute('href').slice(1));
    /* on phones the rail is a horizontal row: keep the chosen tab in view */
    if (rail.scrollWidth > rail.clientWidth + 2){
      var li = a.parentNode;
      rail.scrollTo({left: li.offsetLeft - (rail.clientWidth - li.offsetWidth) / 2, behavior: RM ? 'auto' : 'smooth'});
    }
  }
  chapterLinks.forEach(function(a){
    a.addEventListener('click', function(e){ e.preventDefault(); selectChapter(a); });
  });
  /* swipe the film left or right to change chapter */
  var sx = 0, sy = 0, st = 0;
  stage.addEventListener('touchstart', function(e){
    if (e.target.closest('.index, .masthead, .dock, .cta')) { st = 0; return; }
    sx = e.touches[0].clientX; sy = e.touches[0].clientY; st = Date.now();
  }, {passive:true});
  stage.addEventListener('touchend', function(e){
    if (!st) return;
    var dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy;
    if (Date.now() - st < 700 && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.4){
      var i = chapterLinks.findIndex(function(a){ return a.parentNode.classList.contains('on'); });
      var n = (i + (dx < 0 ? 1 : -1) + chapterLinks.length) % chapterLinks.length;
      selectChapter(chapterLinks[n]);
    }
    st = 0;
  }, {passive:true});

  /* hero visibility comes from site.js (it also drives the sticky bar) */
  document.addEventListener('bd:hero', function(e){
    heroVisible = e.detail;
    scenes.forEach(function(v){ if (!v.classList.contains('on')) return;
      if (heroVisible && motionOn){ var p = v.play(); if (p && p.catch) p.catch(function(){}); } else v.pause(); });
  });

  /* ---------- 8. MANIFESTO: words light up as you read ---------- */
  var say = document.querySelector('[data-say]'), words = [];
  if (say){
    (function split(node, gold){
      [].slice.call(node.childNodes).forEach(function(n){
        if (n.nodeType === 3){
          var frag = document.createDocumentFragment();
          n.textContent.split(/(\s+)/).forEach(function(p){
            if (!p) return;
            if (/^\s+$/.test(p)){ frag.appendChild(document.createTextNode(p)); return; }
            var s = document.createElement('span'); s.className = 'w' + (gold ? ' g' : ''); s.textContent = p;
            words.push(s); frag.appendChild(s);
          });
          n.parentNode.replaceChild(frag, n);
        } else if (n.nodeType === 1){ split(n, gold || n.classList.contains('g')); }
      });
    })(say, false);
    if (RM) words.forEach(function(w){ w.classList.add('lit'); });
  }

  /* ---------- 9. SCROLL-LINKED: manifesto, process line, image drift ---------- */
  var steps = document.querySelector('[data-steps]');
  var fill = steps && steps.querySelector('.fill');
  var stepEls = steps ? [].slice.call(steps.querySelectorAll('.step')) : [];
  var par = [].slice.call(document.querySelectorAll('[data-par]'));
  var ticking = false;
  function onScroll(){
    ticking = false;
    var vh = innerHeight;
    if (say && !RM){
      var r = say.getBoundingClientRect();
      var p = Math.min(1, Math.max(0, (vh * 0.85 - r.top) / (r.height + vh * 0.45)));
      var k = Math.round(p * words.length);
      for (var i = 0; i < words.length; i++) words[i].classList.toggle('lit', i < k);
    }
    if (steps){
      var s = steps.getBoundingClientRect();
      var vert = innerWidth <= 640;
      var q = vert ? Math.min(1, Math.max(0, (vh * 0.7 - s.top) / s.height))
                   : Math.min(1, Math.max(0, (vh * 0.75 - s.top) / (vh * 0.5)));
      if (fill) fill.style.transform = (vert ? 'scaleY(' : 'scaleX(') + q.toFixed(3) + ')';
      stepEls.forEach(function(el, i){ el.classList.toggle('on', q >= i / (stepEls.length - 1) - 0.001 && q > 0); });
    }
    if (!RM) par.forEach(function(img){
      var b = img.parentNode.getBoundingClientRect();
      var c = (b.top + b.height / 2 - vh / 2) / vh;
      img.style.transform = 'translate3d(0,' + (-8 + c * -10).toFixed(2) + '%,0)';
    });
  }
  addEventListener('scroll', function(){ if (!ticking){ ticking = true; requestAnimationFrame(onScroll); } }, {passive:true});
  addEventListener('resize', onScroll);
  onScroll();

  /* ---------- 10. FILM BAND: load and play only while on screen ---------- */
  var film = document.querySelector('.film video');
  if (film && 'IntersectionObserver' in window){
    new IntersectionObserver(function(es){
      es.forEach(function(e){
        if (e.isIntersecting){
          if (!film.getAttribute('src')){ film.preload = 'auto'; film.src = film.dataset.src; }
          if (!RM && motionOn){ var p = film.play(); if (p && p.catch) p.catch(function(){}); }
        } else film.pause();
      });
    }, {threshold:0.05}).observe(film);
  }

  /* ---------- 11. PROPERTY FILTERS ---------- */
  var fbtns = [].slice.call(document.querySelectorAll('.filters button'));
  var props = [].slice.call(document.querySelectorAll('.prop'));
  fbtns.forEach(function(b){
    b.addEventListener('click', function(){
      var f = b.dataset.f;
      fbtns.forEach(function(x){ x.setAttribute('aria-pressed', String(x === b)); });
      props.forEach(function(p){
        var show = f === 'all' || p.dataset.k === f;
        if (show && p.classList.contains('hide')){
          p.classList.remove('hide'); p.style.opacity = 0; p.style.transform = 'translateY(14px)';
          requestAnimationFrame(function(){ requestAnimationFrame(function(){ p.style.opacity = ''; p.style.transform = ''; }); });
        } else if (!show) p.classList.add('hide');
      });
    });
  });
  /* phones: the grid is a swipe carousel; buttons, counter, progress and arrow keys drive it */
  var grid = document.querySelector('.grid');
  if (grid){
  var gp = document.querySelector('.gnav .gp'), gn = document.querySelector('.gnav .gn');
  var gc = document.querySelector('.gnav .gc'), gbar = document.querySelector('.gnav .gbar i');
  function shown(){ return props.filter(function(p){ return !p.classList.contains('hide'); }); }
  function curIndex(){
    var list = shown(), best = 0, d = Infinity, L = grid.getBoundingClientRect().left + parseFloat(getComputedStyle(grid).paddingLeft);
    list.forEach(function(p, i){ var x = Math.abs(p.getBoundingClientRect().left - L); if (x < d){ d = x; best = i; } });
    return best;
  }
  function syncNav(){
    var list = shown(), n = list.length, i = curIndex();
    var atEnd = grid.scrollLeft + grid.clientWidth >= grid.scrollWidth - 4;
    if (atEnd) i = n - 1;
    gc.innerHTML = '<b>' + (i + 1) + '</b> / ' + n;
    gp.disabled = grid.scrollLeft <= 4; gn.disabled = atEnd;
    gbar.style.width = (100 / n) + '%'; gbar.style.left = (100 * i / n) + '%';
  }
  function go(dir){
    var list = shown(), i = Math.max(0, Math.min(list.length - 1, curIndex() + dir));
    var L = grid.getBoundingClientRect().left + parseFloat(getComputedStyle(grid).paddingLeft);
    grid.scrollBy({left: list[i].getBoundingClientRect().left - L, behavior: RM ? 'auto' : 'smooth'});
  }
  gp.addEventListener('click', function(){ go(-1); });
  gn.addEventListener('click', function(){ go(1); });
  grid.addEventListener('keydown', function(e){
    if (grid.scrollWidth <= grid.clientWidth + 2) return;
    if (e.key === 'ArrowRight'){ e.preventDefault(); go(1); }
    if (e.key === 'ArrowLeft'){ e.preventDefault(); go(-1); }
  });
  var gt = 0;
  grid.addEventListener('scroll', function(){ cancelAnimationFrame(gt); gt = requestAnimationFrame(syncNav); }, {passive:true});
  fbtns.forEach(function(b){ b.addEventListener('click', function(){ grid.scrollLeft = 0; requestAnimationFrame(syncNav); }); });
  addEventListener('resize', syncNav);
  syncNav();
  }

  /* ---------- 12. SERVICE ROW IMAGE PEEK ---------- */
  var peek = document.querySelector('.svc-peek');
  var pimgs = peek ? [].slice.call(peek.querySelectorAll('img')) : [];
  var px = 0, py = 0, qx = 0, qy = 0, pr = false;
  function ptick(){
    qx += (px - qx) * 0.14; qy += (py - qy) * 0.14;
    peek.style.transform = 'translate3d(' + (qx + 28).toFixed(1) + 'px,' + (qy - 110).toFixed(1) + 'px,0)';
    if (peek.classList.contains('on') || Math.abs(px - qx) > .5) requestAnimationFrame(ptick); else pr = false;
  }
  [].forEach.call(document.querySelectorAll('.svc a'), function(a){
    a.addEventListener('pointerenter', function(e){
      if (e.pointerType === 'touch' || RM) return;
      pimgs.forEach(function(im, i){ im.classList.toggle('on', i === +a.dataset.peek); });
      if (!peek.classList.contains('on')){ qx = px = e.clientX; qy = py = e.clientY; }
      peek.classList.add('on'); if (!pr){ pr = true; requestAnimationFrame(ptick); }
    });
    a.addEventListener('pointermove', function(e){ px = e.clientX; py = e.clientY; });
    a.addEventListener('pointerleave', function(){ peek.classList.remove('on'); });
  });

  /* ---------- 13b. FAQ structured data (built from the visible answers) ---------- */
  (function(){
    var qa = [].slice.call(document.querySelectorAll('[data-faq] details')).map(function(d){
      var q = d.querySelector('summary').textContent.trim();
      var a = d.querySelector('.a').textContent.replace(/\s+/g,' ').trim();
      return { '@type':'Question', name:q, acceptedAnswer:{ '@type':'Answer', text:a } };
    });
    if (!qa.length) return;
    var sc = document.createElement('script'); sc.type = 'application/ld+json';
    sc.textContent = JSON.stringify({ '@context':'https://schema.org', '@type':'FAQPage', mainEntity:qa });
    document.head.appendChild(sc);
  })();

  /* ---------- 14. BOOT ---------- */
  function boot(){
    reserve();
    if (RM) return;
    function at(sel, t0, step){
      [].slice.call(document.querySelectorAll(sel)).forEach(function(el, i){
        setTimeout(function(){ decode(el); }, t0 + i * (step || 0));
      });
    }
    at('.stage .enter .t', 330);
    at('.stage .menu .t', 390);
    at('.stage .links a .t', 360, 45);
    at('.index li.on .t', 660);
    at('.index li:not(.on) .t', 720, 55);
    at('.cta .t', 900);
    at('.dock .t', 1000, 60);
    setTimeout(function(){ root.classList.remove('anim'); }, 2200);
    setTimeout(function(){ labels.forEach(settle); }, 2600);
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(boot); else addEventListener('load', boot);
  var rt;
  addEventListener('resize', function(){ clearTimeout(rt); rt = setTimeout(reserve, 160); });
})();
