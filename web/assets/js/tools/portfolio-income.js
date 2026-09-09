/* InvestIQs portfolio income calculator — DOM binding. Depends on window.IQ (calc-core.js). */
(function () {
  "use strict";
  var root = document.getElementById("iq-pi");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var defaultCurrency = root.getAttribute("data-currency") || "USD";
  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var lblAdd = root.getAttribute("data-lbl-add") || "Add row";
  var lblRemove = root.getAttribute("data-lbl-remove") || "Remove";
  var storeKey = "iq-portfolio-income";

  var fxRates = { USD: 1 };
  var fxEl = document.getElementById("iq-fx");
  if (fxEl) { try { fxRates = JSON.parse(fxEl.textContent).rates || fxRates; } catch (e) {} }

  var tickerData = {};
  var tickersEl = document.getElementById("iq-tickers");
  if (tickersEl) { try { tickerData = JSON.parse(tickersEl.textContent).tickers || {}; } catch (e) {} }

  /* 티커 데이터가 없으면 목록도 비운다. 예전에는 하드코딩된 이름 7개로
     폴백해서, 수익률·비용이 전부 0 인 채로 화면이 멀쩡하게 채워졌다 —
     데이터 로드 실패가 "배당수익률 0%" 라는 답처럼 보였다. (2026-09-02) */
  var TICKER_LIST = Object.keys(tickerData);
  var hasTickerData = TICKER_LIST.length > 0;

  var $ = function (id) { return document.getElementById(id); };
  var elRowsContainer = $("iq-pi-rows");
  var elResult = $("iq-pi-result");
  var elCurrency = $("iq-pi-currency");
  var elTbody = $("iq-pi-tbody");

  var DEFAULTS = [
    { ticker: "SCHD", amountUsd: 10000 },
    { ticker: "JEPI", amountUsd: 5000 },
    { ticker: "VYM",  amountUsd: 5000 }
  ];

  function buildTickerOptions(selected) {
    return TICKER_LIST.map(function (t) {
      return '<option value="' + t + '"' + (t === selected ? ' selected' : '') + '>' + t + '</option>';
    }).join("");
  }

  function buildRow(ticker, amountUsd, yieldPct) {
    var div = document.createElement("div");
    div.className = "iq-tool__grid iq-pi-row";
    div.style.cssText = "align-items:center;gap:0.5rem;margin-bottom:0.5rem";
    div.innerHTML =
      '<div class="iq-field" style="flex:1">' +
        '<label>' + (root.getAttribute("data-lbl-ticker") || "Ticker") + '</label>' +
        '<select class="pi-ticker">' + buildTickerOptions(ticker || TICKER_LIST[0]) + '</select>' +
      '</div>' +
      '<div class="iq-field" style="flex:2">' +
        '<label>' + (root.getAttribute("data-lbl-amount") || "Amount (USD)") + '</label>' +
        '<input type="number" class="pi-amount" min="0" step="1000" value="' + (amountUsd || 0) + '">' +
      '</div>' +
      /* 배당률은 행마다 사용자가 넣는다 — 예전에는 Yahoo 에서 긁은 값을 썼다. */
      '<div class="iq-field" style="flex:1">' +
        '<label>' + (root.getAttribute("data-lbl-yield") || "Yield (%/yr)") + '</label>' +
        '<input type="number" class="pi-yield" min="0" max="30" step="0.01" placeholder="0.00" value="' +
          (yieldPct === undefined || yieldPct === null || yieldPct === "" ? "" : yieldPct) + '">' +
      '</div>' +
      '<div class="iq-field" style="flex:0 0 auto;padding-top:1.4rem">' +
        '<button type="button" class="iq-btn iq-btn--ghost pi-remove" style="padding:0.3rem 0.7rem">' + lblRemove + '</button>' +
      '</div>';
    div.querySelector(".pi-remove").addEventListener("click", function () {
      if (elRowsContainer.querySelectorAll(".iq-pi-row").length > 1) {
        div.remove();
        renderIfVisible();
      }
    });
    div.querySelector(".pi-ticker").addEventListener("change", renderIfVisible);
    div.querySelector(".pi-amount").addEventListener("input", renderIfVisible);
    div.querySelector(".pi-yield").addEventListener("input", renderIfVisible);
    return div;
  }

  function addRow(ticker, amountUsd, yieldPct) {
    elRowsContainer.appendChild(buildRow(ticker, amountUsd, yieldPct));
  }

  function getPositions() {
    var rows = elRowsContainer.querySelectorAll(".iq-pi-row");
    var positions = [];
    rows.forEach(function (row) {
      var yEl = row.querySelector(".pi-yield");
      positions.push({
        ticker: row.querySelector(".pi-ticker").value || "",
        amountUsd: IQ.num(row.querySelector(".pi-amount").value, 0),
        yieldPct: yEl && yEl.value !== "" ? IQ.num(yEl.value, 0) : null
      });
    });
    return positions;
  }

  function currentState() {
    return { rows: getPositions(), c: elCurrency.value };
  }

  function renderIfVisible() {
    if (!elResult.hidden) render();
  }

  function render() {
    /* 데이터가 없으면 숫자를 지어내지 않는다. */
    if (!hasTickerData) { elResult.hidden = true; return; }
    var s = currentState();
    /* 금액이 있는 행은 배당률이 있어야 계산한다. 빈칸을 0 으로 밀면
       가중 배당률이 실제보다 낮게 나오는데, 그게 답처럼 보인다. */
    var incomplete = s.rows.some(function (r) {
      return r.amountUsd > 0 && !(r.yieldPct > 0);
    });
    if (incomplete || !s.rows.some(function (r) { return r.amountUsd > 0; })) {
      elResult.hidden = true;
      return;
    }
    var cur = IQ.safeCurrency(s.c || "USD", fxRates);
    /* 보수는 발행사 공시값, 배당률은 입력값을 티커별로 모아 넘긴다.
       ponytail: 같은 티커를 두 행에 넣으면 뒤 행의 배당률이 이긴다.
       행별 배당률이 필요해지면 calc-core 가 positions 를 직접 받게 바꾼다. */
    var td = {};
    s.rows.forEach(function (r) {
      if (!r.ticker) return;
      td[r.ticker] = {
        yield_pct: r.yieldPct || 0,
        expense_ratio_pct: (tickerData[r.ticker] || {}).expense_ratio_pct || 0
      };
    });
    var result = IQ.portfolioIncome({ positions: s.rows, tickerData: td });
    var fmt = function (usd) { return IQ.formatMoney(IQ.convert(usd, cur, fxRates), cur); };
    var fmtPct = function (p) { return (isFinite(p) ? p.toFixed(2) : "0.00") + "%"; };

    $("iq-pi-total-invested").textContent = fmt(result.totalAmountUsd);
    $("iq-pi-annual-div").textContent = fmt(result.totalAnnualDivUsd);
    $("iq-pi-monthly-div").textContent = fmt(result.monthlyDivUsd);
    $("iq-pi-blended-yield").textContent = fmtPct(result.blendedYieldPct);
    $("iq-pi-blended-expense").textContent = fmtPct(result.blendedExpensePct);

    elTbody.innerHTML = "";
    result.rows.forEach(function (row) {
      var tr = document.createElement("tr");
      tr.innerHTML =
        "<td>" + row.ticker + "</td>" +
        "<td>" + fmt(row.amountUsd) + "</td>" +
        "<td>" + fmtPct(row.weightPct) + "</td>" +
        "<td>" + fmt(row.annualDivUsd) + "</td>" +
        "<td>" + fmtPct(row.yieldPct) + "</td>";
      elTbody.appendChild(tr);
    });

    elResult.hidden = false;
    IQ.save(storeKey, { rows: s.rows, c: s.c });
  }

  function applyState(s) {
    if (!s) return;
    if (s.rows && Array.isArray(s.rows) && s.rows.length) {
      elRowsContainer.innerHTML = "";
      s.rows.forEach(function (r) { addRow(r.ticker, r.amountUsd, r.yieldPct); });
    }
    if (s.c) elCurrency.value = s.c;
  }

  if (!hasTickerData) {
    var errEl = $("iq-pi-dataerr");
    if (errEl) {
      errEl.textContent =
        "티커 데이터를 불러오지 못해 계산할 수 없습니다. 잠시 후 새로고침해 주세요. " +
        "문제가 계속되면 문의 페이지로 알려 주세요.";
      errEl.hidden = false;
    }
    ["iq-pi-add", "iq-pi-calc", "iq-pi-share"].forEach(function (id) {
      var b = $(id);
      if (b) { b.disabled = true; b.setAttribute("aria-disabled", "true"); }
    });
    elResult.hidden = true;
    return;   /* 기본 행도 만들지 않는다 — 빈 껍데기가 정상처럼 보이면 안 된다 */
  }

  /* init default rows */
  DEFAULTS.forEach(function (d) { addRow(d.ticker, d.amountUsd); });

  /* restore */
  var urlParams = IQ.readParams();
  if (urlParams.rows) {
    try {
      /* IQ.readParams 가 이미 디코딩한 값이다. 여기서 또 디코딩하면
         라벨에 %가 들어간 순간 URIError 가 나고, 아래 빈 catch 가 그걸
         삼켜서 공유한 포트폴리오 대신 기본값이 보였다. (2026-09-02) */
      var parsed = JSON.parse(urlParams.rows);
      if (parsed && parsed.length) {
        elRowsContainer.innerHTML = "";
        parsed.forEach(function (r) { addRow(r.ticker, r.amountUsd, r.yieldPct); });
      }
    } catch (e) {}
    if (urlParams.c) elCurrency.value = urlParams.c;
  } else {
    applyState(IQ.load(storeKey));
  }
  IQ.initCurrency(elCurrency, Object.keys(urlParams).length ? urlParams : IQ.load(storeKey), defaultCurrency);

  $("iq-pi-add").addEventListener("click", function () { addRow(TICKER_LIST[0] || "", 0); });
  $("iq-pi-calc").addEventListener("click", render);
  $("iq-pi-reset").addEventListener("click", function () {
    elRowsContainer.innerHTML = "";
    DEFAULTS.forEach(function (d) { addRow(d.ticker, d.amountUsd); });
    elCurrency.value = defaultCurrency;
    render();
  });
  $("iq-pi-share").addEventListener("click", function () {
    var s = currentState();
    IQ.copyShare({ rows: JSON.stringify(s.rows), c: s.c }, copiedMsg);
  });
  elCurrency.addEventListener("change", function () {
    if (!elResult.hidden) render();
  });

  render();
})();
