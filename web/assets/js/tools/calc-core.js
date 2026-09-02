/* InvestIQs calculator core — framework-free shared helpers.
   Exposed on window.IQ for per-calculator scripts. */
(function () {
  "use strict";

  var IQ = {};

  /* ---- number helpers ---- */
  IQ.num = function (v, fallback) {
    var n = parseFloat(v);
    return isFinite(n) ? n : (fallback === undefined ? 0 : fallback);
  };

  IQ.clampNonNeg = function (n) {
    return n < 0 || !isFinite(n) ? 0 : n;
  };

  /* 연율(%) 입력. 금액과 달리 음수가 의미 있는 값이라 그대로 살린다.
     이전에는 clampNonNeg 를 써서 -5% 수익률·-2% 물가·-27% 배당성장이
     전부 조용히 0 이 됐다 — 입력칸에는 -27 이 남아 있는데 계산은 0 으로
     돌아, 하락·삭감 시나리오가 "아무 일도 없음"으로 표시됐다.
     -100% 이하는 (1+r)^(1/12) 가 NaN 이 되므로 그 직전에서 막는다. */
  var RATE_FLOOR = -99.99;
  IQ.rate = function (pct) {
    var n = IQ.num(pct, 0);
    if (!isFinite(n)) return 0;
    return n < RATE_FLOOR ? RATE_FLOOR : n;
  };

  /* 기간 입력을 허용 범위로 자르되, 자른 값을 돌려줘 호출자가 입력칸에
     되쓸 수 있게 한다. 예전에는 조용히 잘라서 200년을 넣어도 화면엔 200,
     계산은 100년이었다. */
  IQ.clampYears = function (v, max) {
    return Math.max(1, Math.min(max, Math.round(IQ.num(v, 1))));
  };

  /* 통화 select 의 초기값 결정.
     각 도구가 `if (!elCurrency.value) elCurrency.value = defaultCurrency;`
     를 썼는데, select 의 첫 option 이 USD 라 value 가 항상 "USD" 로 채워져
     있어 이 조건이 참이 되는 일이 없었다. 결과적으로 data-currency="KRW"
     인 한국어 페이지도 첫 방문에는 달러로 표시됐다.
     복원된 값(URL·localStorage)이 있으면 그것을, 없으면 기본 통화를 쓴다.
     restored 는 applyState 에 넘긴 객체(없으면 null). (2026-09-02) */
  IQ.initCurrency = function (el, restored, defaultCurrency) {
    if (!el) return;
    var v = restored && restored.c;
    el.value = v || defaultCurrency || "USD";
    /* 목록에 없는 통화가 들어오면 select 가 빈 값이 된다 — 기본값으로 되돌린다. */
    if (!el.value) el.value = defaultCurrency || "USD";
  };

  /* ---- currency ---- */
  IQ.convert = function (amountUsd, currency, rates) {
    var rate = (rates && rates[currency]) ? rates[currency] : 1;
    return amountUsd * rate;
  };

  /* 환율 데이터가 없는데 KRW 기호를 붙이면 달러 금액이 원화인 척 표시된다 —
     safeJS 누락으로 실제 일어났던 사고다. 데이터가 없으면 통화를 USD 로
     강등해서, 틀린 금액 대신 정확한 금액을 다른 통화로 보여준다. */
  IQ.safeCurrency = function (currency, rates) {
    if (currency === "USD") return "USD";
    return (rates && isFinite(rates[currency]) && rates[currency] > 0) ? currency : "USD";
  };

  /* 계산 범위를 넘겨 Infinity·NaN 이 되면 금액을 지어내지 않는다. 예전에는
     0 으로 바꿔서, 계산 실패가 "잔액 0원" 이라는 멀쩡한 답처럼 보였다.
     (2026-09-02) */
  IQ.OUT_OF_RANGE = "계산 범위 초과";
  IQ.formatMoney = function (amount, currency) {
    if (!isFinite(amount)) return IQ.OUT_OF_RANGE;
    var noDecimals = { JPY: 1, KRW: 1, VND: 1, IDR: 1 };
    var frac = noDecimals[currency] ? 0 : 2;
    try {
      return new Intl.NumberFormat(undefined, {
        style: "currency",
        currency: currency,
        maximumFractionDigits: frac,
        minimumFractionDigits: frac
      }).format(amount);
    } catch (e) {
      return amount.toFixed(frac) + " " + currency;
    }
  };

  /* ---- dividend projection (annual compounding) ----
     opts: { principalUsd, yieldPct, growthPct, years, reinvest }
     Returns { rows:[{year, balanceUsd, annualDivUsd}], finalBalanceUsd,
               firstAnnualDivUsd, firstMonthlyDivUsd, cumulativeDivUsd } */
  IQ.projectDividends = function (opts) {
    var principal = IQ.clampNonNeg(opts.principalUsd);
    var yld = IQ.clampNonNeg(opts.yieldPct) / 100;
    var growth = IQ.rate(opts.growthPct) / 100;
    var years = IQ.clampYears(opts.years, 60);
    var reinvest = !!opts.reinvest;

    var balance = principal;
    var currentYield = yld;
    var cumulative = 0;
    var rows = [];
    var firstAnnualDiv = balance * currentYield;

    for (var y = 1; y <= years; y++) {
      var annualDiv = balance * currentYield;
      cumulative += annualDiv;
      if (reinvest) balance += annualDiv;
      rows.push({
        year: y,
        balanceUsd: balance,
        annualDivUsd: annualDiv
      });
      currentYield = currentYield * (1 + growth);
    }

    return {
      rows: rows,
      years: years,
      finalBalanceUsd: balance,
      firstAnnualDivUsd: firstAnnualDiv,
      firstMonthlyDivUsd: firstAnnualDiv / 12,
      cumulativeDivUsd: cumulative
    };
  };

  /* ---- monthly rate helpers ---- */
  IQ.monthlyReturn = function (annualPct) {
    return Math.pow(1 + IQ.rate(annualPct) / 100, 1 / 12) - 1;
  };
  IQ.monthlyFee = function (annualFeePct) {
    return IQ.clampNonNeg(annualFeePct) / 100 / 12;
  };

  /* ---- DCA (적립식) projection ----
     opts: { initialUsd, monthlyUsd, years, annualReturnPct }
     Returns { rows:[{year,balanceUsd,contributedUsd,gainUsd}], finalBalanceUsd,
               totalContributedUsd, totalGainUsd } */
  IQ.projectDCA = function (opts) {
    var balance = IQ.clampNonNeg(opts.initialUsd);
    var monthly = IQ.clampNonNeg(opts.monthlyUsd);
    var years = IQ.clampYears(opts.years, 70);
    var mRet = IQ.monthlyReturn(opts.annualReturnPct);
    var contributed = balance;
    var rows = [];
    for (var m = 1; m <= years * 12; m++) {
      balance = balance * (1 + mRet) + monthly;
      contributed += monthly;
      if (m % 12 === 0) {
        rows.push({
          year: m / 12,
          balanceUsd: balance,
          contributedUsd: contributed,
          gainUsd: balance - contributed
        });
      }
    }
    return {
      rows: rows,
      years: years,
      finalBalanceUsd: balance,
      totalContributedUsd: contributed,
      totalGainUsd: balance - contributed
    };
  };

  /* ---- ETF fee comparison (A vs B) ----
     opts: { initialUsd, monthlyUsd, years, annualReturnPct, feeAPct, feeBPct }
     monthly compound minus monthly fee. Returns finals + difference + yearly rows. */
  IQ.compareFees = function (opts) {
    var years = IQ.clampYears(opts.years, 70);
    var monthly = IQ.clampNonNeg(opts.monthlyUsd);
    var init = IQ.clampNonNeg(opts.initialUsd);
    var mRet = IQ.monthlyReturn(opts.annualReturnPct);
    var mFeeA = IQ.monthlyFee(opts.feeAPct);
    var mFeeB = IQ.monthlyFee(opts.feeBPct);
    var a = init, b = init, rows = [];
    for (var m = 1; m <= years * 12; m++) {
      a = a * (1 + mRet - mFeeA) + monthly;
      b = b * (1 + mRet - mFeeB) + monthly;
      if (m % 12 === 0) rows.push({ year: m / 12, aUsd: a, bUsd: b, diffUsd: a - b });
    }
    return { rows: rows, years: years, finalAUsd: a, finalBUsd: b, differenceUsd: a - b };
  };

  /* ---- FIRE / target-amount: months until balance >= target ----
     opts: { currentUsd, monthlyUsd, annualReturnPct, targetUsd }
     Returns { reached, years, months, rows, finalBalanceUsd } (cap 70y). */
  IQ.projectFIRE = function (opts) {
    var balance = IQ.clampNonNeg(opts.currentUsd);
    var monthly = IQ.clampNonNeg(opts.monthlyUsd);
    var target = IQ.clampNonNeg(opts.targetUsd);
    var mRet = IQ.monthlyReturn(opts.annualReturnPct);
    var rows = [];
    var reached = false, hitMonth = 0;
    /* 시작 시점 검사. 루프가 m=1 부터 잔액을 먼저 굴린 뒤 비교해서, 이미
       목표를 넘긴 사람도 "0년 1개월" 이 나왔다. 현재 자산이 목표 이상이면
       걸리는 기간은 0 이다. (2026-09-02) */
    if (target > 0 && balance >= target) { reached = true; hitMonth = 0; }
    for (var m = 1; m <= 70 * 12; m++) {
      balance = balance * (1 + mRet) + monthly;
      if (!reached && target > 0 && balance >= target) { reached = true; hitMonth = m; }
      if (m % 12 === 0) rows.push({ year: m / 12, balanceUsd: balance });
    }
    return {
      /* 목표를 입력하지 않았으면 "미도달" 이 아니라 판정 자체가 불가능하다.
         호출자가 두 상태를 구분해 안내할 수 있게 알린다. */
      hasTarget: target > 0,
      reached: reached,
      years: reached ? Math.floor(hitMonth / 12) : null,
      months: reached ? hitMonth % 12 : null,
      hitMonth: reached ? hitMonth : null,
      rows: rows,
      finalBalanceUsd: balance
    };
  };

  /* ---- inflation impact ----
     opts: { amountUsd, years, annualInflationPct }
     futureCostUsd = 같은 구매력 유지에 필요한 미래 명목금액; presentValueUsd = 미래 amount의 현재가치 */
  IQ.inflation = function (opts) {
    var amount = IQ.clampNonNeg(opts.amountUsd);
    var years = IQ.clampYears(opts.years, 100);
    var f = IQ.rate(opts.annualInflationPct) / 100;
    var factor = Math.pow(1 + f, years);
    var rows = [];
    for (var y = 1; y <= years; y++) {
      var ff = Math.pow(1 + f, y);
      rows.push({ year: y, futureCostUsd: amount * ff, presentValueUsd: amount / ff });
    }
    return {
      rows: rows,
      years: years,
      futureCostUsd: amount * factor,
      presentValueUsd: amount / factor,
      lostPct: (1 - 1 / factor) * 100
    };
  };

  /* ---- ticker income comparison ----
     opts: { amountUsd, tickerA, tickerB, tickerData }
     tickerData: object with ticker symbols as keys, each having yield_pct and expense_ratio_pct.
     Returns {
       a: { ticker, annualDivUsd, monthlyDivUsd, yieldPct, expenseRatioPct },
       b: { ticker, annualDivUsd, monthlyDivUsd, yieldPct, expenseRatioPct },
       higherYield: "A"|"B"|"tie",
       lowerFee: "A"|"B"|"tie"
     } */
  IQ.compareTickerIncome = function (opts) {
    var amount = IQ.clampNonNeg(IQ.num(opts.amountUsd, 0));
    var tdA = (opts.tickerData && opts.tickerA && opts.tickerData[opts.tickerA]) || {};
    var tdB = (opts.tickerData && opts.tickerB && opts.tickerData[opts.tickerB]) || {};
    var yieldA = IQ.clampNonNeg(IQ.num(tdA.yield_pct, 0));
    var yieldB = IQ.clampNonNeg(IQ.num(tdB.yield_pct, 0));
    var feeA = IQ.clampNonNeg(IQ.num(tdA.expense_ratio_pct, 0));
    var feeB = IQ.clampNonNeg(IQ.num(tdB.expense_ratio_pct, 0));
    var annA = amount * yieldA / 100;
    var annB = amount * yieldB / 100;
    var higherYield = yieldA > yieldB ? "A" : yieldB > yieldA ? "B" : "tie";
    var lowerFee = feeA < feeB ? "A" : feeB < feeA ? "B" : "tie";
    return {
      a: { ticker: opts.tickerA || "", annualDivUsd: annA, monthlyDivUsd: annA / 12, yieldPct: yieldA, expenseRatioPct: feeA },
      b: { ticker: opts.tickerB || "", annualDivUsd: annB, monthlyDivUsd: annB / 12, yieldPct: yieldB, expenseRatioPct: feeB },
      higherYield: higherYield,
      lowerFee: lowerFee
    };
  };

  /* ---- portfolio rebalance ----
     opts: { holdings: [{label, currentUsd, targetPct}] }
     Returns { totalUsd, rows:[{label,currentUsd,currentPct,targetPct,targetUsd,tradeUsd,driftPct}] } */
  IQ.rebalance = function (opts) {
    var holdings = (opts && Array.isArray(opts.holdings)) ? opts.holdings : [];
    var totalUsd = 0;
    var i, h, cur;
    for (i = 0; i < holdings.length; i++) {
      cur = IQ.num(holdings[i].currentUsd, 0);
      if (isFinite(cur) && cur > 0) totalUsd += cur;
    }
    var rows = [];
    for (i = 0; i < holdings.length; i++) {
      h = holdings[i];
      /* 총액 계산과 같은 규칙으로 정규화한다. 예전에는 총액에서만 음수를
         제외하고 행 계산에는 원래 값을 써서, 비중 합이 100%가 아니고
         매매금액도 상쇄되지 않았다. (2026-09-02) */
      var currentUsd = IQ.clampNonNeg(IQ.num(h.currentUsd, 0));
      var targetPct = IQ.num(h.targetPct, 0);
      var currentPct = totalUsd > 0 ? currentUsd / totalUsd * 100 : 0;
      var targetUsd = totalUsd > 0 ? totalUsd * targetPct / 100 : 0;
      var tradeUsd = targetUsd - currentUsd;
      var driftPct = currentPct - targetPct;
      rows.push({
        label: h.label || "",
        currentUsd: isFinite(currentUsd) ? currentUsd : 0,
        currentPct: isFinite(currentPct) ? currentPct : 0,
        targetPct: isFinite(targetPct) ? targetPct : 0,
        targetUsd: isFinite(targetUsd) ? targetUsd : 0,
        tradeUsd: isFinite(tradeUsd) ? tradeUsd : 0,
        driftPct: isFinite(driftPct) ? driftPct : 0
      });
    }
    /* 목표 비중 합계. 100%가 아니면 매매금액 합이 0 이 되지 않아
       "A도 사고 B도 사라"처럼 돈이 모자라는 지시가 나온다 — 계산은 그대로
       두되 호출자가 경고할 수 있게 합계를 함께 돌려준다. (2026-09-02) */
    var targetSumPct = 0;
    for (i = 0; i < rows.length; i++) targetSumPct += rows[i].targetPct;
    return {
      totalUsd: isFinite(totalUsd) ? totalUsd : 0,
      targetSumPct: isFinite(targetSumPct) ? targetSumPct : 0,
      rows: rows
    };
  };

  /* ---- portfolio income ----
     opts: { positions:[{ticker,amountUsd}], tickerData:{TICKER:{yield_pct,expense_ratio_pct}} }
     Returns { totalAmountUsd, totalAnnualDivUsd, monthlyDivUsd, blendedYieldPct, blendedExpensePct,
               rows:[{ticker,amountUsd,weightPct,annualDivUsd,yieldPct}] } */
  IQ.portfolioIncome = function (opts) {
    var positions = (opts && Array.isArray(opts.positions)) ? opts.positions : [];
    var td = (opts && opts.tickerData) ? opts.tickerData : {};
    var totalAmount = 0, totalAnnualDiv = 0, weightedExpense = 0;
    var i, pos, ticker, info, amount, yld, fee, annDiv;
    var rows = [];

    for (i = 0; i < positions.length; i++) {
      pos = positions[i];
      ticker = pos.ticker || "";
      amount = IQ.num(pos.amountUsd, 0);
      if (!isFinite(amount) || amount < 0) amount = 0;
      info = (td[ticker]) ? td[ticker] : {};
      yld = IQ.num(info.yield_pct, 0);
      fee = IQ.num(info.expense_ratio_pct, 0);
      annDiv = amount * yld / 100;
      totalAmount += amount;
      totalAnnualDiv += annDiv;
      weightedExpense += amount * fee;
      rows.push({
        ticker: ticker,
        amountUsd: amount,
        weightPct: 0, /* filled below */
        annualDivUsd: isFinite(annDiv) ? annDiv : 0,
        yieldPct: isFinite(yld) ? yld : 0
      });
    }

    /* fill weightPct */
    for (i = 0; i < rows.length; i++) {
      rows[i].weightPct = totalAmount > 0 ? rows[i].amountUsd / totalAmount * 100 : 0;
    }

    var blendedYield = totalAmount > 0 ? totalAnnualDiv / totalAmount * 100 : 0;
    var blendedExpense = totalAmount > 0 ? weightedExpense / totalAmount : 0;

    return {
      totalAmountUsd: isFinite(totalAmount) ? totalAmount : 0,
      totalAnnualDivUsd: isFinite(totalAnnualDiv) ? totalAnnualDiv : 0,
      monthlyDivUsd: isFinite(totalAnnualDiv) ? totalAnnualDiv / 12 : 0,
      blendedYieldPct: isFinite(blendedYield) ? blendedYield : 0,
      blendedExpensePct: isFinite(blendedExpense) ? blendedExpense : 0,
      rows: rows
    };
  };

  /* ---- URL param share / restore ---- */
  IQ.readParams = function () {
    var out = {};
    var q = window.location.search.replace(/^\?/, "");
    if (!q) return out;
    q.split("&").forEach(function (pair) {
      var kv = pair.split("=");
      if (kv[0]) out[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1] || "");
    });
    return out;
  };

  IQ.buildShareUrl = function (params) {
    var base = window.location.origin + window.location.pathname;
    var parts = [];
    Object.keys(params).forEach(function (k) {
      parts.push(encodeURIComponent(k) + "=" + encodeURIComponent(params[k]));
    });
    return parts.length ? base + "?" + parts.join("&") : base;
  };

  IQ.copyShare = function (params, toastMsg) {
    var url = IQ.buildShareUrl(params);
    var done = function () { IQ.toast(toastMsg || "Copied"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(done, function () {
        window.prompt("URL", url);
      });
    } else {
      window.prompt("URL", url);
    }
  };

  /* ---- localStorage ---- */
  IQ.save = function (key, obj) {
    try { window.localStorage.setItem(key, JSON.stringify(obj)); } catch (e) {}
  };
  IQ.load = function (key) {
    try {
      var v = window.localStorage.getItem(key);
      return v ? JSON.parse(v) : null;
    } catch (e) { return null; }
  };

  /* ---- watchlist helpers ---- */
  /* IQ.parseWatchlist(str, validSet)
     Given a comma-separated ticker string and a valid set/array,
     returns a deduped, uppercased, validated array (drop unknowns, drop dupes).
     NaN/empty/null-safe → []. */
  IQ.parseWatchlist = function (str, validSet) {
    if (!str || typeof str !== "string") return [];
    var valid = {};
    if (validSet) {
      var keys = Array.isArray(validSet) ? validSet : Object.keys(validSet);
      for (var i = 0; i < keys.length; i++) valid[keys[i].toUpperCase()] = 1;
    }
    var seen = {};
    var result = [];
    var parts = str.split(",");
    for (var j = 0; j < parts.length; j++) {
      var t = parts[j].trim().toUpperCase();
      if (!t) continue;
      if (seen[t]) continue;
      seen[t] = 1;
      if (validSet && !valid[t]) continue;
      result.push(t);
    }
    return result;
  };

  /* IQ.serializeWatchlist(arr) → "SCHD,VYM" string. */
  IQ.serializeWatchlist = function (arr) {
    if (!Array.isArray(arr)) return "";
    return arr.join(",");
  };

  /* ---- toast ---- */
  IQ.toast = function (msg) {
    var el = document.querySelector(".iq-toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "iq-toast";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add("iq-toast--show");
    window.setTimeout(function () { el.classList.remove("iq-toast--show"); }, 1800);
  };

  /* ---- GA4 사용 계측 ----
     페이지뷰만으로는 "방문했다"와 "실제로 써봤다"를 구분할 수 없다.
     모든 계산기가 #iq-calc / #iq-share / #iq-reset 를 공통으로 쓰므로
     document 위임 리스너 하나로 9종 전부 계측한다.
     페이지 로드 시의 초기 render()는 클릭이 아니므로 집계되지 않는다 — 의도한 동작. */
  IQ.track = function (name, params) {
    try {
      if (typeof window.gtag !== "function") return;
      window.gtag("event", name, params || {});
    } catch (e) { /* 계측 실패가 계산기 동작을 막아서는 안 된다 */ }
  };

  IQ.toolId = function () {
    var m = String(window.location.pathname || "").match(/\/tools\/([^/]+)/);
    return m ? m[1] : "unknown";
  };

  /* 버튼 id → GA4 이벤트명. 도구별 접두사를 허용한다.
     이전에는 #iq-calc/#iq-share/#iq-reset 정확히 일치만 봤는데, compare
     (iq-cmp-calc), portfolio-income(iq-pi-calc), portfolio-rebalance
     (iq-rb-calc), watchlist(iq-wl-share) 는 접두사를 써서 계측에서 통째로
     빠져 있었다 — 14개 중 4개가 "아무도 안 쓴다"로 보였다.
     접두사를 옵션으로 받는 패턴 매칭으로 바꿔 앞으로 추가될 도구도 자동
     포함시킨다. (2026-09-02) */
  var ACTION_RE = /^iq-(?:[a-z]+-)?(calc|reset|share)$/;
  var ACTION_EVENT = { calc: "calc_run", reset: "calc_reset", share: "calc_share" };

  IQ.actionEvent = function (id) {
    var m = ACTION_RE.exec(String(id || ""));
    return m ? ACTION_EVENT[m[1]] : null;
  };

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || typeof t.closest !== "function") return;
      var btn = t.closest("button[id]");
      if (!btn) return;
      var name = IQ.actionEvent(btn.id);
      if (name) IQ.track(name, { tool: IQ.toolId() });
    }, true);
  }

  window.IQ = IQ;
})();
