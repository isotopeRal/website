/* Tagschicht (hell) und Nachtschicht (dunkel).
   Wird im <head> geladen, damit die Seite nicht erst hell aufblitzt.
   Ohne eigene Wahl gilt die Einstellung des Geräts; ein Klick auf den Knopf merkt sich die Wahl im Browser.
   Seiten, die selbst zeichnen (Wanderkarte, Führerkarte), hören auf das Ereignis „schichtwechsel“. */
(function () {
  'use strict';
  var wurzel = document.documentElement, geraet = window.matchMedia('(prefers-color-scheme: dark)');
  function gemerkt() { try { return localStorage.getItem('schicht'); } catch (e) { return null; } }
  function merken(s) { try { localStorage.setItem('schicht', s); } catch (e) { /* privates Fenster */ } }
  function soll() { return gemerkt() || (geraet.matches ? 'nacht' : 'tag'); }
  // data-theme ist das Hell/Dunkel-Merkmal, auf das die einzelnen Führer hören
  function setzen(s) { wurzel.dataset.schicht = s; wurzel.dataset.theme = s === 'nacht' ? 'dark' : 'light'; }
  setzen(soll());

  // Breite der Bildlaufleiste: Kartenseiten haben keine und rücken ihre Kopfzeile um dieses Maß ein (--ausgleich),
  // damit Menü und Umschalter beim Seitenwechsel nicht springen. Bei eingeblendeten Leisten (Handy, Trackpad) ist sie 0.
  var probe = document.createElement('div');
  probe.style.cssText = 'position:absolute;top:-99px;width:50px;height:50px;overflow:scroll';
  wurzel.appendChild(probe);
  wurzel.style.setProperty('--leiste', probe.offsetWidth - probe.clientWidth + 'px');
  probe.remove();

  var SONNE = '<circle cx="12" cy="12" r="4.6"/><path d="M12 1.5v3.2M12 19.3v3.2M1.5 12h3.2M19.3 12h3.2M4.6 4.6l2.2 2.2M17.2 17.2l2.2 2.2M4.6 19.4l2.2-2.2M17.2 6.800l2.2-2.2"/>';
  var MOND = '<path d="M20 14.6A8.600 8.600 0 0 1 9.400 4 8.600 8.600 0 1 0 20 14.600Z"/>';
  var knopf;
  function beschriften() {
    if (!knopf) return;
    var nacht = wurzel.dataset.schicht === 'nacht', ziel = nacht ? 'Tagschicht' : 'Nachtschicht';
    knopf.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + (nacht ? SONNE : MOND) + '</svg><span>' + ziel + '</span>';
    knopf.title = 'Zur ' + ziel + ' wechseln (' + (nacht ? 'helle' : 'dunkle') + ' Ansicht)';
    knopf.setAttribute('aria-label', knopf.title);
  }
  function wechseln(s) {
    if (s === wurzel.dataset.schicht) return;
    function tun() {
      setzen(s);
      beschriften();
      document.dispatchEvent(new Event('schichtwechsel'));
    }
    // weich überblenden, wo der Browser es kann
    if (document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(tun);
    else tun();
  }
  geraet.addEventListener('change', function () { wechseln(soll()); });
  window.addEventListener('storage', function (e) { if (e.key === 'schicht') wechseln(soll()); });
  document.addEventListener('DOMContentLoaded', function () {
    var kopf = document.querySelector('.kopf');
    if (!kopf) return;
    knopf = document.createElement('button');
    knopf.type = 'button';
    knopf.className = 'schichtknopf';
    knopf.addEventListener('click', function () {
      var s = wurzel.dataset.schicht === 'nacht' ? 'tag' : 'nacht';
      merken(s);
      wechseln(s);
    });
    beschriften();
    kopf.appendChild(knopf);
  });
})();
