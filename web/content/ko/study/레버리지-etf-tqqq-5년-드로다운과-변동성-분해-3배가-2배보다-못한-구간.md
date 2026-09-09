---
title: "레버리지 ETF TQQQ, 3배가 2배보다 못한 이유"
date: 2026-04-23
lastmod: 2026-04-23
draft: true  # [2026-09-09] 검증 실패로 비공개
reviewed: false
reviewedBy: "편집자 미검토 — AI 자동 발행"
analysis_confidence: "medium"
description: "레버리지 ETF TQQQ의 5년 드로다운 81.65%와 변동성 61.28%를 QLD·QQQ와 비교한 데이터 리서치 노트. 3배가 2배보다 못한 구간의 원인을 수치로 분해."
keywords:
  - "레버리지 ETF"
  - "TQQQ 5년 드로다운"
  - "TQQQ 변동성 분해"
  - "QLD vs TQQQ 비교"
  - "Nasdaq-100 레버리지 ETF"
  - "변동성 드래그"
  - "레버리지 ETF 리스크"
primary_keyword: "레버리지 ETF"
schema: "HowTo"
toc: true
ai_generated: true
ai_models: ["claude-sonnet-4.6"]
data_source: "yfinance"
comments: true
cover:
    image: "/images/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/fee-impact.png"
    alt: "레버리지 ETF TQQQ 5년 드로다운과 변동성 분해: 3배가 2배보다 못한 구간"
    relative: false
tags:
  - "레버리지ETF"
  - "TQQQ"
  - "드로다운"
  - "변동성"
  - "QLD"
  - "QQQ"
  - "나스닥100"
  - "미국ETF"
  - "장기투자"
  - "ETF비교"
categories:
  - "ETF 리스크 리서치"
  - "재테크"
aliases:
  - /ko/blog/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/
---
<div class="summary-box"><ul><li>2026-04-21 기준 TQQQ의 5년 총수익률은 120.40%, 연평균 CAGR은 16.57%였다.</li><li>2026-03-31 기준 TQQQ의 5년 최대낙폭은 81.65%로, QQQ의 35.12%보다 2.33배 깊었다.</li><li>5년 연환산 월간 변동성은 TQQQ 61.28%, QQQ 20.23%, QLD 40.61%로 확인됐다.</li><li>같은 5년 구간에서 QLD는 총수익률 137.48%, CAGR 18.77%로 TQQQ를 앞섰다.</li><li>배당률은 TQQQ 0.53%, QLD 0.15%, QQQ 0.43% 수준이라, 레버리지 ETF의 핵심은 현금흐름이 아니라 경로 의존성이다.</li></ul></div>

## 차트 두 장이 먼저 말하는 것

<figure class="chart-figure"><img src="/images/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/fee-impact.png" alt="ETF 수수료 차이가 장기 수익률에 미치는 영향 비교" loading="lazy" style="max-width:100%;border-radius:8px;"><figcaption>ETF 수수료 차이가 장기 수익률에 미치는 영향 비교</figcaption></figure>

첫 번째 차트는 ETF 수수료 0.05%와 1.0%의 20년 자산 격차를 보여주고, 두 번째 차트는 월 30만원 적립식에서 연 4%·7%·10%가 시간이 지나며 얼마나 크게 벌어지는지 드러낸다. TQQQ 논의에서 이 두 장은 배경이 아니다. 레버리지 ETF는 수익률 표보다 비용과 경로가 자산 곡선을 바꾸는 속도가 더 중요하다. 2020~2026 구간에서 TQQQ가 강한 상승을 보여도, 2022년형 급락 한 번이 장기 그래프를 얼마나 훼손하는지 먼저 봐야 한다.

2026-04-22 기준 TQQQ는 $59.58, 52주 범위는 $20.12~$60.69, 베타는 3.53이다. 숫자만 보면 고점 근처의 강한 추세처럼 보이지만, 같은 숫자는 반대로 말한다. 가격이 고점 근처라는 건 추세가 살아 있다는 뜻이면서 동시에 진입 시점의 낙폭 민감도가 여전히 높다는 뜻이다. 레버리지 ETF는 방향성보다 변동성의 밀도가 더 중요하다.

## 5년 숫자에서 먼저 걸러야 할 것

