/* HyprAtlas interactions: language toggle, filters, copy buttons. */
(function () {
  "use strict";

  var root = document.documentElement;
  var stored = localStorage.getItem("hypratlas-lang");
  if (stored === "en" || stored === "zh") root.dataset.lang = stored;
  updateLangLabel();

  var toggle = document.getElementById("lang-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      root.dataset.lang = root.dataset.lang === "zh" ? "en" : "zh";
      localStorage.setItem("hypratlas-lang", root.dataset.lang);
      document.documentElement.lang = root.dataset.lang === "zh" ? "zh-Hans" : "en";
      updateLangLabel();
    });
  }

  function updateLangLabel() {
    if (!toggle) return;
    toggle.setAttribute("aria-label", root.dataset.lang === "zh" ? "Switch to English" : "切换到中文");
  }

  function normalize(s) {
    return (s || "").toLowerCase().trim();
  }

  function bindFilter(opts) {
    var q = document.getElementById("q");
    var cards = Array.prototype.slice.call(document.querySelectorAll(opts.cardSelector));
    if (!cards.length) return;
    var count = document.getElementById("count");
    var empty = document.getElementById("empty");
    var activeTag = "";
    var activeKind = "";
    var activeStatus = "";
    var activeFormat = "";

    function apply() {
      var term = normalize(q ? q.value : "");
      var visible = 0;
      cards.forEach(function (card) {
        var hay = normalize(card.dataset.search);
        var ok = true;
        if (term && hay.indexOf(term) === -1) ok = false;
        if (activeKind && card.dataset.kind !== activeKind) ok = false;
        if (activeStatus && card.dataset.status !== activeStatus) ok = false;
        if (activeFormat && card.dataset.format !== activeFormat) ok = false;
        if (activeTag && (card.dataset.tags || "").split(" ").indexOf(activeTag) === -1) ok = false;
        card.hidden = !ok;
        if (ok) visible++;
      });
      if (count) {
        count.textContent = visible + " / " + cards.length + " " + (root.dataset.lang === "zh" ? "条" : "entries");
      }
      if (empty) empty.hidden = visible !== 0;
    }

    if (q) q.addEventListener("input", apply);

    var kind = document.getElementById("kind");
    if (kind) kind.addEventListener("change", function () { activeKind = kind.value; apply(); });

    var status = document.getElementById("status");
    if (status) status.addEventListener("change", function () { activeStatus = status.value; apply(); });

    var tagWrap = document.getElementById(opts.tagWrap);
    if (tagWrap) {
      tagWrap.addEventListener("click", function (e) {
        var btn = e.target.closest("button.tag");
        if (!btn) return;
        var key = btn.dataset.tag || btn.dataset.cat || btn.dataset.format;
        if (!key) return;
        var isActive = btn.classList.contains("active");
        Array.prototype.forEach.call(tagWrap.querySelectorAll("button.tag"), function (b) {
          b.classList.remove("active");
        });
        if (!isActive) {
          btn.classList.add("active");
          activeTag = btn.dataset.tag || "";
          activeFormat = btn.dataset.format || "";
        } else {
          activeTag = "";
          activeFormat = "";
        }
        apply();
      });
    }

    apply();
  }

  if (document.getElementById("issue-grid")) {
    bindFilter({ cardSelector: ".item-card", tagWrap: "tag-filter" });
  }
  if (document.getElementById("config-grid")) {
    bindFilter({ cardSelector: ".config-card", tagWrap: "format-filter" });
  }
  if (document.getElementById("migration-list")) {
    var q2 = document.getElementById("q");
    var cards2 = Array.prototype.slice.call(document.querySelectorAll(".mig-card"));
    var wrap = document.getElementById("mig-filter");
    var activeCat = "";
    function applyMig() {
      var term = normalize(q2 ? q2.value : "");
      var visible = 0;
      cards2.forEach(function (card) {
        var ok = !term || normalize(card.dataset.search).indexOf(term) !== -1;
        if (activeCat && card.dataset.cat !== activeCat) ok = false;
        card.hidden = !ok;
        if (ok) visible++;
      });
      var empty2 = document.getElementById("empty");
      if (empty2) empty2.hidden = visible !== 0;
    }
    if (q2) q2.addEventListener("input", applyMig);
    if (wrap) {
      wrap.addEventListener("click", function (e) {
        var btn = e.target.closest("button.tag");
        if (!btn) return;
        var isActive = btn.classList.contains("active");
        Array.prototype.forEach.call(wrap.querySelectorAll("button.tag"), function (b) { b.classList.remove("active"); });
        if (!isActive) { btn.classList.add("active"); activeCat = btn.dataset.cat || ""; }
        else activeCat = "";
        applyMig();
      });
    }
  }

  Array.prototype.forEach.call(document.querySelectorAll("button.copy"), function (btn) {
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy") || "";
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          var old = btn.textContent;
          btn.textContent = "copied";
          setTimeout(function () { btn.textContent = old; }, 1200);
        });
      }
    });
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      var search = document.getElementById("q");
      if (search) { e.preventDefault(); search.focus(); }
    }
  });
})();
