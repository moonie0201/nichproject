/* InvestIQs 해외주식·ETF 양도소득세 계산기 — DOM binding. Depends on window.IQ (calc-core.js). */
(function () {
  "use strict";
  var root = document.getElementById("iq-cgt");
  if (!root || !window.IQ) return;
  var IQ = window.IQ;

  var copiedMsg = root.getAttribute("data-copied-msg") || "Copied";
  var storeKey = "iq-cgt";

  /* 2026 기준. 소득세법 §118의2(양도소득 과세표준)·§118의7(세율).
     기본공제는 연 250만원이며 해외주식 그룹 전체에 1회만 적용된다.
     세율 20% + 지방소득세 2%(양도소득세액의 10%) = 실효 22%.
     법 개정 시 이 블록과 partial 의 안내 문구를 함께 고친다. */
  var BASIC_DEDUCTION = 2500000;  // 연 기본공제
  var TAX_RATE = 0.20;            // 양도소득세율
  var LOCAL_RATE = 0.10;          // 지방소득세 = 양도소득세액의 10%

  var $ = function (id) { return document.getElementById(id); };
  var elGain = $("iq-cgt-gain");
  var elLoss = $("iq-cgt-loss");
  var elFee = $("iq-cgt-fee");
  var elResult = $("iq-cgt-result");

  function currentState() {
    return {
      g: IQ.num(elGain.value, 0) * 10000,   // 입력은 만원 단위
      l: IQ.num(elLoss.value, 0) * 10000,
      f: IQ.num(elFee.value, 0) * 10000
    };
  }

  /* 손익통산 → 필요경비 차감 → 기본공제.
     같은 해 해외주식 손실은 이익과 통산되고, 통산 결과가 음수면
     과세표준은 0이다(해외주식 양도차손은 다음 해로 이월되지 않는다). */
  function taxable(gain, loss, fee) {
    var net = Math.max(gain, 0) - Math.max(loss, 0) - Math.max(fee, 0);
    var base = Math.max(net - BASIC_DEDUCTION, 0);
    return { net: net, base: base };
  }

  function fmt(won) { return IQ.formatMoney(won, "KRW"); }

  function render() {
    var s = currentState();
    var t = taxable(s.g, s.l, s.f);
    var national = Math.floor(t.base * TAX_RATE);
    var local = Math.floor(national * LOCAL_RATE);
    var total = national + local;
    /* 공제를 다 못 쓴 금액. 연말에 평가이익을 얼마나 더 실현해도 되는지다. */
    var unused = Math.max(BASIC_DEDUCTION - Math.max(t.net, 0), 0);

    $("iq-cgt-res-tax").textContent = fmt(total);
    $("iq-cgt-res-base").textContent = fmt(t.base);
    $("iq-cgt-res-net").textContent = fmt(t.net);

    $("iq-cgt-row-national").textContent = fmt(national);
    $("iq-cgt-row-local").textContent = fmt(local);
    $("iq-cgt-row-deduction").textContent = fmt(Math.min(Math.max(t.net, 0), BASIC_DEDUCTION));
    $("iq-cgt-row-unused").textContent = fmt(unused);

    var note = $("iq-cgt-note");
    if (t.net <= 0) {
      note.textContent =
        "손실과 필요경비를 통산한 결과가 이익이 아니므로 낼 세금이 없습니다. " +
        "해외주식 양도차손은 다음 해로 이월되지 않으므로, 같은 해 안에 이익과 맞추는 것이 유일한 통산 기회입니다.";
    } else if (unused > 0) {
      note.textContent =
        "기본공제 250만원 중 " + fmt(unused) + "이 남았습니다. 연내에 평가이익을 " +
        fmt(unused) + "만큼 더 실현하면 그만큼은 세금 없이 차익을 확정할 수 있습니다.";
    } else {
      note.textContent =
        "기본공제를 모두 사용했습니다. 이 시점부터 추가 차익에는 22%가 그대로 붙습니다. " +
        "평가손실 종목이 있다면 연내 실현해 통산하는 방법이 있습니다.";
    }
    note.hidden = false;

    elResult.hidden = false;
    IQ.save(storeKey, { g: s.g / 10000, l: s.l / 10000, f: s.f / 10000 });
  }

  function applyState(st) {
    if (!st) return;
    if (st.g !== undefined) elGain.value = st.g;
    if (st.l !== undefined) elLoss.value = st.l;
    if (st.f !== undefined) elFee.value = st.f;
  }

  /* restore: URL params win over localStorage */
  var urlParams = IQ.readParams();
  if (Object.keys(urlParams).length) {
    applyState(urlParams);
  } else {
    applyState(IQ.load(storeKey));
  }

  $("iq-cgt-calc").addEventListener("click", render);
  $("iq-cgt-reset").addEventListener("click", function () {
    elGain.value = 800;
    elLoss.value = 0;
    elFee.value = 5;
    render();
  });
  $("iq-cgt-share").addEventListener("click", function () {
    var s = currentState();
    IQ.copyShare({ g: s.g / 10000, l: s.l / 10000, f: s.f / 10000 }, copiedMsg);
  });

  render();
})();