<figure class="chart-figure"><img src="/images/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/compound-growth.png" alt="월 30만원 적립식 투자 20년 복리 시뮬레이션" loading="lazy" style="max-width:100%;border-radius:8px;"><figcaption>월 30만원 적립식 투자 20년 복리 시뮬레이션</figcaption></figure>

시장 통설은 자주 단순하다. 3배 레버리지면 장기 수익도 3배쯤 더 좋을 것이라는 기대다. 그런데 2021~2026 실적은 그 기대를 밀어낸다. FinanceCharts 기준으로 2026-04-21 TQQQ의 5년 총수익률은 120.40%, CAGR은 16.57%였다. 같은 기간 QLD는 137.48%와 18.77%, QQQ는 95.69%와 14.16%였다. 3배 상품이 2배 상품을 이기지 못했다. 이 부분이 핵심이다. 컨센서스는 3배가 더 세다고 말하지만, 실제 5년 경로는 2배가 더 효율적이었다.

연도별로 보면 왜 그런지 더 또렷하다. TQQQ는 2022년에 -79.09%였고, 2023년에 +198.04%, 2024년에 +58.28%, 2025년에 +34.35%, 2026년 YTD는 +9.06%였다. 숫자 자체가 말해준다. 수익이 크면 끝이 아니라, 중간에 꺾이는 폭이 너무 깊으면 장기 복리의 출발점이 무너진다. QQQ는 같은 2022년에 -32.58%, 2023년에 +54.86%, 2024년에 +25.58%, 2025년에 +20.77%, 2026년 YTD +5.02%였다. 같은 Nasdaq-100 계열인데도, 경로의 폭이 완전히 다르다.

여기서 나온 비정통적 해석은 분명하다. 2021~2026 데이터만 보면 TQQQ는 QQQ의 단순 상위호환이 아니고, QLD보다도 장기 효율이 떨어지는 구간이 실제로 존재한다. 레버리지 배수 자체보다, 변동성 드래그가 수익을 갉아먹는 속도가 더 빠른 구간이 있기 때문이다. 3배 ETF가 장기 보유에서 항상 더 강하다는 이야기는, 적어도 이 5년 구간에서는 틀렸다.

## 드로다운 81.65%의 의미

YCharts 기준 TQQQ의 5년 최대낙폭은 81.65%였다. QQQ는 35.12%, QLD는 63.68%였다. 단순 비교로도 TQQQ의 낙폭은 QQQ의 2.33배, QLD의 1.28배다. 그런데 더 중요한 건 숫자 뒤에 있는 시간이다. 낙폭이 깊을수록 회복에 필요한 상승률은 비선형적으로 커진다. 50% 하락을 원상복구하려면 100% 상승이 필요하고, 80% 하락이면 400%가 필요하다. TQQQ의 -81.65%는 그냥 큰 손실이 아니라, 복구 난이도가 구조적으로 달라진 구간이다.

2022년 사례가 그 구조를 설명한다. TQQQ는 2022년에 -79.09%, QLD는 -60.52%, QQQ는 -32.58%였다. 같은 기술주 랠리 기반 ETF라도 레버리지가 붙는 순간 손실 복구 시간은 훨씬 길어진다. 2023년의 급반등이 있었기 때문에 결과적으로 2025~2026 지표가 살아났지만, 그 반등이 없었으면 2022년 손실은 훨씬 더 길게 남았을 가능성이 높다. 드로다운 국면에서 동종 ETF 대비 가장 먼저 확인해야 하는 건 ‘얼마나 빨리 다시 오르느냐’가 아니라 ‘얼마나 깊게 안 빠지느냐’다.

멘탈 관리 측면에서도 이 수치는 무시하기 어렵다. 2022년에 -79.09%가 찍히는 자산은, 적립식이라고 해도 체감 손실이 가볍지 않다. 분할매수는 평균단가를 낮출 수 있지만, 낙폭 자체를 없애지는 못한다. 레버리지 ETF에서 흔한 실수는 수익률 그래프만 보고 진입한 뒤, 실제로는 -50%~-80% 변동을 버티지 못해 중간에 계획을 끊어버리는 것이다. 그 순간 장기 수익률은 숫자가 아니라 행동에서 무너진다.

## 변동성 분해: 3배가 아니라 3겹 리스크

### 1. 레버리지 배수

