// Ve jménu lilie – chování stránek. Bez JavaScriptu zůstane vidět všechno.
(function () {
  "use strict";
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
  var params = new URLSearchParams(location.search);

  // ---- menu na mobilu ----
  var sh = $(".sh"), mb = $(".menu-btn");
  if (sh && mb) {
    mb.addEventListener("click", function () {
      var open = sh.classList.toggle("open");
      mb.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // ---- kopírování ----
  function copy(text, el) {
    var done = function () {
      var t = el.textContent;
      el.textContent = "Zkopírováno ✓";
      setTimeout(function () { el.textContent = t; }, 1600);
    };
    var legacy = function () {
      var ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px";
      document.body.appendChild(ta);
      ta.focus(); ta.select(); ta.setSelectionRange(0, text.length);
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) {}
      document.body.removeChild(ta);
      if (ok) done(); else prompt("Zkopírujte:", text);
    };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, legacy);
    else legacy();
  }
  document.addEventListener("click", function (ev) {
    var el = ev.target.closest("[data-copy],[data-copy-from]");
    if (!el) return;
    ev.preventDefault();
    var src = el.dataset.copy ? null : $(el.dataset.copyFrom);
    var lis = src ? src.querySelectorAll("li") : [];
    var text = el.dataset.copy || (lis.length
      ? Array.prototype.map.call(lis, function (li) { return li.textContent.replace(/\s+/g, " ").trim(); }).join("\n")
      : ((src || {}).textContent || "").replace(/\s+/g, " ").trim());
    copy(text, el);
  });

  // ---- „zobrazit další“ v epochách ----
  $$(".more-btn[data-more]").forEach(function (b) {
    b.addEventListener("click", function () {
      var y = b.closest(".eyear");
      y.classList.add("show-all");
      b.hidden = true;
    });
  });

  // ---- načíst další příběhy ----
  var ms = $("[data-more-stories]");
  if (ms) ms.addEventListener("click", function () { $("[data-stories]").classList.add("all"); ms.parentNode.hidden = true; });

  // ---- skok na záznam (#id) ----
  function openTarget() {
    if (!location.hash || location.hash.length < 2) return;
    var el;
    try { el = document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (e) { return; }
    if (!el) return;
    var y = el.closest(".eyear");
    if (y) { y.classList.add("show-all"); var b = $(".more-btn", y); if (b) b.hidden = true; }
    if (el.tagName === "DETAILS") el.open = true;
    var d = $("details", el);
    if (el.tagName !== "DETAILS" && d) d.open = true;
    $$(".hit").forEach(function (x) { x.classList.remove("hit"); });
    el.classList.add("hit");
    setTimeout(function () { el.scrollIntoView({ block: "center" }); }, 30);
  }
  window.addEventListener("hashchange", openTarget);

  // ---- filtrování ----
  var box = $("[data-filter]");
  var ctl = $("[data-filter-controls]");
  if (box && ctl) {
    var items = $$(".fi", box);
    var q = $("#q", ctl);
    var chips = $$(".chip[data-group]", ctl);
    var all = $(".chip[data-all]", ctl);
    var only = $(".chip[data-only]", ctl);
    var count = $("[data-count]");
    var empty = $("[data-empty]", box);
    var range = null; // [od, do]
    var typeSel = "";
    var timer;

    var pressed = function (group) {
      return chips.filter(function (b) { return b.dataset.group === group && b.getAttribute("aria-pressed") === "true"; })
        .map(function (b) { return b.dataset.key; });
    };

    var apply = function () {
      var lines = pressed("l"), ver = pressed("v");
      var needle = q ? q.value.trim().toLowerCase() : "";
      var onlyOk = only && only.getAttribute("aria-pressed") === "true";
      var active = !!(needle || lines.length || ver.length || onlyOk || range || typeSel);
      if (all) all.setAttribute("aria-pressed", lines.length ? "false" : "true");
      box.classList.toggle("filtering", active);
      var shown = 0;
      items.forEach(function (it) {
        var d = it.dataset;
        var v = d.v === "otevrene" || d.v === "pametnik" ? "neovereno" : d.v;
        var y = +d.y;
        var ok = (!lines.length || lines.indexOf(d.l) !== -1) &&
          (!ver.length || ver.indexOf(v) !== -1) &&
          (!onlyOk || d.v === "overeno") &&
          (!range || (y >= range[0] && y <= range[1])) &&
          (!typeSel || d.type === typeSel) &&
          (!needle || (d.s || it._s || (it._s = it.textContent.toLowerCase())).indexOf(needle) !== -1);
        it.hidden = !ok;
        if (ok) shown++;
      });
      $$(".fy", box).forEach(function (sec) {
        sec.hidden = !$(".fi:not([hidden])", sec);
      });
      $$(".oyear--ban:not(.fy)", box).forEach(function (sec) { sec.hidden = active; });
      $$(".chap", box).forEach(function (sec) { sec.hidden = active; });
      if (box.dataset.people !== undefined) {
        $$(".pgroup", box).forEach(function (h) {
          var n = h.nextElementSibling, any = false;
          while (n && !n.classList.contains("pgroup")) { if (!n.hidden) any = true; n = n.nextElementSibling; }
          h.hidden = !any;
        });
      }
      if (empty) empty.hidden = shown !== 0;
      if (count) count.innerHTML = shown === items.length
        ? "Zobrazeno všech <strong>" + shown + "</strong>"
        : "Nalezeno <strong>" + shown + "</strong> z " + items.length;
      if (window.__mapFilter) window.__mapFilter();
    };

    if (q) {
      q.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(apply, 150); });
      if (params.get("q")) q.value = params.get("q");
    }
    chips.forEach(function (b) {
      b.addEventListener("click", function () {
        var on = b.getAttribute("aria-pressed") === "true";
        if (b.dataset.group === "l") chips.forEach(function (o) { if (o.dataset.group === "l") o.setAttribute("aria-pressed", "false"); });
        b.setAttribute("aria-pressed", on ? "false" : "true");
        apply();
      });
    });
    if (all) all.addEventListener("click", function () {
      chips.forEach(function (o) { if (o.dataset.group === "l") o.setAttribute("aria-pressed", "false"); });
      apply();
    });
    if (only) only.addEventListener("click", function () {
      only.setAttribute("aria-pressed", only.getAttribute("aria-pressed") === "true" ? "false" : "true");
      apply();
    });
    $$("[data-reset]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (q) q.value = "";
        chips.forEach(function (o) { o.setAttribute("aria-pressed", "false"); });
        if (only) only.setAttribute("aria-pressed", "false");
        setRange(null);
        apply();
      });
    });

    // typy míst na mapě
    var tbtns = $$(".chip[data-type]");
    tbtns.forEach(function (b) {
      b.addEventListener("click", function () {
        typeSel = b.dataset.type;
        tbtns.forEach(function (o) { o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
        apply();
      });
    });
    window.__setYearMax = function (y) { range = y ? [0, y] : null; apply(); };

    // výběr období v přehledu osy
    var rbox = $("[data-range]");
    var rnote = $("[data-range-note]"), rreset = $("[data-range-reset]");
    var rnoteTxt = rnote ? rnote.textContent : "";
    function setRange(r) {
      range = r;
      if (!rbox) return;
      $$("[data-y]", rbox).forEach(function (s) {
        var y = +s.dataset.y;
        s.className = r && y >= r[0] && y <= r[1] ? "on" : "g";
      });
      if (rnote) rnote.innerHTML = r ? "<strong>Zeleně</strong> vybrané období " + r[0] + (r[1] !== r[0] ? " – " + r[1] : "") + " · šrafovaně zákaz skautingu" : rnoteTxt;
      if (rreset) rreset.hidden = !r;
    }
    if (rbox) {
      var start = null, dragged = false;
      var yearAt = function (ev) {
        var spans = $$("[data-y]", rbox), rect = rbox.getBoundingClientRect();
        var i = Math.floor((ev.clientX - rect.left) / rect.width * spans.length);
        i = Math.max(0, Math.min(spans.length - 1, i));
        return +spans[i].dataset.y;
      };
      var jump = function (y) {
        var secs = $$(".oyear.fy", box).filter(function (s) { return !s.hidden; });
        var t = secs.filter(function (s) { return +s.id.slice(1) >= y; })[0] || secs[secs.length - 1];
        if (t) t.scrollIntoView({ block: "start", behavior: "smooth" });
      };
      rbox.addEventListener("pointerdown", function (ev) { start = yearAt(ev); dragged = false; ev.preventDefault(); });
      rbox.addEventListener("pointermove", function (ev) {
        if (start === null) return;
        var y = yearAt(ev);
        if (y !== start) dragged = true;
        if (dragged) setRange([Math.min(start, y), Math.max(start, y)]);
      });
      document.addEventListener("pointerup", function (ev) {
        if (start === null) return;
        var y0 = start; start = null;
        if (!dragged) {
          if (range && (y0 < range[0] || y0 > range[1])) { setRange(null); apply(); }
          jump(y0);
          return;
        }
        apply();
        var first = $(".fi:not([hidden])", box);
        if (first) first.closest(".fy").scrollIntoView({ block: "start", behavior: "smooth" });
      });
      // lišta roků (sticky): klik skočí na rok, aktuální rok svítí
      var rail = $("[data-yrail]");
      if (rail) {
        rail.addEventListener("click", function (ev) {
          var t = ev.target.closest("[data-y]");
          if (!t) return;
          ev.preventDefault();
          var y = +t.dataset.y;
          if (range && (y < range[0] || y > range[1])) { setRange(null); apply(); }
          jump(y);
        });
        var setPad = function () {
          var h = $(".sh") ? $(".sh").offsetHeight : 0;
          rail.style.top = h + "px";
          document.documentElement.style.scrollPaddingTop = (h + rail.offsetHeight + 8) + "px";
        };
        setPad(); window.addEventListener("resize", setPad);
        var lastCur = null, ticking = false;
        var markCur = function () {
          ticking = false;
          var lim = rail.getBoundingClientRect().bottom + 12, cur = null;
          var secs = $$(".oyear.fy", box);
          for (var i = 0; i < secs.length; i++) {
            if (secs[i].hidden) continue;
            if (secs[i].getBoundingClientRect().top <= lim) cur = secs[i].id.slice(1); else break;
          }
          if (cur === lastCur) return;
          if (lastCur) { var o = $('[data-y="' + lastCur + '"]', rail); if (o) o.classList.remove("cur"); }
          if (cur) { var n = $('[data-y="' + cur + '"]', rail); if (n) n.classList.add("cur"); }
          lastCur = cur;
        };
        window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(markCur); } }, { passive: true });
      }
      if (rreset) rreset.addEventListener("click", function () { setRange(null); apply(); });
    }

    // řazení osobností
    var list = $("[data-list]", box);
    $$(".chip[data-sort]", ctl).forEach(function (b) {
      b.addEventListener("click", function () {
        $$(".chip[data-sort]", ctl).forEach(function (o) { o.setAttribute("aria-pressed", o === b ? "true" : "false"); });
        var mode = b.dataset.sort;
        var heads = $$(".pgroup", list);
        if (mode === "doba") {
          if (list._orig) { list.innerHTML = ""; list._orig.forEach(function (n) { list.appendChild(n); }); }
        } else {
          if (!list._orig) list._orig = Array.prototype.slice.call(list.children);
          var rows = $$(".prow", list);
          rows.sort(function (a, c) {
            return mode === "abc" ? a.dataset.name.localeCompare(c.dataset.name, "cs") : (+c.dataset.n - +a.dataset.n);
          });
          heads.forEach(function (h) { h.remove(); });
          rows.forEach(function (r) { list.appendChild(r); });
        }
        apply();
      });
    });

    if (q && q.value) apply(); else if (count) apply();
  }

  // ---- formuláře, které ještě nemají Apps Script ----
  $$("form[data-wip]").forEach(function (f) {
    f.addEventListener("submit", function (ev) {
      if (f.action.indexOf("APPS_SCRIPT_ID") === -1 && f.action.indexOf("%5BAPPS_SCRIPT_ID%5D") === -1) return;
      ev.preventDefault();
      var lines = [];
      $$("input,textarea,select", f).forEach(function (el) {
        if (!el.name || el.name === "web" || el.name === "souhlas") return;
        if ((el.type === "radio" || el.type === "checkbox") && !el.checked) return;
        if (!el.value) return;
        var lab = el.closest("label");
        var name = lab ? lab.childNodes[0].textContent.trim() : el.name;
        lines.push(name + ": " + el.value);
      });
      var mail = "lukas.koula@skaut.cz";
      var href = "mailto:" + mail + "?subject=" + encodeURIComponent("Ve jménu lilie – zpráva z webu") + "&body=" + encodeURIComponent(lines.join("\n"));
      var msg = $("[data-msg]", f);
      msg.hidden = false;
      msg.innerHTML = "Formulář ještě nezvládá odesílat – zprovozňujeme ho. Vaši zprávu jsme připravili do e-mailu: <a href=\"" + href + "\">otevřít e-mail s vyplněným textem</a>.";
      msg.scrollIntoView({ block: "center", behavior: "smooth" });
    });
  });

  // ---- doplnit: odkud uživatel přišel ----
  var ref = $("[data-ref]");
  if (ref) {
    var z = params.get("z"), o = params.get("o"), ep = params.get("ep");
    var t = $("[data-ref-t]"), hid = $("input[name=zaznam]");
    if (z && /^e[\d-]+$/.test(z)) {
      var p = z.slice(1).split("-");
      var d = p.length >= 3 ? +p[2] + ". " + +p[1] + ". " + p[0] : p.join("/");
      t.innerHTML = "záznam z " + d + " – <a href=\"" + pg("osa") + "#" + z + "\">zobrazit na časové ose</a>";
      hid.value = z; ref.hidden = false;
    } else if (o && /^[a-z0-9-]+$/.test(o)) {
      t.innerHTML = "medailon osobnosti – <a href=\"" + pg("osobnost-" + o) + "\">zobrazit</a>";
      hid.value = "osobnost:" + o; ref.hidden = false;
      var r2 = $("input[name=typ][value=vzpominka]"); if (r2) r2.checked = true;
    } else if (ep && /^\d$/.test(ep)) {
      t.textContent = "doplnění k epoše č. " + ep;
      hid.value = "epocha:" + ep; ref.hidden = false;
      var r3 = $("input[name=typ][value=udalost]"); if (r3) r3.checked = true;
    } else if (params.get("typ") === "pribeh") {
      t.textContent = "článek nebo tip na příběh";
      hid.value = "pribeh"; ref.hidden = false;
      var r4 = $("input[name=typ][value=pribeh]"); if (r4) r4.checked = true;
    }
  }

  openTarget();
})();

