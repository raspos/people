/* 숫자로 보는 — 검색·필터·더보기 · 원본 확대 · 공유 */
(function () {
  "use strict";

  /* ---------- 알림 ---------- */
  var toast = document.createElement("div");
  toast.className = "toast";
  toast.setAttribute("role", "status");
  document.body.appendChild(toast);
  var toastTimer;
  function say(msg) {
    toast.textContent = msg;
    toast.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove("on"); }, 1800);
  }

  /* ---------- 검색 · 카테고리 · 아카이브 · 정렬 · 더보기 ---------- */
  var grid = document.getElementById("grid");
  if (grid) {
    var tools = document.querySelector(".tools");
    var PAGE = parseInt(tools.getAttribute("data-page"), 10) || 12;
    var input = document.getElementById("q");
    var ymSel = document.getElementById("ym");
    var sortSel = document.getElementById("sort");
    var chips = Array.prototype.slice.call(document.querySelectorAll(".chip"));
    var moreBtn = document.getElementById("more");
    var countEl = document.getElementById("count");
    var emptyEl = document.getElementById("empty");
    var cards = Array.prototype.slice.call(grid.querySelectorAll(".card"));
    var total = cards.length;
    var state = { q: "", cat: "", ym: "", sort: "new", limit: PAGE };
    var norm = function (s) { return (s || "").toLowerCase().replace(/\s+/g, ""); };
    cards.forEach(function (c) { c._s = norm(c.getAttribute("data-search")); c._n = +c.getAttribute("data-n"); });

    var render = function (keepUrl) {
      var q = norm(state.q);
      var hits = cards.filter(function (c) {
        return (!q || c._s.indexOf(q) !== -1) &&
          (!state.cat || c.getAttribute("data-cat") === state.cat) &&
          (!state.ym || c.getAttribute("data-ym") === state.ym);
      });
      var dir = state.sort === "old" ? -1 : 1;
      var ordered = cards.slice().sort(function (a, b) { return dir * (a._n - b._n); });
      ordered.forEach(function (c) { grid.appendChild(c); });
      if (dir === -1) hits.reverse();
      var show = hits.slice(0, state.limit);
      cards.forEach(function (c) { c.hidden = show.indexOf(c) === -1; });
      var filtered = q || state.cat || state.ym;
      countEl.textContent = filtered ? hits.length + "명 / 전체 " + total + "명" : total + "명";
      emptyEl.classList.toggle("on", hits.length === 0);
      var rest = hits.length - show.length;
      moreBtn.hidden = rest <= 0;
      moreBtn.textContent = "더보기 (" + show.length + " / " + hits.length + ")";
      chips.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-cat") === state.cat)); });
      if (!keepUrl) {
        var url = new URL(location.href);
        [["q", state.q.trim()], ["cat", state.cat], ["ym", state.ym], ["sort", state.sort === "old" ? "old" : ""]].forEach(function (kv) {
          if (kv[1]) url.searchParams.set(kv[0], kv[1]); else url.searchParams.delete(kv[0]);
        });
        history.replaceState(null, "", url);
      }
    };
    var reset = function () { state.limit = PAGE; render(); };

    var params = new URLSearchParams(location.search);
    state.q = params.get("q") || "";
    state.cat = params.get("cat") || "";
    state.ym = params.get("ym") || "";
    state.sort = params.get("sort") === "old" ? "old" : "new";
    if (!chips.some(function (b) { return b.getAttribute("data-cat") === state.cat && !b.disabled; })) state.cat = "";
    if (!Array.prototype.some.call(ymSel.options, function (o) { return o.value === state.ym; })) state.ym = "";
    input.value = state.q; ymSel.value = state.ym; sortSel.value = state.sort;

    input.addEventListener("input", function () { state.q = input.value; reset(); });
    ymSel.addEventListener("change", function () { state.ym = ymSel.value; reset(); });
    sortSel.addEventListener("change", function () { state.sort = sortSel.value; reset(); });
    chips.forEach(function (b) {
      b.addEventListener("click", function () { state.cat = b.getAttribute("data-cat"); reset(); });
    });
    moreBtn.addEventListener("click", function () { state.limit += PAGE; render(true); });
    render(true);
  }

  /* ---------- 원본 확대 ---------- */
  var box = document.createElement("dialog");
  box.className = "lightbox";
  box.setAttribute("aria-label", "인포그래픽 원본");
  box.innerHTML =
    '<div class="frame"><img alt="" width="1080" height="1080">' +
    '<div class="bar"><a class="btn" data-save download>이미지 저장</a>' +
    '<a class="btn" data-orig target="_blank" rel="noopener">원본 파일</a>' +
    '<button class="btn" type="button" data-close>닫기</button></div></div>';
  document.body.appendChild(box);
  var boxImg = box.querySelector("img");
  var boxOrig = box.querySelector("[data-orig]");
  var boxSave = box.querySelector("[data-save]");
  function openBox(src, alt, name) {
    boxImg.src = src;
    boxImg.alt = alt || "";
    boxOrig.href = src;
    boxSave.href = src;
    boxSave.setAttribute("download", name || "");
    if (box.showModal) box.showModal(); else window.open(src, "_blank");
  }
  box.addEventListener("click", function (e) {
    if (e.target === box || e.target.classList.contains("frame") || e.target.hasAttribute("data-close")) box.close();
  });
  document.addEventListener("click", function (e) {
    var shot = e.target.closest("[data-zoom]");
    if (!shot) return;
    e.preventDefault();
    openBox(shot.getAttribute("data-zoom"), shot.getAttribute("data-alt"), shot.getAttribute("data-save"));
  });

  /* ---------- 공유 ---------- */
  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () { return legacyCopy(text); });
    }
    return legacyCopy(text);
  }
  function legacyCopy(text) {
    return new Promise(function (ok, fail) {
      var t = document.createElement("textarea");
      t.value = text;
      t.setAttribute("readonly", "");
      t.style.position = "fixed";
      t.style.opacity = "0";
      document.body.appendChild(t);
      t.select();
      try { document.execCommand("copy") ? ok() : fail(); } catch (err) { fail(err); }
      document.body.removeChild(t);
    });
  }
  // 기기 공유 기능이 없으면 '공유' 버튼은 숨긴다
  if (!navigator.share) {
    document.querySelectorAll('[data-share="native"]').forEach(function (b) { b.hidden = true; });
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-share]");
    if (!b) return;
    var group = b.closest("[data-url]");
    var url = group.getAttribute("data-url");
    var title = group.getAttribute("data-title");
    var kind = b.getAttribute("data-share");
    if (kind === "native") {
      navigator.share({ title: title, url: url }).catch(function () {});
    } else if (kind === "x") {
      window.open("https://twitter.com/intent/tweet?text=" + encodeURIComponent(title) + "&url=" + encodeURIComponent(url), "_blank", "noopener,width=600,height=520");
    } else if (kind === "facebook") {
      window.open("https://www.facebook.com/sharer/sharer.php?u=" + encodeURIComponent(url), "_blank", "noopener,width=600,height=520");
    } else if (kind === "copy") {
      copy(url).then(function () {
        b.classList.add("done");
        say("링크를 복사했습니다");
        setTimeout(function () { b.classList.remove("done"); }, 1500);
      }, function () { say("복사하지 못했습니다. 주소창의 링크를 이용해 주세요"); });
    }
  });
})();
