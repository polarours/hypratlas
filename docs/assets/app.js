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
    var count2 = document.getElementById("mig-count");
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
      if (count2) count2.textContent = visible + " / " + cards2.length;
      var empty2 = document.getElementById("empty");
      if (empty2) empty2.hidden = visible !== 0;
      if (wrap) {
        Array.prototype.forEach.call(wrap.querySelectorAll("button.tag"), function (b) {
          b.classList.toggle("active", (b.dataset.cat || "") === activeCat);
        });
      }
    }
    if (q2) {
      q2.addEventListener("input", applyMig);
      q2.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && q2.value) { q2.value = ""; applyMig(); }
      });
    }
    if (wrap) {
      wrap.addEventListener("click", function (e) {
        var btn = e.target.closest("button.tag");
        if (!btn) return;
        var cat = btn.dataset.cat || "";
        activeCat = activeCat === cat ? "" : cat;
        applyMig();
      });
    }
    applyMig();
  }

  function markCopy(btn, state) {
    var old = btn.getAttribute("data-label") || "copy";
    btn.setAttribute("data-label", old);
    btn.textContent = state;
    btn.classList.toggle("copied", state === "copied");
    btn.classList.toggle("failed", state === "failed");
    btn.classList.toggle("selected", state === "selected");
    clearTimeout(btn._copyTimer);
    btn._copyTimer = setTimeout(function () {
      btn.textContent = old;
      btn.classList.remove("copied", "failed", "selected");
    }, 1600);
  }

  function selectCode(btn) {
    var code = btn.closest(".code-block");
    code = code ? code.querySelector("code") : null;
    if (!code || !window.getSelection) return;
    var range = document.createRange();
    range.selectNodeContents(code);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function fallbackCopy(text, btn) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, ta.value.length);
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    if (!ok) selectCode(btn);
    return ok;
  }

  function copyText(btn, text) {
    if (!text) { markCopy(btn, "failed"); return; }
    var fallback = function () { markCopy(btn, fallbackCopy(text, btn) ? "copied" : "selected"); };
    if (navigator.clipboard && window.isSecureContext) {
      try {
        navigator.clipboard.writeText(text).then(function () { markCopy(btn, "copied"); }, fallback);
      } catch (e) {
        fallback();
      }
    } else {
      fallback();
    }
  }

  Array.prototype.forEach.call(document.querySelectorAll("button.copy"), function (btn) {
    btn.addEventListener("click", function () {
      copyText(btn, btn.getAttribute("data-copy") || "");
    });
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      var search = document.getElementById("q");
      if (search) { e.preventDefault(); search.focus(); }
    }
  });
})();