2026-03-31 기준 TQQQ의 5년 연환산 월간 변동성은 61.28%였다. QQQ는 20.23%, QLD는 40.61%였다. 단순 비율로 보면 TQQQ는 QQQ의 3.03배, QLD는 2.01배 수준이다. 일일 3배 구조가 장기 월간 변동성으로도 거의 그대로 번진 셈이다. 레버리지 ETF가 위험한 이유는 단순하다. 기대수익을 3배로 생각하기 쉽지만, 변동성도 거의 3배로 늘어나기 때문이다.

### 2. 밸류에이션

펀더멘털은 더 조용하지만 무겁다. ProShares 기준 Nasdaq-100의 2026-03-31 P/E는 31.84, 배당률은 0.69%였다. QQQ의 현재 P/E는 34.13, 배당률은 0.43%였다. TQQQ 자체는 스왑과 선물 노출이 중심이라 전통적인 P/E가 의미 없다. 이 말은 곧, TQQQ의 손익은 개별 기업 실적보다 밸류에이션 압축과 확장, 그리고 지수의 일일 변동성에 더 민감하다는 뜻이다. 30배대 멀티플 구간에서 3배 일일 레버리지를 얹으면, 상승장에서는 빠르지만 조정장에서는 더 거칠다.

### 3. 뉴스 심리

2026년에는 레버리지 ETF와 옵션형 상품이 개인 투자자 중심으로 계속 주목받고 있다. 유동성은 좋다. TQQQ의 30일 중간 매수-매도 스프레드는 0.02%로 낮다. 다만 유동성과 투자 성공은 다른 문제다. 뉴스 심리는 거래를 쉽게 만들지만, 레버리지의 수학을 바꾸지는 못한다. 유입이 많아질수록 단기 탄력은 좋아질 수 있어도, 2022년 같은 급락장에서 손실이 줄어들지는 않는다. 심리가 상품을 밀어 올려도, 드로다운은 결국 가격 경로가 결정한다.

이 분석이 틀릴 수 있는 구간도 분명하다. 2023~2026처럼 저변동성 우상향이 길게 이어지면 TQQQ는 다시 2배 상품보다 강해질 수 있다. 실제로 TQQQ의 3년 총수익률은 342.39%로 QQQ의 107.12%를 크게 앞섰다. 즉, 강한 추세가 길게 지속되는 국면에서는 레버리지가 다시 우위를 만든다. 이 반례는 중요하다. TQQQ는 절대적으로 나쁜 자산이 아니라, 유리한 시장 상태가 까다로운 자산이다.

## 상품 비교표
<table><thead><tr><th>상품명</th><th>수수료</th><th>배당률</th><th>5년 총수익률</th><th>5년 CAGR</th><th>5년 Max Drawdown</th></tr></thead><tbody><tr><td>TQQQ</td><td>0.82%</td><td>0.53%</td><td>120.40%</td><td>16.57%</td><td>81.65%</td></tr><tr><td>QLD</td><td>0.95%</td><td>0.15%</td><td>137.48%</td><td>18.77%</td><td>63.68%</td></tr><tr><td>QQQ</td><td>0.18%</td><td>0.43%</td><td>95.69%</td><td>14.16%</td><td>35.12%</td></tr></tbody></table>

