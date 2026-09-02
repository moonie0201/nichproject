/* calc-core 공용 로직 자체 점검.
   실행: node assets/js/tools/calc-core.test.js
   GA4 버튼 id 매칭과 핵심 계산식(DCA/수수료/인플레이션)을 검증한다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const vm = require("vm");

const SRC = path.join(__dirname, "calc-core.js");

/* document 없이 로드해도 죽지 않아야 한다(리스너 등록 블록이 가드된다). */
const sandbox = { window: {} };
vm.runInContext(fs.readFileSync(SRC, "utf8"), vm.createContext(sandbox));
const IQ = sandbox.window.IQ;
assert.ok(IQ, "window.IQ 가 노출돼야 한다");

/* ---- GA4 버튼 id 매칭 ----
   접두사 없는 형태와 도구별 접두사 형태를 모두 잡아야 한다.
   접두사를 안 잡던 탓에 14개 중 4개가 계측에서 빠져 있었다. */
const HIT = {
  "iq-calc": "calc_run",
  "iq-reset": "calc_reset",
  "iq-share": "calc_share",
  "iq-cmp-calc": "calc_run",          // compare
  "iq-pi-calc": "calc_run",           // portfolio-income
  "iq-rb-reset": "calc_reset",        // portfolio-rebalance
  "iq-wl-share": "calc_share",        // watchlist
};
Object.keys(HIT).forEach((id) => {
  assert.strictEqual(IQ.actionEvent(id), HIT[id], `${id} 는 ${HIT[id]} 로 잡혀야 한다`);
});

/* 계산 액션이 아닌 id 는 잡지 않아야 한다 — 오탐이 이벤트를 오염시킨다 */
[
  "iq-result", "iq-tbody", "iq-fx", "iq-cgt-gain", "iq-rb-add",
  "iq-cgt-res-tax", "calc", "iq-", "", null, undefined,
  "iq-calc-extra",      // 접미사가 붙으면 액션이 아니다
  "iq-a-b-calc",        // 접두사는 한 덩어리만 허용
].forEach((id) => {
  assert.strictEqual(IQ.actionEvent(id), null, `${id} 는 잡히면 안 된다`);
});

/* ---- 월 수익률: 연율의 기하 환산이어야 한다(단순 12분할 아님) ---- */
const m7 = IQ.monthlyReturn(7);
assert.ok(Math.abs(m7 - (Math.pow(1.07, 1 / 12) - 1)) < 1e-15);
assert.ok(Math.abs(m7 - 0.07 / 12) > 1e-4, "연율/12 로 근사하면 안 된다");

/* ---- DCA: 적립식은 총수익률을 원금 전액에 곱하면 안 된다 ----
   초기 1만 + 월 500, 20년 7% → 약 292,465 (라이브 실측값과 일치) */
const dca = IQ.projectDCA({ initialUsd: 10000, monthlyUsd: 500, years: 20, annualReturnPct: 7 });
assert.strictEqual(Math.round(dca.totalContributedUsd), 130000);
assert.ok(Math.abs(dca.finalBalanceUsd - 292465) < 5, `실제: ${dca.finalBalanceUsd}`);
/* 원금 전액에 총수익률을 곱하는 오류라면 훨씬 큰 값이 나온다 */
assert.ok(dca.finalBalanceUsd < 130000 * Math.pow(1.07, 20), "적립 시점 차이가 반영돼야 한다");
assert.strictEqual(dca.rows.length, 20);

/* ---- 수수료 0 이면 DCA 와 정확히 같아야 한다 ---- */
const fee0 = IQ.compareFees({
  initialUsd: 10000, monthlyUsd: 500, years: 20, annualReturnPct: 7, feeAPct: 0, feeBPct: 0,
});
assert.ok(Math.abs(fee0.finalAUsd - dca.finalBalanceUsd) < 1e-6, "수수료 0 = DCA");
assert.strictEqual(fee0.differenceUsd, 0);
/* 수수료가 높은 쪽이 반드시 작아야 한다 */
const fee1 = IQ.compareFees({
  initialUsd: 10000, monthlyUsd: 500, years: 20, annualReturnPct: 7, feeAPct: 0.03, feeBPct: 0.75,
});
assert.ok(fee1.finalAUsd > fee1.finalBUsd, "저보수가 더 커야 한다");

/* ---- 음수 비율은 살아 있어야 한다 ----
   이전에는 clampNonNeg 로 -5% 수익률·-2% 물가·-27% 배당성장이 조용히 0 이
   됐다. 입력칸에는 음수가 남아 있는데 계산은 0 이라, 하락·삭감 시나리오가
   "아무 일도 없음"으로 표시됐다. */
assert.ok(IQ.monthlyReturn(-5) < 0, "마이너스 수익률은 음의 월수익률이어야 한다");
const dcaLoss = IQ.projectDCA({ initialUsd: 10000, monthlyUsd: 500, years: 20, annualReturnPct: -5 });
assert.ok(dcaLoss.finalBalanceUsd < dcaLoss.totalContributedUsd, "하락장이면 납입액보다 적어야 한다");
assert.ok(isFinite(dcaLoss.finalBalanceUsd), "NaN 이 새면 안 된다");

