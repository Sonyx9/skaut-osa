(function () {
  var el = document.getElementById("map");
  if (!el || !window.L) return;
  var css = getComputedStyle(document.documentElement);
  var color = function (l) { return css.getPropertyValue("--l-" + l).trim() || "#6f6c63"; };
  var map = L.map(el, { scrollWheelZoom: false });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);
  var markers = {}, bounds = [];
  PLACES.forEach(function (p) {
    var c = color(p.l);
    var m = L.circleMarker([p.lat, p.lon], {
      radius: 7 + Math.min(p.n, 12) * 0.6, color: c, weight: 3,
      fillColor: p.approx ? "#ffffff" : c, fillOpacity: p.approx ? 0.9 : 0.85, dashArray: p.approx ? "3 3" : null
    }).addTo(map);
    var box = document.createElement("div");
    box.className = "mpop";
    var k = document.createElement("p"); k.className = "mpop__k"; k.style.color = c;
    k.textContent = p.typ + (p.approx ? " · poloha přibližně" : "");
    var n = document.createElement("p"); n.className = "mpop__n"; n.textContent = p.name;
    var d = document.createElement("p"); d.textContent = p.d;
    var a = document.createElement("a"); a.href = "#" + p.id; a.style.fontWeight = "600";
    a.textContent = p.n + " záznamů na ose →";
    box.appendChild(k); box.appendChild(n); if (p.d) box.appendChild(d); box.appendChild(a);
    m.bindPopup(box);
    m.bindTooltip(p.name);
    m.on("click", function () { history.replaceState(null, "", "#" + p.id); mark(p.id, false); });
    markers[p.id] = m;
    bounds.push([p.lat, p.lon]);
  });
  var near = bounds.filter(function (b) { return b[0] > 50.45 && b[0] < 51.1 && b[1] > 14.5 && b[1] < 15.7; });
  if (near.length || bounds.length) map.fitBounds(near.length ? near : bounds, { padding: [24, 24] });

  function mark(id, scroll) {
    document.querySelectorAll(".mlist li.hit").forEach(function (x) { x.classList.remove("hit"); });
    var li = document.getElementById(id);
    if (!li) return;
    li.classList.add("hit");
    var d = li.querySelector("details"); if (d) d.open = true;
    if (scroll) li.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  window.__mapFilter = function () {
    Object.keys(markers).forEach(function (id) {
      var li = document.getElementById(id);
      var vis = !li || !li.hidden;
      if (vis && !map.hasLayer(markers[id])) markers[id].addTo(map);
      if (!vis && map.hasLayer(markers[id])) map.removeLayer(markers[id]);
    });
  };
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-fly]");
    if (!b) return;
    var m = markers[b.dataset.fly];
    if (!m) return;
    map.setView(m.getLatLng(), Math.max(map.getZoom(), 14));
    m.openPopup();
    el.scrollIntoView({ block: "center", behavior: "smooth" });
  });
  var r = document.getElementById("obdobi"), out = document.getElementById("obdobi-v");
  if (r) r.addEventListener("input", function () {
    out.textContent = r.min + " – " + r.value;
    if (window.__setYearMax) window.__setYearMax(+r.value === +r.max ? 0 : +r.value);
  });
  if (location.hash) {
    var id = location.hash.slice(1);
    if (markers[id]) { map.setView(markers[id].getLatLng(), 14); markers[id].openPopup(); }
    mark(id, true);
  }
})();
