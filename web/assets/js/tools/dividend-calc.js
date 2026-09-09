/* InvestIQs dividend calculator — DOM binding. Depends on window.IQ (calc-core.js). */
(function () {
  "use strict";
  var root = document.getElementById("iq-dividend");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var ticker = root.getAttribute("data-ticker") || "";

  /* 배당률은 사용자가 직접 넣는다. 예전에는 Yahoo 에서 긁은 값을 실어
     보냈는데 재배포가 막혀 있는 데이터였다. 기본값을 채워 두면 사용자가
     그 숫자를 우리 것으로 믿는다 — 빈칸으로 둔다. */

  /* 티커별로 페이지를 따로 두면 본문 74~80% 가 겹쳐 중복 콘텐츠가 된다.
     한 페이지에서 티커를 고르게 하고, 이름·보수·발행사 링크를 갈아끼운다. */
  var elTicker = document.getElementById("iq-ticker");
  var tickerMap = {};
  var mapEl = document.getElementById("iq-ticker-data");
  if (mapEl) { try { tickerMap = JSON.parse(mapEl.textContent) || {}; } catch (e) {} }

  function applyTicker(sym) {
    var t = tickerMap[sym];
    if (!t) return;
    ticker = sym;
    var meta = document.getElementById("iq-ticker-meta");
    if (meta) {
      var html = "<strong>" + sym + "</strong> · " + (t.name || "") +
        " · " + (meta.getAttribute("data-expense-label") || "Expense") + ": " + t.expense_ratio_pct + "%";
      /* 배당률을 어디서 보고 넣어야 하는지 알려준다 — 우리는 그 값을 갖고 있지 않다. */
      if (t.issuer_url) {
        html += ' · <a href="' + t.issuer_url + '" rel="nofollow noopener" target="_blank">' +
          (meta.getAttribute("data-source-label") || "Issuer page") + "</a>";
      }
      meta.innerHTML = html;
    }
    var note = document.getElementById("iq-ticker-note");
    if (note) {
      // 티커별 해설은 서버가 미리 다 그려두고 선택된 것만 보여준다.
      Array.prototype.forEach.call(note.children, function (c) {
        c.hidden = c.getAttribute("data-ticker") !== sym;
      });
    }
  }
  var defaultCurrency = root.getAttribute("data-currency") || "USD";
  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var storeKey = "iq-dividend:" + ticker;   // 티커를 바꾸면 갱신된다

  var fxRates = { USD: 1 };
  var fxEl = document.getElementById("iq-fx");
  if (fxEl) { try { fxRates = JSON.parse(fxEl.textContent).rates || fxRates; } catch (e) {} }

  var $ = function (id) { return document.getElementById(id); };
  var elPrincipal = $("iq-principal");
  var elYield = $("iq-yield");
  var elGrowth = $("iq-growth");
  var elPeriod = $("iq-period");
  var elReinvest = $("iq-reinvest");
  var elCurrency = $("iq-currency");
  var elResult = $("iq-result");

  function currentState() {
    return {
      p: IQ.num(elPrincipal.value, 0),
      yp: IQ.num(elYield.value, 0),
      g: IQ.num(elGrowth.value, 0),
      y: IQ.num(elPeriod.value, 1),
      r: elReinvest.checked ? 1 : 0,
      c: elCurrency.value,
      /* 선택한 티커. 이게 빠져 있어서 공유 URL 이 늘 페이지 기본 티커의
         배당률로 계산됐다 — 보낸 사람과 받는 사람이 다른 숫자를 봤다. */
      t: ticker
    };
  }

  function render() {
    var s = currentState();
    /* 배당률을 안 넣었으면 결과를 숨긴다. 0 으로 계산해 "연 배당 0원" 을
       띄우면 그게 답처럼 보인다. */
    if (elYield.value === "" || !(s.yp > 0)) {
      elResult.hidden = true;
      return;
    }
    var cur = IQ.safeCurrency(s.c || "USD", fxRates);
    var proj = IQ.projectDividends({
      principalUsd: s.p,
      yieldPct: s.yp,
      growthPct: s.g,
      years: s.y,
      reinvest: !!s.r
    });
    /* 계산에 실제로 쓰인 기간을 입력칸에 되쓴다 — 범위를 넘겨 입력해도
       화면 값과 계산 값이 어긋나지 않게 한다. (2026-09-02) */
    if (elPeriod && proj.years !== undefined) elPeriod.value = proj.years;
    var fmt = function (usd) { return IQ.formatMoney(IQ.convert(usd, cur, fxRates), cur); };

    $("iq-res-annual").textContent = fmt(proj.firstAnnualDivUsd);
    $("iq-res-monthly").textContent = fmt(proj.firstMonthlyDivUsd);
    $("iq-res-cumulative").textContent = fmt(proj.cumulativeDivUsd);
    $("iq-res-final").textContent = fmt(proj.finalBalanceUsd);

    var tbody = $("iq-tbody");
    tbody.innerHTML = "";
    proj.rows.forEach(function (row) {
      var tr = document.createElement("tr");
      tr.innerHTML =
        "<td>" + row.year + "</td>" +
        "<td>" + fmt(row.balanceUsd) + "</td>" +
        "<td>" + fmt(row.annualDivUsd) + "</td>";
      tbody.appendChild(tr);
    });

    elResult.hidden = false;
    IQ.save(storeKey, s);
  }

  function applyState(s) {
    if (!s) return;
    if (s.p !== undefined) elPrincipal.value = s.p;
    if (s.yp !== undefined) elYield.value = s.yp;
    if (s.g !== undefined) elGrowth.value = s.g;
    if (s.y !== undefined) elPeriod.value = s.y;
    if (s.r !== undefined) elReinvest.checked = !!Number(s.r);
    if (s.c) elCurrency.value = s.c;
    /* 공유 URL 로 들어온 티커를 select 와 해설에 반영한다. */
    if (s.t && tickerMap[s.t]) {
      if (elTicker) elTicker.value = s.t;
      applyTicker(s.t);
      storeKey = "iq-dividend:" + ticker;
    }
  }

  /* restore: URL params win over localStorage */
  var urlParams = IQ.readParams();
  var restored = Object.keys(urlParams).length ? urlParams : IQ.load(storeKey);
  applyState(restored);
  IQ.initCurrency(elCurrency, restored, defaultCurrency);

  $("iq-calc").addEventListener("click", render);
  $("iq-reset").addEventListener("click", function () {
    elPrincipal.value = 10000;
    elYield.value = "";
    elGrowth.value = 5;
    elPeriod.value = 10;
    elReinvest.checked = true;
    elCurrency.value = defaultCurrency;
    render();
  });
  $("iq-share").addEventListener("click", function () {
    IQ.copyShare(currentState(), copiedMsg);
  });
  elCurrency.addEventListener("change", function () {
    if (!elResult.hidden) render();
  });
  elYield.addEventListener("input", function () {
    if (!elResult.hidden) render();
  });
  if (elTicker) {
    /* applyState 가 이미 URL 의 티커를 반영했으면 select 값이 그것이다. */
    applyTicker(elTicker.value || ticker);
    elTicker.addEventListener("change", function () {
      applyTicker(elTicker.value);
      storeKey = "iq-dividend:" + ticker;
      render();
    });
  }

  render();
})();
