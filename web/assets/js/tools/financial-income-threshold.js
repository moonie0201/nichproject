/* InvestIQs 금융소득 기준선 점검기 — DOM binding. Depends on window.IQ (calc-core.js).

   설계 의도: 이 도구는 "피부양자에서 탈락한다/유지된다" 같은 판정을 하지 않는다.
   피부양자 자격은 소득 합계만이 아니라 재산요건·배우자 요건까지 함께 보고,
   최종 판단은 국민건강보험공단이 한다. 여기서는 어떤 기준선을 넘었는지만
   보여주고, 확인이 필요한 항목을 알려준다. */
(function () {
  "use strict";
  var root = document.getElementById("iq-fit");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var storeKey = "iq-fit";

  /* 2026 기준.
     - 금융소득 종합과세: 이자+배당 합계 2,000만원 초과 (소득세법 §14④)
     - 피부양자 소득요건: 연간 소득 합계 2,000만원 초과 시 자격 상실
       (국민건강보험법 시행규칙 별표1의2). 재산요건이 이보다 낮은 기준을
       적용하는 경우가 있어 이 수치만으로 자격을 단정할 수 없다.
     - 지역가입자 소득월액에는 이자·배당이 포함된다 (동법 시행령 §41).
     법 개정 시 이 블록과 partial 의 안내 문구를 함께 고친다. */
  var COMPREHENSIVE_THRESHOLD = 20000000;  // 금융소득 종합과세
  var DEPENDENT_INCOME_LIMIT = 20000000;   // 피부양자 소득요건(참고선)
  var WITHHOLDING_RATE = 0.154;            // 배당소득 원천징수 15.4%

  var $ = function (id) { return document.getElementById(id); };
  var elDividend = $("iq-fit-dividend");
  var elInterest = $("iq-fit-interest");
  var elOther = $("iq-fit-other");
  var elResult = $("iq-fit-result");

  function currentState() {
    return {
      d: IQ.num(elDividend.value, 0) * 10000,   // 배당·분배금
      i: IQ.num(elInterest.value, 0) * 10000,   // 이자
      o: IQ.num(elOther.value, 0) * 10000       // 그 밖의 소득(사업·연금·기타 등)
    };
  }

  function fmt(won) { return IQ.formatMoney(won, "KRW"); }

  function render() {
    var s = currentState();
    var financial = Math.max(s.d, 0) + Math.max(s.i, 0);     // 금융소득만
    var allIncome = financial + Math.max(s.o, 0);            // 소득 합계
    var withheld = Math.floor(Math.max(s.d, 0) * WITHHOLDING_RATE);

    var comprehensive = financial > COMPREHENSIVE_THRESHOLD;
    var overDependentLine = allIncome > DEPENDENT_INCOME_LIMIT;
    var roomFinancial = Math.max(COMPREHENSIVE_THRESHOLD - financial, 0);

    $("iq-fit-res-financial").textContent = fmt(financial);
    $("iq-fit-res-comp").textContent = comprehensive ? "초과" : "이하";
    $("iq-fit-res-withheld").textContent = fmt(withheld);

    $("iq-fit-row-all").textContent = fmt(allIncome);
    $("iq-fit-row-room").textContent = fmt(roomFinancial);
    $("iq-fit-row-dependent").textContent = overDependentLine ? "기준선 초과 — 확인 필요" : "기준선 이하";

    /* 넘은 기준선만 나열한다. 아무것도 안 넘었으면 그렇게 말한다. */
    var lines = [];
    if (comprehensive) {
      lines.push(
        "금융소득이 2,000만원을 넘어 종합과세 대상입니다. 원천징수 15.4% 로 끝나지 않고 " +
        "다른 소득과 합산해 누진세율이 적용되며, 5월에 종합소득세를 신고해야 합니다."
      );
    } else {
      lines.push(
        "금융소득이 2,000만원 이하라 원천징수 15.4% 로 과세가 종결됩니다. " +
        "기준선까지 " + fmt(roomFinancial) + " 남았습니다."
      );
    }
    if (overDependentLine) {
      lines.push(
        "소득 합계가 피부양자 소득요건 기준선(2,000만원)을 넘었습니다. 다만 피부양자 자격은 " +
        "소득만으로 정해지지 않습니다 — 재산세 과세표준 구간이 더 낮은 소득 기준을 적용할 수 있고, " +
        "기혼자는 배우자 요건도 함께 봅니다. 실제 자격은 국민건강보험공단에서 확인하세요."
      );
    } else {
      lines.push(
        "소득 합계는 피부양자 소득요건 기준선 이하입니다. 소득이 기준선 이하여도 재산요건 때문에 " +
        "자격이 달라질 수 있으므로, 자격 여부는 공단 확인이 필요합니다."
      );
    }
    $("iq-fit-note").textContent = lines.join(" ");
    $("iq-fit-note").hidden = false;

    elResult.hidden = false;
    IQ.save(storeKey, { d: s.d / 10000, i: s.i / 10000, o: s.o / 10000 });
  }

  function applyState(st) {
    if (!st) return;
    if (st.d !== undefined) elDividend.value = st.d;
    if (st.i !== undefined) elInterest.value = st.i;
    if (st.o !== undefined) elOther.value = st.o;
  }

  var urlParams = IQ.readParams();
  if (Object.keys(urlParams).length) {
    applyState(urlParams);
  } else {
    applyState(IQ.load(storeKey));
  }

  $("iq-fit-calc").addEventListener("click", render);
  $("iq-fit-reset").addEventListener("click", function () {
    elDividend.value = 500;
    elInterest.value = 100;
    elOther.value = 0;
    render();
  });
  $("iq-fit-share").addEventListener("click", function () {
    var s = currentState();
    IQ.copyShare({ d: s.d / 10000, i: s.i / 10000, o: s.o / 10000 }, copiedMsg);
  });

  render();
})();
