/* 금융소득 기준선 점검기 자체 점검.
   실행: node assets/js/tools/financial-income-threshold.test.js
   특히 "피부양자 자격을 단정하지 않는다"는 설계 의도가 지켜지는지 확인한다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const SRC = path.join(__dirname, "financial-income-threshold.js");

function makeEl(id) {
  return { id, value: "", textContent: "", hidden: true, addEventListener() {} };
}

function run({ dividend, interest, other }) {
  const els = {};
  const ids = [
    "iq-fit", "iq-fit-dividend", "iq-fit-interest", "iq-fit-other", "iq-fit-result",
    "iq-fit-res-financial", "iq-fit-res-comp", "iq-fit-res-withheld",
    "iq-fit-row-all", "iq-fit-row-room", "iq-fit-row-dependent",
    "iq-fit-note", "iq-fit-calc", "iq-fit-reset", "iq-fit-share",
  ];
  ids.forEach((id) => (els[id] = makeEl(id)));
  els["iq-fit"].getAttribute = () => null;
  els["iq-fit-dividend"].value = String(dividend);
  els["iq-fit-interest"].value = String(interest);
  els["iq-fit-other"].value = String(other);

  const sandbox = {
    document: { getElementById: (id) => els[id] || null },
    window: {
      IQ: {
        num: (v, fb) => (Number.isFinite(parseFloat(v)) ? parseFloat(v) : fb),
        formatMoney: (n) => String(Math.round(n)),
        save() {},
        load: () => null,
        readParams: () => ({}),
        copyShare() {},
      },
    },
  };
  sandbox.window.document = sandbox.document;

  const vm = require("vm");
  vm.runInContext(fs.readFileSync(SRC, "utf8"), vm.createContext(sandbox));

  return {
    financial: Number(els["iq-fit-res-financial"].textContent),
    comp: els["iq-fit-res-comp"].textContent,
    withheld: Number(els["iq-fit-res-withheld"].textContent),
    all: Number(els["iq-fit-row-all"].textContent),
    room: Number(els["iq-fit-row-room"].textContent),
    dependent: els["iq-fit-row-dependent"].textContent,
    note: els["iq-fit-note"].textContent,
  };
}

/* 배당 500만 + 이자 100만 = 600만. 기준선 한참 아래 */
let r = run({ dividend: 500, interest: 100, other: 0 });
assert.strictEqual(r.financial, 6_000_000);
assert.strictEqual(r.comp, "이하");
assert.strictEqual(r.withheld, 770_000, "배당 500만의 15.4%");
assert.strictEqual(r.room, 14_000_000);
assert.strictEqual(r.dependent, "기준선 이하");

/* 금융소득 2,000만원 초과 → 종합과세 */
r = run({ dividend: 1500, interest: 600, other: 0 });
assert.strictEqual(r.financial, 21_000_000);
assert.strictEqual(r.comp, "초과");
assert.strictEqual(r.room, 0);
assert.ok(/종합소득세를 신고/.test(r.note));

/* 경계값: 정확히 2,000만원은 초과가 아니다 */
r = run({ dividend: 1500, interest: 500, other: 0 });
assert.strictEqual(r.financial, 20_000_000);
assert.strictEqual(r.comp, "이하");

/* 금융소득은 적지만 다른 소득이 커서 피부양자 기준선을 넘는 경우 —
   금융소득 기준과 피부양자 기준이 서로 다른 축임을 확인 */
r = run({ dividend: 300, interest: 0, other: 1900 });
assert.strictEqual(r.comp, "이하", "금융소득은 3백만원뿐");
assert.strictEqual(r.all, 22_000_000);
assert.strictEqual(r.dependent, "기준선 초과 — 확인 필요");

/* 설계 의도: 어떤 입력에서도 자격을 단정하지 않고 공단 확인을 안내한다 */
[
  { dividend: 0, interest: 0, other: 0 },
  { dividend: 300, interest: 0, other: 1900 },
  { dividend: 5000, interest: 5000, other: 5000 },
].forEach((input) => {
  const out = run(input);
  assert.ok(/공단/.test(out.note), "공단 확인 안내가 항상 있어야 한다: " + JSON.stringify(input));
  assert.ok(!/탈락합니다|유지됩니다/.test(out.note), "자격을 단정하면 안 된다: " + JSON.stringify(input));
});

console.log("financial-income-threshold: 모든 검증 통과");