마크다운 빠른 비교는 아래처럼 읽으면 된다.
상품명 | 수수료 | 배당률 | 5년 수익률
TQQQ | 0.82% | 0.53% | 120.40%
QLD | 0.95% | 0.15% | 137.48%
QQQ | 0.18% | 0.43% | 95.69%
표에서 가장 눈에 띄는 건 수수료가 아니다. QLD가 0.95%로 더 비싸지만 5년 수익률은 TQQQ보다 높았다. 반대로 QQQ는 0.18%로 가장 싸지만 5년 수익률은 가장 낮았다. 이 구조는 비용만 보고 결론을 내리기 어렵다는 뜻이다. 변동성, 추세 지속성, 하락장의 깊이가 합쳐져 최종 수익을 만든다.
<aside class="scenario-box"><div class="scenario-header">💡 가상 시나리오: K씨의 2020년 시작, 월 70만원 적립식 TQQQ 관찰</div><div class="scenario-body"><p><strong>설정</strong>: 34세 서울 거주 IT 백엔드 개발자, 2020년 시작, 키움증권 해외 ETF, ISA 중개형 + IRP, 월 700000원, 환율 1,380원 가정.</p><p>월 70만원은 약 $507.25, 연 840만원은 약 $6,086.96이다. 2020~2026 누적 원금 5,040만원은 약 $36,521.74로 환산된다. TQQQ의 2026-04-21 5년 총수익률 120.40%를 단순 적용하면 원금 5,040만원은 약 1억 1,111만원 수준으로 불어난다. 다만 적립식은 한 번에 넣는 단순 계산이 아니고, 2022년 -79.09% 구간이 섞이면 결과는 크게 달라진다.</p><p>조건이 바뀌면 해석도 바뀐다. 시작 시점이 2021-03이었는지, 2022-10이었는지, 환율이 1,200원이었는지 1,500원이었는지에 따라 원화 체감 수익률은 달라진다. 같은 월 70만원이라도 변동성 장세에서는 평균단가가 방어막이 되지 않을 수 있다. 반대로 2023~2026처럼 추세가 길게 이어질 때는 적립식이 회복 속도를 키울 수 있다.</p></div><div class="scenario-footnote">K씨는 데이터를 구체화하기 위한 가상 인물입니다. 실존 인물·실제 거래가 아닙니다.</div></aside>

<p class="iq-tool-cta">같은 금액을 적립식으로 넣었다면 <a href="/ko/tools/dca-calculator/"><strong>적립식 투자 계산기</strong></a>를 이용하세요.</p>

## 자주 묻는 질문

**Q1. TQQQ를 5년 이상 들고 있으면 왜 수익률이 생각보다 덜 강하게 나오나?**
A1. 2021~2026 구간에서 TQQQ의 5년 총수익률은 120.40%였지만, 2022년 -79.09%가 중간에 끼었다. 일일 3배 구조는 상승도 키우지만 하락도 키워서, 변동성이 큰 구간에서는 복리 효율이 깎인다.

**Q2. 5년 최대낙폭 81.65%는 어느 정도 심각한 수치인가?**
A2. QQQ의 35.12%와 비교하면 2.33배 깊다. 80% 이상 낙폭은 회복에 400% 이상의 상승이 필요해진다는 뜻이라, 단순히 큰 변동이 아니라 복구 난이도가 다른 자산에 가깝다.

**Q3. QLD가 TQQQ보다 나았던 이유는 뭐였나?**
A3. 2026-04-21 기준 QLD의 5년 총수익률은 137.48%, CAGR은 18.77%였다. TQQQ는 120.40%와 16.57%였다. 3배가 2배보다 더 잘 나와야 할 것 같지만, 2021~2026은 변동성 드래그가 더 강했던 구간이었다.

**Q4. 배당률이 낮은데도 TQQQ를 보는 이유가 있나?**
A4. TQQQ의 배당률 0.53%는 부차적이다. 이 상품은 배당을 받는 자산이 아니라 Nasdaq-100의 일일 움직임을 증폭시키는 구조다. 현금흐름보다 추세 추종과 가격 탄력에 더 가깝다.

**Q5. 3배 레버리지 ETF는 어떤 구간에서 불리해지나?**
A5. 2022년처럼 급락과 급반등이 반복되는 고변동 구간에서 불리해진다. 반대로 2023~2026처럼 추세가 길게 이어지면 다시 유리해질 수 있다. 그래서 장기 보유의 핵심은 자산이 아니라 시장 레짐을 맞추는 데 있다.

정보 제공 목적의 리서치 노트다. 자본시장법상 투자 판단은 개별 상황과 위험 감내 범위에 따라 달라진다. 2026년 기준 TQQQ는 분명 강한 모멘텀을 갖고 있지만, 5년 드로다운 81.65%와 연환산 변동성 61.28%는 그 대가가 싸지 않다는 걸 보여준다. 이래서 이걸 선택한다면 TQQQ가 아니라 QLD 쪽이다. 5년 숫자만 놓고 보면 3배가 아니라 2배가 더 효율적이었다.

