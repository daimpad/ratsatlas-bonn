// Ratsgeschehen in Zahlen (in-zahlen/): Karten „Für Fachleute“ auf dem Telefon eingeklappt, ohne Skript offen;
// ein Sprung auf eine eingeklappte Karte (#…) öffnet sie.
(function () {
  "use strict";
  if (window.matchMedia("(max-width: 600px)").matches) {
    document.querySelectorAll("details.iz-fach-karte").forEach(function (d) { d.open = false; });
  }
  function oeffne() {
    var id = decodeURIComponent(location.hash.slice(1));
    var ziel = id && document.getElementById(id);
    var d = ziel && ziel.closest("details");
    if (d) d.open = true;
  }
  window.addEventListener("hashchange", oeffne);
  oeffne();
})();
