// nsm-diag overlay for KasmVNC session pages (t4, Slicer).
//
// Injected at pod start next to KasmVNC's index.html (see nsm_diag.vnc.kasm_patch). KasmVNC marks
// its state with classes on <html>: noVNC_connecting / noVNC_connected / noVNC_disconnecting /
// noVNC_disconnected / noVNC_reconnecting. When a connected session loses its connection for more
// than a few seconds, ask the hub (/services/nsm-diag/api/diagnose, same origin, "source" cookie)
// why, and show the answer over the desktop. Keep checking; hide the overlay when the desktop is
// connected again. If the hub itself does not answer, the platform is restarting.
(function () {
  'use strict';
  if (window.__nsmDiag) return;
  window.__nsmDiag = true;

  var DIAG = '/services/nsm-diag/api/diagnose';
  var lang = String(navigator.language || 'en').toLowerCase().indexOf('es') === 0 ? 'es' : 'en';
  var T = {
    es: {
      hubTitle: 'La plataforma se est\u00e1 reiniciando',
      hubBody: 'La plataforma no responde ahora mismo, normalmente por un reinicio. Se reintenta autom\u00e1ticamente.',
      checking: 'Comprobando...',
      next: function (s) { return 'Se vuelve a comprobar en ' + s + ' s.'; },
      reload: 'Recargar',
      home: 'Ir al inicio',
      close: 'Cerrar'
    },
    en: {
      hubTitle: 'The platform is restarting',
      hubBody: 'The platform is not responding right now, usually because of a restart. Retrying automatically.',
      checking: 'Checking...',
      next: function (s) { return 'Checking again in ' + s + ' s.'; },
      reload: 'Reload',
      home: 'Go to start page',
      close: 'Close'
    }
  }[lang];

  var html = document.documentElement;
  var box = null, timer = null, wasConnected = false, lostSince = 0, polling = false, dismissed = false;

  function connected() { return html.classList.contains('noVNC_connected'); }
  function lost() {
    return html.classList.contains('noVNC_disconnected') || html.classList.contains('noVNC_reconnecting');
  }

  function el(tag, css, text) {
    var e = document.createElement(tag);
    if (css) e.style.cssText = css;
    if (text) e.textContent = text;
    return e;
  }

  function button(label, primary, onclick) {
    var b = el('button', 'margin-left:8px;padding:6px 14px;border-radius:3px;cursor:pointer;font:inherit;' +
      (primary ? 'background:#1976d2;color:#fff;border:1px solid #1976d2;' : 'background:#fff;color:#333;border:1px solid #999;'), label);
    b.onclick = onclick;
    return b;
  }

  function show(title, msg, action) {
    if (dismissed) return;
    if (!box) {
      box = el('div', 'position:fixed;inset:0;z-index:2147483000;background:rgba(0,0,0,.45);display:flex;' +
        'align-items:center;justify-content:center;font:14px/1.45 system-ui,sans-serif;');
      var card = el('div', 'background:#fff;color:#222;max-width:34em;padding:20px 22px;border-radius:6px;' +
        'box-shadow:0 6px 24px rgba(0,0,0,.35);');
      box._title = el('div', 'font-weight:600;font-size:16px;margin-bottom:8px;');
      box._msg = el('div', 'margin-bottom:10px;');
      box._status = el('div', 'color:#777;font-size:12px;margin-bottom:12px;');
      box._buttons = el('div', 'text-align:right;');
      card.appendChild(box._title); card.appendChild(box._msg); card.appendChild(box._status); card.appendChild(box._buttons);
      box.appendChild(card);
      document.body.appendChild(box);
    }
    box._title.textContent = title;
    box._msg.textContent = msg;
    box._buttons.innerHTML = '';
    box._buttons.appendChild(button(T.close, false, function () { dismissed = true; hide(); }));
    if (action === 'restart') {
      // The session is gone: the hub's start page lets the user open a new one
      box._buttons.appendChild(button(T.home, true, function () { window.location.href = '/'; }));
    } else {
      box._buttons.appendChild(button(T.reload, false, function () { window.location.reload(); }));
    }
  }

  function status(text) { if (box) box._status.textContent = text; }

  function hide() {
    if (box) { box.remove(); box = null; }
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function diagnose() {
    try {
      var r = await fetch(DIAG, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
      if (!r.ok) return null;
      return await r.json();
    } catch (e) {
      return null;
    }
  }

  async function poll() {
    if (polling) return;
    polling = true;
    try {
      while (!connected() && !dismissed) {
        var d = await diagnose();
        var wait = 5;
        if (!d) {
          show(T.hubTitle, T.hubBody, 'wait');
        } else if (d.code === 'reachable') {
          // Session pod is fine: KasmVNC's own reconnect will get there; say so meanwhile
          show((d.title || {})[lang] || '', (d.message || {})[lang] || '', 'wait');
        } else {
          show((d.title || {})[lang] || d.code, (d.message || {})[lang] || '', d.action);
          wait = Math.max(5, Math.min(60, d.retry_after || 10));
        }
        for (var s = wait; s > 0 && !connected() && !dismissed; s--) {
          status(T.next(s));
          await sleep(1000);
        }
        status(T.checking);
      }
    } finally {
      polling = false;
      if (connected()) { hide(); dismissed = false; }
    }
  }

  function onState() {
    if (connected()) {
      wasConnected = true;
      lostSince = 0;
      hide();
      dismissed = false;
      return;
    }
    if (wasConnected && lost()) {
      if (!lostSince) lostSince = Date.now();
      clearTimeout(timer);
      // Short blips are handled by KasmVNC's reconnect; only explain drops that last
      timer = setTimeout(function () { if (!connected()) poll(); }, 4000);
    }
  }

  new MutationObserver(onState).observe(html, { attributes: true, attributeFilter: ['class'] });
  onState();
})();
