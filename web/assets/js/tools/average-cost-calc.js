/* InvestIQs 평단가(물타기) 계산기 — DOM binding. Depends on window.IQ (calc-core.js).
   순수 산술이라 환율 데이터를 쓰지 않는다 — 통화 선택은 표시 형식만 바꾼다.
   (입력 금액을 환산하면 사용자가 넣은 매수 단가가 다른 숫자로 표시된다.) */
(function () {
  "use strict";
  var root = document.getElementById("iq-avgcost");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var defaultCurrency = root.getAttribute("data-currency") || "KRW";
  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var lblPrice = root.getAttribute("data-lbl-price") || "매수 가격";
  var lblQty = root.getAttribute("data-lbl-qty") || "수량";
  var lblRemove = root.getAttribute("data-lbl-remove") || "삭제";
  var storeKey = "iq-average-cost";

  var $ = function (id) { return document.getElementById(id); };
  var elP0 = $("iq-ac-p0");
  var elQ0 = $("iq-ac-q0");
  var elRows = $("iq-ac-rows");
  var elCur = $("iq-ac-cur");
  var elTarget = $("iq-ac-target");
  var elCurrency = $("iq-ac-currency");
  var elResult = $("iq-ac-result");
  var elWarn = $("iq-ac-warn");

  function buildRow(price, qty) {
    var div = document.createElement("div");
    div.className = "iq-tool__grid iq-ac-row";
    div.style.cssText = "align-items:center;gap:0.5rem;margin-bottom:0.5rem";
    div.innerHTML =
      '<div class="iq-field" style="flex:2">' +
        '<label>' + lblPrice + '</label>' +
        '<input type="number" class="ac-price" min="0" step="any" value="' + (price === undefined || price === "" ? "" : price) + '">' +
      '</div>' +
      '<div class="iq-field" style="flex:2">' +
        '<label>' + lblQty + '</label>' +
        '<input type="number" class="ac-qty" min="0" step="any" value="' + (qty === undefined || qty === "" ? "" : qty) + '">' +
      '</div>' +
      '<div class="iq-field" style="flex:0 0 auto;padding-top:1.4rem">' +
        '<button type="button" class="iq-btn iq-btn--ghost ac-remove" style="padding:0.3rem 0.7rem">' + lblRemove + '</button>' +
      '</div>';
    div.querySelector(".ac-remove").addEventListener("click", function () {
      if (elRows.querySelectorAll(".iq-ac-row").length > 1) {
        div.remove();
        if (!elResult.hidden) render();
      }
    });
    return div;
  }

  function addRow(price, qty) { elRows.appendChild(buildRow(price, qty)); }

  function getRows() {
    var out = [];
    elRows.querySelectorAll(".iq-ac-row").forEach(function (row) {
      out.push({
        price: IQ.num(row.querySelector(".ac-price").value, 0),
        qty: IQ.num(row.querySelector(".ac-qty").value, 0)
      });
    });
    return out;
  }

  function currentState() {
    return {
      p0: IQ.num(elP0.value, 0),
      q0: IQ.num(elQ0.value, 0),
      rows: getRows(),
      cur: IQ.num(elCur.value, 0),
      t: IQ.num(elTarget.value, 0),
      c: elCurrency.value
    };
  }

  /* 수량 표시. 200 을 "200.0000" 으로 쓰면 읽기 어렵고, 소수 수량(미국주식·
     코인)은 잘라내면 안 된다 — 소수 넷째 자리까지 살리고 뒤의 0 만 없앤다. */
  function fmtQty(n) {
    if (!isFinite(n)) return "0";
    return String(Math.round(n * 10000) / 10000);
  }

  function render() {
    var s = currentState();
    var cur = s.c || defaultCurrency;
    var fmt = function (v) { return IQ.formatMoney(v, cur); };
    var warns = [];

    /* 음수 가격·수량은 계산이 아니라 오타다. 조용히 0 으로 바꾸면 평단가가
       그럴듯한 숫자로 나와 오타를 눈치채지 못한다 — 알리고 제외한다. */
    var bad = (s.p0 < 0 || s.q0 < 0 || s.cur < 0 || s.t < 0);
    var qty = IQ.clampNonNeg(s.q0);
    var cost = IQ.clampNonNeg(s.p0) * qty;
    s.rows.forEach(function (r) {
      if (r.price < 0 || r.qty < 0) { bad = true; return; }
      if (!(r.qty > 0)) return;  /* 빈 행·수량 0 은 계획이 아니다 — 무시 */
      qty += r.qty;
      cost += r.price * r.qty;
    });
    if (bad) warns.push("가격과 수량은 음수일 수 없습니다. 음수 입력은 계산에서 제외했습니다.");
    if (!(qty > 0)) warns.push("수량이 0보다 커야 평단가를 계산할 수 있습니다.");

    var avg = qty > 0 ? cost / qty : 0;
    $("iq-ac-avg").textContent = fmt(avg);
    $("iq-ac-qty").textContent = fmtQty(qty);
    $("iq-ac-cost").textContent = fmt(cost);

    /* 손익률은 현재가를 넣었을 때만 의미가 있다 — 안 넣으면 0% 가 아니라 "–". */
    var pnlEl = $("iq-ac-pnl");
    if (s.cur > 0 && avg > 0) {
      pnlEl.textContent = ((s.cur - avg) / avg * 100).toFixed(2) + "%";
    } else {
      pnlEl.textContent = "–";
    }

    /* 역산: 현재가 p 로 n 주를 더 사서 평단가를 target 으로 맞춘다.
       (avg·qty × avg + n × p) / (qty + n) = target  →  n = qty(avg − target)/(target − p)
       p < target < avg 가 아니면 해가 음수이거나 무한대다 — 산식을 돌리기 전에 막는다.
       기준은 "지금 입력한 추가 매수까지 반영한" 평단가다. */
    var goal = $("iq-ac-goal");
    if (s.t > 0 && qty > 0) {
      if (s.cur <= 0) {
        goal.textContent = "현재 가격을 입력하면 목표 평단가까지 몇 주가 더 필요한지 계산합니다.";
      } else if (!(s.cur < s.t && s.t < avg)) {
        goal.textContent = "–";
        warns.push(
          "목표 평단가 " + fmt(s.t) + " 은(는) 현재 평단가 " + fmt(avg) + " 보다 낮고 현재가 " +
          fmt(s.cur) + " 보다 높아야 도달할 수 있습니다 — 이 조건에서는 불가합니다."
        );
      } else {
        var n = qty * (avg - s.t) / (s.t - s.cur);
        var buy = Math.ceil(n); /* 국내 주식은 소수 매수가 안 된다 — 올려야 목표를 넘어선다 */
        goal.textContent =
          "현재가 " + fmt(s.cur) + " 에서 " + n.toFixed(2) + "주(올림 " + fmtQty(buy) + "주)를 더 사면 " +
          "평단가가 " + fmt(s.t) + " 이 됩니다. 필요 금액 " + fmt(buy * s.cur) + ".";
      }
    } else {
      goal.textContent = "–";
    }

    if (warns.length) {
      elWarn.textContent = warns.join(" ");
      elWarn.hidden = false;
    } else {
      elWarn.hidden = true;
    }

    elResult.hidden = false;
    IQ.save(storeKey, { p0: s.p0, q0: s.q0, rows: s.rows, cur: s.cur, t: s.t, c: s.c });
  }

  function applyRows(rows) {
    if (!Array.isArray(rows) || !rows.length) return;
    elRows.innerHTML = "";
    rows.forEach(function (r) { addRow(r.price, r.qty); });
  }

  function applyState(s) {
    if (!s) return;
    if (s.p0 !== undefined && s.p0 !== "") elP0.value = s.p0;
    if (s.q0 !== undefined && s.q0 !== "") elQ0.value = s.q0;
    if (s.cur !== undefined && s.cur !== "") elCur.value = s.cur;
    if (s.t !== undefined && s.t !== "") elTarget.value = s.t;
    applyRows(typeof s.rows === "string" ? JSON.parse(s.rows) : s.rows);
  }

  /* restore: URL params win over localStorage */
  var urlParams = IQ.readParams();
  var restored = Object.keys(urlParams).length ? urlParams : IQ.load(storeKey);
  /* rows 는 JSON 문자열이라 깨진 값이 들어오면 나머지 복원까지 통째로 날아간다 —
     행 복원만 따로 감싼다. */
  try { applyState(restored); } catch (e) { applyState({ p0: restored && restored.p0, q0: restored && restored.q0 }); }
  if (!elRows.querySelectorAll(".iq-ac-row").length) addRow("", "");
  IQ.initCurrency(elCurrency, restored, defaultCurrency);

  $("iq-ac-add").addEventListener("click", function () { addRow("", ""); });
  $("iq-ac-calc").addEventListener("click", render);
  $("iq-ac-reset").addEventListener("click", function () {
    elP0.value = "";
    elQ0.value = "";
    elCur.value = "";
    elTarget.value = "";
    elRows.innerHTML = "";
    addRow("", "");
    elCurrency.value = defaultCurrency;
    render();
  });
  $("iq-ac-share").addEventListener("click", function () {
    var s = currentState();
    IQ.copyShare({ p0: s.p0, q0: s.q0, rows: JSON.stringify(s.rows), cur: s.cur, t: s.t, c: s.c }, copiedMsg);
  });
  elCurrency.addEventListener("change", function () {
    if (!elResult.hidden) render();
  });

  render();
})();
