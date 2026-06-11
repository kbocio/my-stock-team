# My Stock Team 📈

**종목명만 말하면 5명의 애널리스트 에이전트가 협업해 리서치를 만들고, 디자인된 PPTX 리포트까지 자동으로 만들어 주는 Claude Code 플러그인입니다.**

> 가치·펀더멘탈 / 장기 보유 관점. 모든 데이터는 무료 공개 데이터 기반이며, 실습·학습용입니다.

---

## 설치 (2줄)

Claude Code에서 아래 두 줄을 차례로 실행하세요.

```
/plugin marketplace add kbocio/my-stock-team
/plugin install my-stock-team@my-stock-team
```

---

## 사용법

설치한 뒤, 분석하고 싶은 종목명을 그냥 말하면 됩니다.

```
삼성전자 분석해줘
```

또는 커맨드로 직접 실행할 수도 있습니다.

```
/my-stock-team:research 삼성전자
```

그러면 이런 흐름으로 진행됩니다.

```
종목명 입력
  → 4인 애널리스트 병렬 분석 (재무·차트·뉴스·리스크)
  → 검증 애널리스트가 점검 → "통과" 나올 때까지 반복
  → reports/삼성전자.pptx (디자인된 5부 리포트) 생성
```

---

## ⚠️ 사전 준비: DART API 키 (각자 발급해야 합니다)

재무·공시 분석을 담당하는 `fundamental-analyst`는 **DART OpenAPI**를 사용합니다.
**API 키는 플러그인에 포함되어 있지 않으므로, 각자 무료로 발급받아 넣어야 합니다.**

1. https://opendart.fss.or.kr 접속 → 회원가입 → **인증키 신청**(무료, 즉시 발급)
2. 프로젝트 루트에 `.env` 파일을 만들고 발급받은 키를 넣습니다.
   ```
   DART_KEY=여기에_발급받은_키
   ```
3. (선택) 데이터 라이브러리 설치:
   ```
   pip install python-pptx opendartreader finance-datareader pykrx pandas
   ```

> 키를 넣지 않으면 재무 파트가 "확인 불가"로 표기됩니다. 차트·뉴스·리스크는 키 없이도 동작합니다.

---

## 구성

| 종류 | 이름 | 역할 | 데이터 소스 |
|---|---|---|---|
| 커맨드 | `/my-stock-team:research` | 전체 협업 흐름 실행 | — |
| 에이전트 | `fundamental-analyst` | 재무·실적·공시 | DART (키 필요) |
| 에이전트 | `market-technical-analyst` | 가격·추세 | FinanceDataReader |
| 에이전트 | `news-sentiment-analyst` | 뉴스·이슈·심리 | 웹서치 |
| 에이전트 | `risk-manager` | 리스크 종합·유동성 | pykrx |
| 에이전트 | `verification-analyst` | 완성 리포트 품질 점검 | (읽기 전용) |
| 스킬 | `report-pptx` | 리서치 `.md` → 디자인된 `.pptx` | — |

---

## 가드레일 (모든 리포트에 항상 적용)

- 모든 수치에 **(출처: 데이터명, 연도/날짜)** 표기 — 출처 없는 수치는 싣지 않습니다.
- 데이터 미확보는 **"확인 불가"**, 출처 불분명한 뉴스는 **"미확인"**으로 표기합니다.
- 매수·매도·보유·목표가·비중 등 **투자 행동을 단정하지 않습니다** — 판단 근거 정리까지만.
- 본 플러그인의 모든 리포트는 **학습·연구 목적이며 투자 권유가 아닙니다.**