const defl = IQ.inflation({ amountUsd: 1000, years: 10, annualInflationPct: -2 });
assert.ok(defl.futureCostUsd < 1000, "디플레이션이면 미래비용이 줄어야 한다");
assert.ok(defl.lostPct < 0, "구매력이 늘면 손실률은 음수");

/* 배당 삭감 — 이 사이트에 "SCHD 배당 27% 삭감" 기사가 있다 */
const cut = IQ.projectDividends({ principalUsd: 100000, yieldPct: 3.25, growthPct: -27, years: 10, reinvest: true });
const flat = IQ.projectDividends({ principalUsd: 100000, yieldPct: 3.25, growthPct: 0, years: 10, reinvest: true });
assert.ok(cut.cumulativeDivUsd < flat.cumulativeDivUsd, "삭감이 반영돼야 한다");

/* -100% 이하는 NaN 을 만들므로 바닥에서 막힌다 */
assert.ok(isFinite(IQ.monthlyReturn(-100)), "-100% 에서 NaN 이 나면 안 된다");
assert.ok(isFinite(IQ.monthlyReturn(-500)), "-500% 에서도 NaN 이 나면 안 된다");
assert.strictEqual(IQ.rate(-500), -99.99);
assert.strictEqual(IQ.rate(7), 7, "정상 범위는 그대로");

/* ---- 기간 자르기: 자른 값을 돌려줘 화면과 계산이 어긋나지 않게 ---- */
assert.strictEqual(IQ.clampYears(200, 100), 100);
assert.strictEqual(IQ.clampYears(0, 100), 1);
assert.strictEqual(IQ.clampYears(10.6, 100), 11, "반올림");
const inf200 = IQ.inflation({ amountUsd: 1000000, years: 200, annualInflationPct: 3 });
assert.strictEqual(inf200.years, 100, "실제 사용된 기간을 돌려줘야 한다");
assert.ok(Math.abs(inf200.futureCostUsd - 1000000 * Math.pow(1.03, 100)) < 1e-6);
assert.strictEqual(IQ.projectDCA({ initialUsd: 0, monthlyUsd: 100, years: 999, annualReturnPct: 5 }).years, 70);

/* ---- 인플레이션: 미래비용과 현재가치는 서로 역수 관계 ---- */
const inf = IQ.inflation({ amountUsd: 1000, years: 10, annualInflationPct: 3 });
assert.ok(Math.abs(inf.futureCostUsd - 1000 * Math.pow(1.03, 10)) < 1e-9);
assert.ok(Math.abs(inf.presentValueUsd - 1000 / Math.pow(1.03, 10)) < 1e-9);
assert.ok(inf.lostPct > 0 && inf.lostPct < 100);

/* ---- 리밸런싱: 매매금액 합계는 0 이어야 한다(총액 불변) ---- */
const rb = IQ.rebalance({
  holdings: [
    { label: "A", currentUsd: 7000, targetPct: 60 },
    { label: "B", currentUsd: 3000, targetPct: 40 },
  ],
});
assert.strictEqual(rb.totalUsd, 10000);
const tradeSum = rb.rows.reduce((s, r) => s + r.tradeUsd, 0);
assert.ok(Math.abs(tradeSum) < 1e-9, `매매 합계는 0 이어야 한다: ${tradeSum}`);
assert.strictEqual(rb.rows[0].tradeUsd, -1000);
assert.strictEqual(rb.rows[1].tradeUsd, 1000);

assert.strictEqual(rb.targetSumPct, 100);

/* 목표 비중 합이 100%가 아니면 매매금액이 상쇄되지 않는다 — 호출자가
   경고할 수 있게 합계를 돌려줘야 한다 */
const rbOver = IQ.rebalance({
  holdings: [
    { label: "A", currentUsd: 5000, targetPct: 60 },
    { label: "B", currentUsd: 5000, targetPct: 60 },
  ],
});
assert.strictEqual(rbOver.targetSumPct, 120);
assert.strictEqual(rbOver.rows.reduce((s, r) => s + r.tradeUsd, 0), 2000,
  "합이 120%면 총액보다 2,000 더 사게 된다 — 경고 근거");

/* 0 나누기: 보유액이 전부 0 이면 NaN 이 새면 안 된다 */
const rb0 = IQ.rebalance({ holdings: [{ label: "A", currentUsd: 0, targetPct: 100 }] });
assert.strictEqual(rb0.totalUsd, 0);
assert.ok(rb0.rows.every((r) => isFinite(r.currentPct) && isFinite(r.tradeUsd)));

/* ---- FIRE 시작 시점 판정 ----
   루프가 m=1 부터 잔액을 굴린 뒤 비교해서, 이미 목표를 넘긴 사람도
   "0년 1개월" 이 나왔다. */
const already = IQ.projectFIRE({ currentUsd: 2000000, monthlyUsd: 0, annualReturnPct: 7, targetUsd: 1000000 });
assert.strictEqual(already.reached, true);
assert.strictEqual(already.hitMonth, 0, "이미 달성이면 걸리는 기간은 0");
assert.strictEqual(already.years, 0);
assert.strictEqual(already.months, 0);