document.querySelectorAll('[data-os-tog]').forEach(b => {
  const box = document.getElementById(b.getAttribute('aria-controls'));
  b.addEventListener('click', () => {
    const o = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', o); box.classList.toggle('open', o);
  });
});

document.querySelectorAll('.ziso__tog').forEach(b => {
  const box = document.getElementById(b.getAttribute('aria-controls'));
  b.addEventListener('click', () => {
    const o = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', o); box.hidden = !o;
  });
});

/* Odkaz na stránku webu – v podsložce memoriaeloci.cz bez .html (data-base na <html>) */
function pg(n) {
  var b = document.documentElement.getAttribute("data-base");
  return b ? b + n + "/" : n + ".html";
}

/* Lišta Memoriae Loci: přepínač projektů zavřít kliknutím mimo nebo Escapem */
(function () {
  var dd = document.querySelector(".mlbar__dd");
  if (!dd) return;
  document.addEventListener("click", function (e) { if (dd.open && !dd.contains(e.target)) dd.open = false; });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && dd.open) { dd.open = false; dd.querySelector("summary").focus(); } });
})();

/* Šipka nahoru na dlouhé stránce (časová osa) */
(function () {
  var b = document.querySelector(".totop");
  if (!b) return;
  b.hidden = false;
  var on = false;
  function upd() {
    var v = window.scrollY > 900;
    if (v !== on) { on = v; b.classList.toggle("is-on", v); b.tabIndex = v ? 0 : -1; b.setAttribute("aria-hidden", v ? "false" : "true"); }
  }
  window.addEventListener("scroll", upd, { passive: true });
  upd();
  b.addEventListener("click", function (e) {
    e.preventDefault();
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
    var m = document.getElementById("obsah");
    if (m) { m.setAttribute("tabindex", "-1"); m.focus({ preventScroll: true }); }
    if (history.replaceState) history.replaceState(null, "", location.pathname + location.search);
  });
})();
