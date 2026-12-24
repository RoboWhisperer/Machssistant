/* Mach — the panel's behaviour.
   State comes from the daemon over one WebSocket. The needle is driven by the real
   microphone level and the real voice level, never by a fake timer. */

(function () {
  'use strict';

  var byId = function (id) { return document.getElementById(id); };

  var logEl = byId('log');
  var emptyEl = byId('empty');
  var needle = byId('needle');
  var numberEl = byId('mach-number');
  var wordEl = byId('state-word');
  var clockEl = byId('clock');
  var talkBtn = byId('talk');
  var stopBtn = byId('stop');

  /* The scale runs from -62 to 62 degrees. At rest the needle parks just outside it, the
     way an airspeed needle sits below zero when the aircraft is standing still. */
  var REST = -70;
  var MIN = -62;
  var MAX = 62;
  var SWEEP = MAX - MIN;

  var WORDS = {
    idle: 'READY', listening: 'LISTENING', thinking: 'WORKING',
    acting: 'WORKING', speaking: 'SPEAKING', error: 'ERROR', offline: 'OFFLINE'
  };
  var ACTIVE = { listening: 1, thinking: 1, acting: 1, speaking: 1 };
  var BUSY = { thinking: 1, acting: 1, speaking: 1 };

  var state = 'idle';
  var level = 0;
  var angle = REST;
  var raf = 0;
  var lastFrame = 0;

  var exchanges = new Map();
  var autoscroll = true;
  var socket = null;
  var retries = 0;
  var pttOn = false;

  /* ------------------------------------------------------------------ scale */

  function buildScale() {
    var cx = 224, cy = 192, rOuter = 170;
    var ticks = '';
    var labels = '';
    for (var i = 0; i <= 50; i++) {
      var a = (MIN + (SWEEP * i) / 50) * Math.PI / 180;
      var major = i % 5 === 0;
      var rInner = major ? 148 : 157;
      var x1 = (cx + rOuter * Math.sin(a)).toFixed(1);
      var y1 = (cy - rOuter * Math.cos(a)).toFixed(1);
      var x2 = (cx + rInner * Math.sin(a)).toFixed(1);
      var y2 = (cy - rInner * Math.cos(a)).toFixed(1);
      ticks += '<line' + (major ? ' class="major"' : '') +
        ' x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '"></line>';
      if (major && i % 10 === 0) {
        var rl = 129;
        var xl = (cx + rl * Math.sin(a)).toFixed(1);
        var yl = (cy - rl * Math.cos(a) + 4).toFixed(1);
        labels += '<text x="' + xl + '" y="' + yl + '">' + (i / 50).toFixed(1) + '</text>';
      }
    }
    byId('ticks').innerHTML = ticks;
    byId('labels').innerHTML = labels;
  }

  /* ----------------------------------------------------------------- needle */

  function target(now) {
    if (state === 'listening') return MIN + 26 + level * 44;
    if (state === 'speaking') return MIN + 12 + level * 92;
    if (state === 'thinking') return MIN + 30 + Math.sin(now / 430) * 20 + Math.sin(now / 150) * 4;
    if (state === 'acting') return MIN + 36 + Math.sin(now / 240) * 14 + Math.sin(now / 95) * 5;
    return REST;
  }

  function paint() {
    needle.setAttribute('transform', 'rotate(' + angle.toFixed(2) + ' 224 192)');
    var v = (angle - MIN) / SWEEP;
    numberEl.textContent = Math.max(0, Math.min(1, v)).toFixed(2);
  }

  function frame(now) {
    var dt = lastFrame ? Math.min(64, now - lastFrame) : 16;
    lastFrame = now;
    var want = target(now);
    var k = 1 - Math.pow(0.0015, dt / 260);
    angle += (want - angle) * Math.min(1, k);
    paint();
    if (ACTIVE[state] || Math.abs(want - angle) > 0.35) {
      raf = window.requestAnimationFrame(frame);
    } else {
      raf = 0;
      lastFrame = 0;
      angle = want;
      paint();
    }
  }

  function startLoop() {
    if (!raf) {
      lastFrame = 0;
      raf = window.requestAnimationFrame(frame);
    }
  }

  /* ------------------------------------------------------------------ state */

  function setState(next, detail) {
    var changed = next !== state;
    state = next;
    if (changed) {
      document.body.dataset.state = next;
      wordEl.textContent = WORDS[next] || String(next).toUpperCase();
      stopBtn.hidden = !BUSY[next];
      if (!ACTIVE[next]) level = 0;
    }
    if (ACTIVE[next] || Math.abs(target(performance.now()) - angle) > 0.35) startLoop();
    else paint();
  }

  /* -------------------------------------------------------------------- log */

  function clockText(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) d = new Date();
    var h = String(d.getHours()).padStart(2, '0');
    var m = String(d.getMinutes()).padStart(2, '0');
    return h + ':' + m;
  }

  function trimLog() {
    while (exchanges.size > 10) {
      var firstKey = exchanges.keys().next().value;
      var dead = exchanges.get(firstKey);
      if (dead && dead.el.parentNode) dead.el.parentNode.removeChild(dead.el);
      exchanges.delete(firstKey);
    }
  }

  function scrollSoon() {
    window.requestAnimationFrame(function () {
      if (autoscroll) logEl.scrollTop = logEl.scrollHeight;
    });
  }

  function exchange(id) {
    var found = exchanges.get(id);
    if (found) return found;
    if (emptyEl && emptyEl.parentNode) emptyEl.parentNode.removeChild(emptyEl);
    emptyEl = null;

    var el = document.createElement('article');
    el.className = 'x';
    el.dataset.id = id;

    var q = document.createElement('p');
    q.className = 'q';
    var at = document.createElement('span');
    at.className = 'at';
    at.textContent = clockText();
    var qt = document.createElement('span');
    qt.className = 'qt';
    q.appendChild(at);
    q.appendChild(qt);

    var acts = document.createElement('ol');
    acts.className = 'acts';

    var toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'acts-toggle';
    toggle.hidden = true;

    var answer = document.createElement('p');
    answer.className = 'a';
    answer.hidden = true;

    el.appendChild(q);
    el.appendChild(acts);
    el.appendChild(toggle);
    el.appendChild(answer);
    logEl.appendChild(el);

    var ex = {
      id: id, el: el, q: qt, at: at, acts: acts, toggle: toggle,
      answer: answer, count: 0, done: false, expanded: true
    };
    toggle.addEventListener('click', function () {
      ex.expanded = !ex.expanded;
      acts.hidden = !ex.expanded;
      toggle.setAttribute('aria-expanded', String(ex.expanded));
    });
    exchanges.set(id, ex);
    trimLog();
    return ex;
  }

  function collapse(ex) {
    if (ex.count <= 3 || !ex.expanded) return;
    ex.expanded = false;
    ex.acts.hidden = true;
    ex.toggle.hidden = false;
    ex.toggle.textContent = ex.count + ' actions';
    ex.toggle.setAttribute('aria-expanded', 'false');
  }

  function onAsk(ev) {
    var ex = exchange(ev.id);
    ex.at.textContent = clockText(ev.at);
    ex.q.textContent = ev.text;
    autoscroll = true;
    scrollSoon();
  }

  function onAction(ev) {
    var ex = exchange(ev.id);
    ex.count += 1;
    var li = document.createElement('li');
    li.className = 'act';
    li.dataset.status = ev.status || 'run';

    var tick = document.createElement('span');
    tick.className = 'tick';
    var body = document.createElement('span');
    body.className = 'act-text';
    var verb = document.createElement('span');
    verb.className = 'verb';
    verb.textContent = ev.verb || '';
    var obj = document.createElement('span');
    obj.className = 'obj';
    obj.textContent = ev.target || '';

    body.appendChild(verb);
    body.appendChild(obj);
    li.appendChild(tick);
    li.appendChild(body);
    ex.acts.appendChild(li);
    if (!ex.expanded) {
      ex.expanded = true;
      ex.acts.hidden = false;
      ex.toggle.hidden = true;
    }
    scrollSoon();
  }

  function onAnswer(ev) {
    var ex = exchange(ev.id);
    ex.answer.hidden = false;
    ex.answer.textContent = ev.text || '';
    ex.answer.dataset.streaming = ev.complete ? 'false' : 'true';
    if (ev.complete) {
      ex.done = true;
      collapse(ex);
    }
    scrollSoon();
  }

  function onNotice(ev) {
    var p = document.createElement('p');
    p.className = 'notice';
    p.dataset.level = ev.level || 'info';
    var tag = document.createElement('span');
    tag.className = 'notice-tag';
    tag.textContent = ev.level === 'error' ? 'ERROR' : ev.level === 'warn' ? 'WARN' : 'NOTE';
    var text = document.createElement('span');
    text.className = 'notice-text';
    text.textContent = ev.text || '';
    p.appendChild(tag);
    p.appendChild(text);
    logEl.appendChild(p);
    if (emptyEl && emptyEl.parentNode) emptyEl.parentNode.removeChild(emptyEl), (emptyEl = null);
    autoscroll = true;
    scrollSoon();
  }

  function apply(ev) {
    switch (ev.type) {
      case 'snapshot':
        setState(ev.state || 'idle', ev.detail);
        (ev.history || []).forEach(apply);
        scrollSoon();
        break;
      case 'state':
        setState(ev.state, ev.detail);
        break;
      case 'level':
        level = ev.v;
        if (ACTIVE[state]) startLoop();
        break;
      case 'ask': onAsk(ev); break;
      case 'action': onAction(ev); break;
      case 'answer': onAnswer(ev); break;
      case 'notice': onNotice(ev); break;
      default: break;
    }
  }

  /* ------------------------------------------------------------------- wire */

  function send(payload) {
    if (socket && socket.readyState === 1) socket.send(JSON.stringify(payload));
  }

  function connect() {
    var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    socket = new WebSocket(proto + '//' + location.host + '/ws');
    socket.addEventListener('open', function () {
      retries = 0;
      setState('idle');
    });
    socket.addEventListener('message', function (event) {
      var data;
      try {
        data = JSON.parse(event.data);
      } catch (err) {
        return;
      }
      apply(data);
    });
    socket.addEventListener('close', function () {
      setState('offline');
      retries += 1;
      window.setTimeout(connect, Math.min(6000, 350 * retries));
    });
    socket.addEventListener('error', function () { /* close handles recovery */ });
  }

  /* ------------------------------------------------------------- the controls */

  function press(on) {
    if (pttOn === on) return;
    pttOn = on;
    talkBtn.setAttribute('aria-pressed', String(on));
    send({ type: 'ptt', on: on });
    if (on) {
      setState('listening');
      startLoop();
    }
  }

  talkBtn.addEventListener('pointerdown', function (event) {
    event.preventDefault();
    try { talkBtn.setPointerCapture(event.pointerId); } catch (err) { /* older engines */ }
    press(true);
  });
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (name) {
    talkBtn.addEventListener(name, function () { press(false); });
  });

  stopBtn.addEventListener('click', function () {
    send({ type: 'stop' });
    setState('idle');
  });

  document.addEventListener('keydown', function (event) {
    if (event.code === 'Space' && !event.repeat) {
      event.preventDefault();
      press(true);
    }
    if (event.code === 'Escape') {
      send({ type: 'stop' });
      setState('idle');
    }
  });
  document.addEventListener('keyup', function (event) {
    if (event.code === 'Space') press(false);
  });

  logEl.addEventListener('scroll', function () {
    autoscroll = logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 44;
  });

  /* ------------------------------------------------------------------- start */

  function tickClock() {
    clockEl.textContent = clockText(null);
  }

  buildScale();
  paint();
  tickClock();
  window.setInterval(tickClock, 15000);
  window.setInterval(function () { send({ type: 'ping' }); }, 25000);
  connect();
})();