/* 정확히 목표와 같은 금액도 이미 달성이다 */
assert.strictEqual(
  IQ.projectFIRE({ currentUsd: 1000000, monthlyUsd: 0, annualReturnPct: 0, targetUsd: 1000000 }).hitMonth, 0);

/* 목표 미입력은 "미도달" 과 다른 상태다 */
const noTarget = IQ.projectFIRE({ currentUsd: 1000, monthlyUsd: 100, annualReturnPct: 7, targetUsd: 0 });
assert.strictEqual(noTarget.hasTarget, false);
assert.strictEqual(noTarget.reached, false);

/* 정상 경로는 그대로 — 라이브 실측 17y 11m */
const fireNormal = IQ.projectFIRE({ currentUsd: 50000, monthlyUsd: 2000, annualReturnPct: 7, targetUsd: 1000000 });
assert.strictEqual(fireNormal.hasTarget, true);
assert.ok(fireNormal.hitMonth > 0);
assert.strictEqual(fireNormal.years, 17);
assert.strictEqual(fireNormal.months, 11);

/* ---- 통화 초기값: 한국어 페이지는 첫 방문에 KRW 여야 한다 ----
   select 의 첫 option 이 USD 라 예전 조건(!el.value)은 절대 참이 되지 않았고,
   data-currency="KRW" 가 무시돼 한국 사용자가 달러를 봤다. */
function fakeSelect(v) { return { value: v }; }
let sel = fakeSelect("USD");                 // 마크업 기본값
IQ.initCurrency(sel, null, "KRW");
assert.strictEqual(sel.value, "KRW", "복원값이 없으면 기본 통화를 쓴다");

sel = fakeSelect("USD");
IQ.initCurrency(sel, { c: "JPY" }, "KRW");
assert.strictEqual(sel.value, "JPY", "복원된 통화가 기본값을 이긴다");

sel = fakeSelect("USD");
IQ.initCurrency(sel, {}, "KRW");
assert.strictEqual(sel.value, "KRW", "복원 객체에 통화가 없으면 기본값");

sel = fakeSelect("USD");
IQ.initCurrency(sel, null, null);
assert.strictEqual(sel.value, "USD", "기본값이 없으면 USD");

/* ---- 계산 범위 초과를 0 으로 위장하지 않는다 ----
   예전에는 Infinity/NaN 을 0 으로 바꿔 표시해서, 계산 실패가 "잔액 0원"
   이라는 멀쩡한 답처럼 보였다. */
assert.strictEqual(IQ.formatMoney(Infinity, "USD"), IQ.OUT_OF_RANGE);
assert.strictEqual(IQ.formatMoney(-Infinity, "KRW"), IQ.OUT_OF_RANGE);
assert.strictEqual(IQ.formatMoney(NaN, "USD"), IQ.OUT_OF_RANGE);
assert.ok(/1,234/.test(IQ.formatMoney(1234.5, "USD")), "정상값은 그대로");
assert.ok(/0/.test(IQ.formatMoney(0, "USD")), "진짜 0 은 0 으로");

const overflow = IQ.projectDCA({ initialUsd: 1e308, monthlyUsd: 0, years: 2, annualReturnPct: 50 });
assert.ok(!isFinite(overflow.finalBalanceUsd), "범위를 넘으면 Infinity 가 된다");
assert.strictEqual(IQ.formatMoney(overflow.finalBalanceUsd, "USD"), IQ.OUT_OF_RANGE);

/* ---- 리밸런싱: 음수 보유액을 총액과 행에서 같은 규칙으로 다뤄야 한다 ----
   예전에는 총액에서만 제외해서 비중 합이 100%가 아니고 매매금액도
   상쇄되지 않았다. */
const rbNeg = IQ.rebalance({
  holdings: [
    { label: "A", currentUsd: 100, targetPct: 50 },
    { label: "B", currentUsd: -50, targetPct: 50 },
  ],
});
assert.strictEqual(rbNeg.totalUsd, 100);
assert.strictEqual(rbNeg.rows.reduce((s, r) => s + r.currentUsd, 0), 100, "행 합계 = 총액");
assert.strictEqual(rbNeg.rows.reduce((s, r) => s + r.tradeUsd, 0), 0, "순매수 0");
assert.strictEqual(rbNeg.rows.reduce((s, r) => s + r.currentPct, 0), 100, "비중 합 100%");
assert.ok(rbNeg.rows.every((r) => r.currentPct >= 0), "음의 비중이 나오면 안 된다");

/* ---- 환율 없을 때 통화 강등 (과거 사고 방지 가드) ---- */
assert.strictEqual(IQ.safeCurrency("KRW", {}), "USD", "환율 없으면 USD 로 강등");
assert.strictEqual(IQ.safeCurrency("KRW", { KRW: 1500 }), "KRW");
assert.strictEqual(IQ.safeCurrency("KRW", { KRW: 0 }), "USD", "0 환율은 무효");

console.log("calc-core: 모든 검증 통과");
