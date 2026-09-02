/* InvestIQs 해외 배당 이중과세(외국납부세액) 계산기 — DOM binding.
   Depends on window.IQ (calc-core.js). */
(function () {
  "use strict";
  var root = document.getElementById("iq-ftc");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var storeKey = "iq-ftc";

  /* 2026 기준.
     - 배당소득 원천징수 14% + 지방소득세 1.4% = 15.4% (소득세법 §129)
     - 국외 배당은 외국납부세액을 국내 '소득세' 14% 와 비교해 차액만 징수한다.
       지방소득세는 이 비교 대상이 아니다(지방세법 §103의13).
     - 금융소득(이자+배당) 합계 2,000만원 초과 시 종합과세로 넘어가며,
       그때는 외국납부세액공제 한도가 종합소득 전체에 좌우된다(소득세법 §57).
       이 계산기는 그 구간에서 확정 세액을 내지 않는다.
     법 개정 시 이 블록과 partial 의 안내 문구를 함께 고친다. */
  var DOMESTIC_INCOME_TAX = 0.14;   // 배당소득세(소득세분)
  var LOCAL_SURTAX = 0.10;          // 지방소득세 = 소득세액의 10%
  var COMPREHENSIVE_THRESHOLD = 20000000;  // 금융소득 종합과세 기준

  var $ = function (id) { return document.getElementById(id); };
  var elForeign = $("iq-ftc-foreign");
  var elRate = $("iq-ftc-rate");
  var elOther = $("iq-ftc-other");
  var elResult = $("iq-ftc-result");

  function currentState() {
    return {
      d: IQ.num(elForeign.value, 0) * 10000,   // 해외 배당 (만원 → 원)
      r: IQ.num(elRate.value, 0) / 100,        // 현지 원천징수세율 (%)
      o: IQ.num(elOther.value, 0) * 10000      // 그 밖의 금융소득 (만원 → 원)
    };
  }

  function fmt(won) { return IQ.formatMoney(won, "KRW"); }

  function render() {
    var s = currentState();
    var foreignTax = Math.floor(Math.max(s.d, 0) * Math.max(s.r, 0));
    var domesticTax = Math.floor(Math.max(s.d, 0) * DOMESTIC_INCOME_TAX);
    /* 외국에서 더 냈으면 국내 추가 납부는 없다. 다만 초과분은 돌려받지도,
       다음 해로 넘기지도 못한다 — 분리과세 구간에서 그냥 사라진다. */
    var extra = Math.max(domesticTax - foreignTax, 0);
    var lost = Math.max(foreignTax - domesticTax, 0);
    var local = Math.floor(extra * LOCAL_SURTAX);
    var totalFinancial = Math.max(s.d, 0) + Math.max(s.o, 0);
    var comprehensive = totalFinancial > COMPREHENSIVE_THRESHOLD;

    $("iq-ftc-res-extra").textContent = comprehensive ? "종합과세 대상" : fmt(extra + local);
    $("iq-ftc-res-foreign").textContent = fmt(foreignTax);
    $("iq-ftc-res-total").textContent = fmt(totalFinancial);

    $("iq-ftc-row-domestic").textContent = fmt(domesticTax);
    $("iq-ftc-row-extra").textContent = fmt(extra);
    $("iq-ftc-row-local").textContent = fmt(local);
    $("iq-ftc-row-lost").textContent = fmt(lost);

    var note = $("iq-ftc-note");
    if (comprehensive) {
      note.textContent =
        "금융소득 합계가 " + fmt(totalFinancial) + "으로 2,000만원을 넘어 종합과세 대상입니다. " +
        "이 구간에서는 외국납부세액공제 한도가 산출세액 × (국외원천소득 ÷ 종합소득금액) 으로 정해지고, " +
        "근로·사업소득까지 합쳐야 계산되므로 이 계산기로는 확정 세액을 낼 수 없습니다. " +
        "위 금액은 분리과세를 가정한 참고치입니다.";
    } else if (lost > 0) {
      note.textContent =
        "현지에서 뗀 세금이 국내 세율(14%)보다 커서 국내에 추가로 낼 세금은 없습니다. " +
        "다만 초과분 " + fmt(lost) + "은 환급되지도, 다음 해로 이월되지도 않습니다.";
    } else if (extra > 0) {
      note.textContent =
        "현지 원천징수가 국내 세율(14%)보다 낮아 차액 " + fmt(extra) +
        "과 지방소득세 " + fmt(local) + "을 국내에서 더 냅니다.";
    } else {
      note.textContent = "국내에 추가로 낼 세금이 없습니다.";
    }
    note.hidden = false;

    elResult.hidden = false;
    IQ.save(storeKey, { d: s.d / 10000, r: s.r * 100, o: s.o / 10000 });
  }

  function applyState(st) {
    if (!st) return;
    if (st.d !== undefined) elForeign.value = st.d;
    if (st.r !== undefined) elRate.value = st.r;
    if (st.o !== undefined) elOther.value = st.o;
  }

  var urlParams = IQ.readParams();
  if (Object.keys(urlParams).length) {
    applyState(urlParams);
  } else {
    applyState(IQ.load(storeKey));
  }

  $("iq-ftc-calc").addEventListener("click", render);
  $("iq-ftc-reset").addEventListener("click", function () {
    elForeign.value = 300;
    elRate.value = 15;
    elOther.value = 0;
    render();
  });
  $("iq-ftc-share").addEventListener("click", function () {
    var s = currentState();
    IQ.copyShare({ d: s.d / 10000, r: s.r * 100, o: s.o / 10000 }, copiedMsg);
  });

  render();
})();
