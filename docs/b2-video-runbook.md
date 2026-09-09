# B2 런북 — 원고 → 세로형 자막 영상 3편

판매 페이지: `/ko/services/video/`. 렌더러: `auto_publisher/render_script.py`.
LLM·업로드·차트 없음. 원고를 그대로 읽는다.

## 0. TTS 라이선스 (첫 유료 납품 전 오너 결정)

`video_tts.py` 는 **edge-tts** 를 쓴다. Microsoft Edge 의 비공식 클라이언트이며 상업 이용 라이선스가 없다.
첫 **유료** 납품 전에 Azure Speech(같은 `ko-KR-InJoonNeural` 음성, 종량제)로 바꿔야 한다.
`synthesize_tts_with_srt` 옆에 Azure SDK 로 ~30줄짜리 형제 함수를 두고 `render_script._tts` 만 바꾸면 된다.
이건 오너 결정 사항 — 결정 전엔 무료 샘플만.

## 1. 인테이크 체크리스트

```bash
# 편당 ≤280자 (공백 포함). 하나라도 넘으면 견적 전에 회신.
for f in 01.txt 02.txt 03.txt; do printf '%s ' "$f"; tr -d '\n' < "$f" | wc -m; done
```

- [ ] 원고 3편 모두 ≤280자
- [ ] 브랜드명 ≤12자 (좌상단 accent 에 들어간다. 길면 잘림)
- [ ] 모든 문장이 `.` `!` `?` 로 끝남 (문장 = 카드. 안 끝나면 카드가 통째로 한 장)
- [ ] 숫자·약어가 읽히는 대로 써 있음 (TTS 가 그대로 읽는다 — "25분" OK, "Q3" 는 "큐삼")
- [ ] 고객 자료(이미지·음원·로고) 미수령 확인 — 받아도 안 넣는다
- [ ] 견적 메일에 "원고 내용의 권리·책임은 고객" 문구 포함

## 2. 명령

```bash
cd ~/ocstorage/workspace/nichproject
nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader   # 다른 렌더 안 도는지
JOB=work/b2/$(date +%Y%m%d)_<brand>; mkdir -p $JOB
for i in 01 02 03; do
  venv/bin/python3 -m auto_publisher.render_script --text $JOB/$i.txt --out $JOB/$i --brand "<브랜드명>" --max-sec 60 \
    2> $JOB/$i.log | tee $JOB/$i.json
done
```

종료 코드 0 + 마지막 줄 JSON `"ok": true` 여야 한다. 음성이 60초를 넘으면 스크립트가 한국어 메시지로 종료 — 자르지 말고 고객에게 회신.

## 3. QA (편당)

- [ ] JSON `ok: true`, `issues: []`
- [ ] `tts_sec` ≤ 60, `mp4_sec` 가 `tts_sec` ±10% (JSON 이 이미 검사하지만 눈으로 한 번)
- [ ] `clip.srt` 마지막 큐 텍스트 == 원고 마지막 문장 (TTS 가 끝을 삼키지 않았는지)
- [ ] 플레이어로 3곳 스크럽: 처음 / 쉼표 있는 문장 / 마지막 카드 — 자막에 `،`(아랍 쉼표) 없고, 자막·음성 동기
- [ ] 브랜드명이 좌상단에 보임
- [ ] 로그에 `intro.mp4`, `InvestIQs`, `AI 생성` 없음: `grep -c "intro.mp4\|InvestIQs\|AI 생성" $JOB/*.log` → 전부 0

```bash
for i in 01 02 03; do ffprobe -v error -select_streams v -show_entries stream=codec_name,width,height -of csv=p=0 $JOB/$i/clip.mp4; done
# 기대: h264,1080,1920 ×3
```

## 4. 포장

```
YYYYMMDD_<brand>_shorts3.zip
├── 01.mp4  01.srt
├── 02.mp4  02.srt
├── 03.mp4  03.srt
└── README.txt
```

README.txt 내용:
```
스펙: H.264 + AAC, 1080×1920, 편당 60초 이하. srt 는 플랫폼 자막 업로드용.
수정: 1회 (오탈자·브랜드명·카드 텍스트). 새 원고는 새 주문.
AI 음성 고지: 나레이션은 AI 합성 음성입니다. 플랫폼 정책상 AI 생성 콘텐츠 표시가 필요할 수 있으며, 표시는 게시자가 합니다.
```

```bash
cd $JOB && for i in 01 02 03; do cp $i/clip.mp4 $i.mp4; cp $i/clip.srt $i.srt; done
zip $(basename $JOB)_shorts3.zip 0?.mp4 0?.srt README.txt
```
Drive 에 올리고 "링크가 있는 모든 사용자 — 뷰어" 로 공유. 링크를 납품 메일에.

## 5. 시간 예산

| 단계 | 목표(분) |
|---|---|
| 인테이크 (길이 검사·회신) | 10 |
| 렌더 3편 (GPU) | 6 |
| QA 3편 | 15 |
| 포장·업로드·메일 | 10 |
| **합계** | **≈45** |
| 수정 1회 | ≤15 |

실측 기록 (주문마다 한 줄 추가. 45분을 계속 넘기면 가격 또는 절차를 바꾼다):

| 날짜 | 브랜드 | 인테이크 | 렌더 | QA | 포장 | 합계 | 수정 | 메모 |
|---|---|---|---|---|---|---|---|---|
| | | | | | | | | |

## 6. 회신 템플릿

**견적**
```
제목: [영상 주문] 견적 및 입금 안내 — <브랜드명>

원고 3편 확인했습니다 (각 NNN / NNN / NNN 자, 모두 280자 이내).
금액: 49,000원 (3편, 테스트 가격)
입금: <은행> <계좌> (예금주 <이름>)
증빙: 개인(비사업자) 판매로 세금계산서·현금영수증 발행 불가. (사업자 고객은 지급 시 원천징수 후 입금할 수 있음 — 그 경우 입금액이 달라지니 회신에서 미리 안내)
납품: 입금 확인 후 영업일 2일 이내, Drive 링크로 전달.
수정: 1회 (오탈자·브랜드명·카드 텍스트).
원고 내용에 대한 권리와 책임은 주문자에게 있습니다.
```

**납품**
```
제목: [영상 납품] <브랜드명> — 3편

Drive 링크: <URL>
내용: 01~03.mp4 (H.264+AAC, 1080×1920, 각 NN초) + srt 3개 + README.
수정 요청은 이 메일에 회신으로, 편 번호와 바꿀 문구를 적어 주세요 (1회).
나레이션은 AI 합성 음성이며, 플랫폼 게시 시 AI 생성 표시는 게시자가 하셔야 합니다.
```
