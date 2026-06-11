# My Stock Team (Claude Code 플러그인)

종목명을 입력하면 **5인 애널리스트 에이전트가 협업**해 가치·펀더멘탈 리서치를 만들고,
**검증**을 거쳐 **디자인된 PPTX 리포트**로 내보내는 Claude Code 플러그인입니다.

## 구성

| 종류 | 이름 | 역할 |
|---|---|---|
| 커맨드 | `/my-stock-team:research [종목명]` | 전체 협업 흐름 실행(분석→종합→검증→PPTX) |
| 에이전트 | `fundamental-analyst` | 재무·실적·공시 (DART) |
| 에이전트 | `market-technical-analyst` | 가격·추세 (FinanceDataReader) |
| 에이전트 | `news-sentiment-analyst` | 뉴스·이슈·심리 (웹서치) |
| 에이전트 | `risk-manager` | 리스크 종합·유동성/규모 (pykrx) |
| 에이전트 | `verification-analyst` | 완성 리포트 품질 점검(읽기 전용)·통과/보류 |
| 스킬 | `report-pptx` | 리서치 `.md` → 디자인된 `.pptx` |

## 설치

이 폴더가 곧 플러그인이자 마켓플레이스입니다.

```
# 마켓플레이스 등록 (이 저장소/폴더를 가리킴)
/plugin marketplace add <이 폴더 경로 또는 깃 저장소>

# 플러그인 설치
/plugin install my-stock-team@my-stock-team-marketplace
```

설치 후 `/my-stock-team:research 삼성전자` 처럼 사용합니다.

## 사전 준비 (사용자 환경)

플러그인에는 **비밀값이 포함되어 있지 않습니다.** 각자 환경에 직접 설정하세요.

- **DART_KEY** — `fundamental-analyst`가 DART OpenAPI 인증에 사용합니다. 프로젝트
  `.env`에 `DART_KEY=발급받은키` 형태로 두세요. (무료 발급: opendart.fss.or.kr)
- **Python 패키지** — `pip install python-pptx opendartreader finance-datareader pykrx pandas`
- 한글 폰트 **맑은 고딕**(Windows 기본 제공) — PPTX 글자 깨짐 방지를 위해 사용합니다.

## 산출물·가드레일

- 리포트는 **5부 구성**(표지·재무·차트·리스크·종합의견), 다년치(가능하면 5개년) 추세.
- 모든 수치에 **(출처: 데이터명, 연도/날짜)** 표기, 출처 없는 수치 금지.
- 미확보 데이터는 "확인 불가", 출처 불분명 뉴스는 "미확인".
- 매수·매도·보유·목표가·비중 등 **투자 행동 단정 금지** — 판단 근거 정리까지만.
- 모든 리포트는 학습·연구 목적이며 투자 권유가 아닙니다.