데이터 링크: [ProShares TQQQ](https://www.proshares.com/our-etfs/leveraged-and-inverse/tqqq), [ProShares QLD](https://www.proshares.com/our-etfs/leveraged-and-inverse/qld), [StockAnalysis TQQQ](https://www.stockanalysis.com/etf/tqqq/), [StockAnalysis QQQ](https://www.stockanalysis.com/etf/qqq/), [YCharts TQQQ drawdown](https://ycharts.com/companies/TQQQ/max_drawdown_5y), [YCharts QLD drawdown](https://ycharts.com/companies/QLD/max_drawdown_5y), [YCharts QQQ drawdown](https://ycharts.com/companies/QQQ/max_drawdown_5y), [FinanceCharts TQQQ total return](https://www.financecharts.com/etfs/TQQQ/growth/total-return), [FinanceCharts QLD total return](https://www.financecharts.com/etfs/QLD/growth/total-return), [FinanceCharts QQQ total return](https://www.financecharts.com/etfs/QQQ/growth/total-return)

<div class="disclaimer" style="font-size:0.85em;color:#666;border-top:1px solid #eee;padding-top:1em;margin-top:2em;">본 콘텐츠는 개인 경험과 공개 데이터를 바탕으로 한 정보 공유이며, 특정 금융상품의 매수·매도 권유가 아닙니다. 모든 투자 결정과 책임은 본인에게 있습니다.</div>

> 본 글은 정보 제공 목적이며 투자 권유가 아닙니다. 투자 결정은 본인 책임입니다.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Article",
  "headline": "레버리지 ETF TQQQ 5년 드로다운과 변동성 분해: 3배가 2배보다 못한 구간",
  "description": "레버리지 ETF TQQQ의 5년 드로다운 81.65%와 변동성 61.28%를 QLD·QQQ와 비교한 데이터 리서치 노트.",
  "datePublished": "2026-04-23",
  "dateModified": "2026-04-23",
  "author": {
    "@type": "Organization",
    "name": "InvestIQs Research",
    "url": "https://investiqs.net/ko/about/"
  },
  "publisher": {
    "@type": "Organization",
    "name": "InvestIQs",
    "url": "https://investiqs.net/"
  },
  "mainEntityOfPage": {
    "@type": "WebPage",
    "@id": "https://investiqs.net/ko/blog/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/"
  },
  "image": "https://investiqs.net/images/레버리지-etf-tqqq-5년-드로다운과-변동성-분해-3배가-2배보다-못한-구간/fee-impact.png"
}
</script>

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {
      "@type": "Question",
      "name": "TQQQ를 5년 이상 들고 있으면 왜 수익률이 생각보다 덜 강하게 나오나?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "2021~2026 구간에서 TQQQ의 5년 총수익률은 120.40%였고, 2022년 -79.09%가 중간에 끼었다. 일일 3배 구조는 상승도 키우지만 하락도 키워서 변동성이 큰 구간에서는 복리 효율이 깎인다."
      }
    },
    {
      "@type": "Question",
      "name": "5년 최대낙폭 81.65%는 어느 정도 심각한 수치인가?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "QQQ의 35.12%와 비교하면 2.33배 깊다. 80% 이상 낙폭은 회복에 400% 이상의 상승이 필요해지는 구간이라, 단순한 큰 변동이 아니라 복구 난이도가 다른 자산에 가깝다."
      }
    },
    {
      "@type": "Question",
      "name": "QLD가 TQQQ보다 나았던 이유는 뭐였나?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "2026-04-21 기준 QLD의 5년 총수익률은 137.48%, CAGR은 18.77%였다. TQQQ는 120.40%와 16.57%였다. 3배가 2배보다 더 잘 나와야 할 것 같지만, 2021~2026은 변동성 드래그가 더 강했던 구간이었다."
      }
    },
    {
      "@type": "Question",
      "name": "배당률이 낮은데도 TQQQ를 보는 이유가 있나?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "TQQQ의 배당률 0.53%는 부차적이다. 이 상품은 배당을 받는 자산이 아니라 Nasdaq-100의 일일 움직임을 증폭시키는 구조다. 현금흐름보다 추세 추종과 가격 탄력에 더 가깝다."
      }
    },
    {
      "@type": "Question",
      "name": "3배 레버리지 ETF는 어떤 구간에서 불리해지나?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "2022년처럼 급락과 급반등이 반복되는 고변동 구간에서 불리해진다. 반대로 2023~2026처럼 추세가 길게 이어지면 다시 유리해질 수 있다. 그래서 장기 보유의 핵심은 자산이 아니라 시장 레짐을 맞추는 데 있다."
      }
    }
  ]
}
</script>
