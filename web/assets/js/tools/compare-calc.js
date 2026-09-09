/* InvestIQs ticker compare calculator — DOM binding. Depends on window.IQ (calc-core.js). */
(function () {
  "use strict";
  var root = document.getElementById("iq-compare");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var tickerA = root.getAttribute("data-ticker-a") || "";
  var tickerB = root.getAttribute("data-ticker-b") || "";
  var feeA = IQ.num(root.getAttribute("data-fee-a"), 0);
  var feeB = IQ.num(root.getAttribute("data-fee-b"), 0);
  var defaultCurrency = root.getAttribute("data-currency") || "USD";
  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var storeKey = "iq-compare:" + tickerA + "-" + tickerB;

  var fxRates = { USD: 1 };
  var fxEl = document.getElementById("iq-fx");
  if (fxEl) { try { fxRates = JSON.parse(fxEl.textContent).rates || fxRates; } catch (e) {} }

  var $ = function (id) { return document.getElementById(id); };
  var elAmount = $("iq-cmp-amount");
  /* 배당률은 사용자가 넣는다 — Yahoo 유래 값을 싣던 자리다. */
  var elYieldA = $("iq-cmp-yield-a");
  var elYieldB = $("iq-cmp-yield-b");
  var elCurrency = $("iq-cmp-currency");
  var elResult = $("iq-cmp-result");

  /* 보수는 발행사 공시값(서버가 실어 보냄), 배당률은 입력값. */
  var feeMap = {};
  feeMap[tickerA] = feeA;
  feeMap[tickerB] = feeB;

  function tickerDataNow() {
    var d = {};
    d[tickerA] = { yield_pct: IQ.num(elYieldA.value, 0), expense_ratio_pct: IQ.num(feeMap[tickerA], 0) };
    d[tickerB] = { yield_pct: IQ.num(elYieldB.value, 0), expense_ratio_pct: IQ.num(feeMap[tickerB], 0) };
    return d;
  }

  /* 쌍마다 페이지를 따로 두면 본문이 51~62% 겹쳐 중복 콘텐츠가 된다.
     한 페이지에서 두 티커를 고르게 하고, 표와 결과를 다시 그린다. */
  var elA = $("iq-cmp-a");
  var elB = $("iq-cmp-b");
  var allData = {};
  var dataEl = $("iq-cmp-data");
  if (dataEl) { try { allData = JSON.parse(dataEl.textContent) || {}; } catch (e) {} }

  function cell(v, suffix) {
    return (v === undefined || v === null || v === "") ? "–" : v + (suffix || "");
  }

  function applyPair(a, b) {
    if (!allData[a] || !allData[b]) return;
    tickerA = a; tickerB = b;
    feeMap = {};
    feeMap[a] = allData[a].expense_ratio_pct;
    feeMap[b] = allData[b].expense_ratio_pct;
    storeKey = "iq-compare:" + a + "-" + b;

    ["th-a", "head-a"].forEach(function (id) { var e = $("iq-cmp-" + id); if (e) e.textContent = a; });
    ["th-b", "head-b"].forEach(function (id) { var e = $("iq-cmp-" + id); if (e) e.textContent = b; });

    var tbody = $("iq-cmp-tbody");
    if (tbody) {
      Array.prototype.forEach.call(tbody.querySelectorAll("[data-m]"), function (td) {
        var sym = td.getAttribute("data-side") === "a" ? a : b;
        var field = td.getAttribute("data-m");
        if (field === "issuer_url") {
          var url = allData[sym].issuer_url;
          td.innerHTML = url
            ? '<a href="' + url + '" rel="nofollow noopener" target="_blank">' + sym + "</a>"
            : "–";
          return;
        }
        var suffix = field === "risk_note" ? "" : "%";
        td.textContent = cell(allData[sym][field], suffix);
      });
    }
    /* 쌍별 해설도 서버가 다 그려두고 선택된 것만 보여준다. */
    var notes = document.getElementById("iq-cmp-notes");
    if (notes) {
      var key = a + "-" + b, rev = b + "-" + a;
      Array.prototype.forEach.call(notes.children, function (c) {
        var p = c.getAttribute("data-pair");
        c.hidden = (p !== key && p !== rev);
      });
    }
  }

  function currentState() {
    return {
      a: IQ.num(elAmount.value, 0),
      ya: IQ.num(elYieldA.value, 0),
      yb: IQ.num(elYieldB.value, 0),
      c: elCurrency.value,
      /* 비교 대상 종목. 이게 빠져 있어서 공유 URL 이 늘 기본 조합으로 열렸다. */
      ta: tickerA,
      tb: tickerB
    };
  }

  function render() {
    var s = currentState();
    /* 양쪽 배당률이 다 들어와야 비교가 성립한다. 빈칸을 0 으로 계산하면
       "이쪽이 배당이 많다" 는 틀린 결론이 화면에 뜬다. */
    if (!(s.ya > 0) || !(s.yb > 0)) {
      elResult.hidden = true;
      return;
    }
    var cur = IQ.safeCurrency(s.c || "USD", fxRates);
    var cmp = IQ.compareTickerIncome({
      amountUsd: s.a,
      tickerA: tickerA,
      tickerB: tickerB,
      tickerData: tickerDataNow()
    });
    var fmt = function (usd) { return IQ.formatMoney(IQ.convert(usd, cur, fxRates), cur); };

    $("iq-cmp-a-annual").textContent = fmt(cmp.a.annualDivUsd);
    $("iq-cmp-a-monthly").textContent = fmt(cmp.a.monthlyDivUsd);
    $("iq-cmp-b-annual").textContent = fmt(cmp.b.annualDivUsd);
    $("iq-cmp-b-monthly").textContent = fmt(cmp.b.monthlyDivUsd);

    elResult.hidden = false;
    IQ.save(storeKey, s);
  }

  function applyState(s) {
    if (!s) return;
    if (s.a !== undefined) elAmount.value = s.a;
    if (s.ya !== undefined) elYieldA.value = s.ya;
    if (s.yb !== undefined) elYieldB.value = s.yb;
    if (s.c) elCurrency.value = s.c;
    /* 공유 URL 로 들어온 종목을 select 와 표에 반영한다. */
    if (s.ta && s.tb && allData[s.ta] && allData[s.tb] && s.ta !== s.tb) {
      if (elA) elA.value = s.ta;
      if (elB) elB.value = s.tb;
      applyPair(s.ta, s.tb);
    }
  }

  /* restore: URL params win over localStorage */
  var urlParams = IQ.readParams();
  var restored = Object.keys(urlParams).length ? urlParams : IQ.load(storeKey);
  applyState(restored);
  IQ.initCurrency(elCurrency, restored, defaultCurrency);

  $("iq-cmp-calc").addEventListener("click", render);
  $("iq-cmp-reset").addEventListener("click", function () {
    elAmount.value = 10000;
    elYieldA.value = "";
    elYieldB.value = "";
    elCurrency.value = defaultCurrency;
    render();
  });
  $("iq-cmp-share").addEventListener("click", function () {
    IQ.copyShare(currentState(), copiedMsg);
  });
  elCurrency.addEventListener("change", function () {
    if (!elResult.hidden) render();
  });
  [elYieldA, elYieldB].forEach(function (el) {
    el.addEventListener("input", function () { if (!elResult.hidden) render(); });
  });
  if (elA && elB) {
    function onPair(ev) {
      /* 같은 티커끼리 비교는 의미가 없다. 예전에는 그냥 return 해서 select 는
         바뀐 채로, 표와 결과는 이전 조합인 상태가 됐다 — 화면이 서로 다른
         두 가지를 말했다. 방금 바꾼 쪽을 되돌려 표시와 상태를 맞춘다. */
      if (elA.value === elB.value) {
        var changed = ev && ev.target === elB ? elB : elA;
        changed.value = changed === elB ? tickerB : tickerA;
        return;
      }
      applyPair(elA.value, elB.value);
      render();
    }
    applyPair(elA.value, elB.value);
    elA.addEventListener("change", onPair);
    elB.addEventListener("change", onPair);
  }

  render();
})();
