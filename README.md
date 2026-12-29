# 🎬 보는곳 찾기 — 로컬 시안 (프로토타입)

스포츠 경기·영화·드라마를 검색하면 **한국에서 어디서 볼 수 있는지**(무료 우선) 보여 주는 단일 페이지 앱입니다.
영상은 직접 재생하지 않고 각 서비스의 **공식 페이지로만 이동**합니다. 불법 스트리밍 링크는 하나도 넣지 않았습니다.

> 이 폴더는 로컬 시안입니다. GitHub 푸시·Pages 배포는 하지 않았습니다.

## 실행

```bash
cd work/watch-finder
python3 -m http.server 8765
# 브라우저에서 http://127.0.0.1:8765/index.html
```

`index.html` 을 파일로 바로 두 번 클릭해 열어도 됩니다(file:// 에서는 fetch 대신 같은 내용의 `data/*.js` 폴백을 읽습니다).

## 파일

| 경로 | 설명 |
|---|---|
| `index.html` | 단일 페이지 앱. CSS·JS 모두 인라인, 외부 스크립트/CSS 0개. 모바일 우선 + 하단 탭 3개(오늘 무료 / 스포츠 일정 / 영화·드라마), 라이트/다크(기기 설정 따름 + 토글) |
| `data/sports.json` | 스포츠 일정 430경기 (2026-12-29 ~ 2027-01-11, KST) + 무료/유료/미확인 분류 |
| `data/titles.json` | 한국(KR) 인기 영화 40 + TV 프로그램(시리즈) 40 = 80편, 시청처(offer) 포함 |
| `data/sports.js`, `data/titles.js` | file:// 열기용 폴백(`window.__WF_*`) — JSON과 같은 내용 |
| `data/raw/naver_schedule_raw.json` | 네이버 스포츠 일정 API 응답(457건)에서 필요한 필드만 추린 원본 |
| `scripts/collect_sports.py` | 네이버 스포츠 일정 API 수집 (이 환경에서는 차단 → `--api-json` 으로 원문 변환 가능) |
| `scripts/build_sports.py` | 원본 → `data/sports.json` (무료/유료 분류 규칙과 근거가 주석으로 들어 있음) |
| `scripts/collect_movies.py` | JustWatch 공개 GraphQL 로 영화·드라마 수집 (기본 경로) |
| `scripts/collect_movies_html.py` | JustWatch 웹페이지 HTML 안의 데이터로 수집 (429 제한을 피하는 대체 경로 — 이번 데이터는 이걸로 받음) |
| `scripts/make_file_fallbacks.py` | `data/*.json` → `data/*.js` 폴백 생성 |
| `scripts/screenshot.py` | Playwright(Chromium) 검증·스크린샷 (1280/390, 라이트/다크, 콘솔 에러·가로 넘침·깨진 이미지 검사) |
| `scripts/verify_live_search_ui.py` | 실시간 검색 화면 코드 경로 검증 — 11:48 KST 에 실제로 받아 둔 JustWatch 응답(`data/raw/justwatch_title_interstellar_20261229.json`)을 Playwright 요청 가로채기로 돌려 검색 결과 렌더링만 확인 |

## 데이터 출처와 한계

### 스포츠 — 네이버 스포츠 일정 API
- `https://api-gw.sports.naver.com/schedule/games?fields=all&fromDate=2026-12-29&toDate=2027-01-11&size=500`
- 2026-12-29 11:45 KST 수집, 457건 중 방송 프로그램(토크·분석) 27건을 빼고 430경기.
- **이 환경(해외 IP)에서는 api-gw 가 응답을 주지 않았습니다**(TLS 연결은 되지만 본문이 오지 않음).
  한국 IP의 브라우저 세션으로 같은 URL을 열어 받은 응답을 `data/raw/naver_schedule_raw.json` 으로 옮겼습니다.
- 날짜 파라미터는 `fromDate` / `toDate` 입니다(`from`/`to` 는 무시되고 오늘 하루만 돌아옴 — 확인함).

**무료/유료 기준** (`scripts/build_sports.py` 머리말 주석에 근거 포함)
- **무료(확인됨)**: 네이버 스포츠 일정 응답에 그 경기의 무료 생중계가 붙은 경우
  (`hasLiveStream` / `liveList` 채널명 예: KBSN스포츠 / `chzzkLive` = 네이버가 치지직으로 내보내는 무료 중계).
  → V리그 남자·여자부, WKBL, 한국바둑리그, KBSN 배구 프로그램. 네이버 스포츠 앱/웹에서 무료 시청.
- **유료(중계권 공개 발표로 확인)**: EPL·챔피언십·FA컵·라리가·분데스리가·리그1·코파델레이·에레디비시·NBA → 쿠팡플레이(스포츠 패스),
  세리에A → SPOTV NOW, KBL → TVING.
  (쿠팡 뉴스룸 2025-03-24·2026-10-20, SPOTV 공지 2026-08-14, 미디어펜 2026-09-22, CJ ENM 2024-06-27, 온에어 정리 2026-12-06)
- **중계처 미확인**: 사우디·포르투갈·스코틀랜드·쿠프 드 프랑스·아시안컵·H리그·KBL D리그 등 — 유료/무료 단정하지 않음.
  (2027 AFC 아시안컵은 2027-12 로 연기 발표된 상태라 1월 초 편성의 중계처를 확인하지 못함)
- 편성·중계권은 바뀔 수 있으므로 화면에도 “경기 전 공식 편성표 확인” 안내를 둡니다.
- 네이버는 가까운 경기에만 치지직 중계 링크를 붙여 줍니다. 같은 리그의 먼 날짜 경기(13경기: V리그·WKBL 1월 5일 이후)는 아직 편성이 없어
  “중계처 미확인 · 같은 리그 다른 경기는 네이버·치지직 무료(편성 전)” 로 표시합니다.

### 영화·드라마 — JustWatch (KR)
- JustWatch 공개 GraphQL(`apis.justwatch.com/graphql`, country=KR, language=ko)이 기본 경로.
- 다만 짧은 시간에 상세 요청을 여러 번 보내면 IP 단위 **429**가 떠서(실제로 겪음), 이번 데이터는
  `www.justwatch.com/kr/영화` · `www.justwatch.com/kr/TV-프로그램` 페이지 안의 `__NUXT_DATA__`(서버 렌더 데이터)에서
  작품 80편과 각 상세 페이지의 **한국(KR) 시청처만** 추렸습니다(`collect_movies_html.py`).
  페이지의 offer 질의가 해외 서비스도 섞어 주기 때문에 `offer.country == "KR"` 로 걸렀고, JustWatch 자사 베타 채널과
  극장(CINEMA)·FAST 는 뺐습니다.
- 화면의 “검색” 버튼은 브라우저에서 JustWatch GraphQL 로 **실시간 검색**(API 키 없음)을 합니다.
  이 테스트 환경은 429 상태여서 성공 화면을 캡처하지 못했지만, 같은 질의가 정상일 때는 KR 시청처까지 돌아오는 것을 확인했습니다.
- 영화·드라마 제목 검색은 ① 미리 받아 둔 80편에서 즉시 거르고 ② “검색”을 누르면 JustWatch 실시간 검색 결과를 추가로 보여 줍니다.

## 공개 배포 시 필요한 것
- TMDB 무료 API 키(선택): 한국어 작품 정보·포스터·평점의 안정적 원천. 지금은 키 없이 JustWatch 만 사용.
- 정기 갱신: GitHub Actions 등에서 `collect_sports.py` → `build_sports.py`, `collect_movies_html.py`(또는 GraphQL) → `make_file_fallbacks.py`.
  단, 네이버 api-gw 는 해외 IP 에서 막힐 수 있어 한국 네트워크에서 도는 크론이 안전합니다.
- JustWatch 는 비공식 공개 엔드포인트라 약관·차단 정책을 확인해야 합니다.
