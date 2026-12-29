#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
스포츠 일정 원본(raw) -> data/sports.json 변환 + 무료/유료 분류

원본: data/raw/naver_schedule_raw.json
  - 네이버 스포츠 일정 API(api-gw.sports.naver.com/schedule/games?fields=all&fromDate=..&toDate=..&size=500)
    응답 457건(2026-12-29 ~ 2027-01-11)을 필요한 필드만 줄여 저장한 배열.
  - 배열 컬럼:
    [0] gameId, [1] gameDate, [2] HH:MM(KST), [3] superCategoryId, [4] categoryId, [5] categoryName,
    [6] homeTeamName, [7] awayTeamName, [8] title, [9] statusCode, [10] free신호(0/1),
    [11] liveList streamTitle 목록('|' 구분), [12] chzzkLive 있음(0/1), [13] scheduledTv(0/1),
    [14] manualRelayUrl 있음('M'), [15] gameOnAir(0/1)

무료/유료 판단 기준 (코드에 근거를 남긴다)
  A. 무료 (네이버 데이터로 확인됨) — 네이버 스포츠 일정 응답에 그 경기의 무료 생중계가 붙어 있을 때
     · hasLiveStream/liveList(채널명 예: KBSN스포츠) 또는 chzzkLive(네이버 스포츠가 치지직 채널로 내보내는 무료 중계)가 있으면
       [10]/[11]/[12] 가 1이 된다. 네이버 스포츠·치지직 시청은 무료(네이버 로그인만 필요).
     · 예: V리그 남자부·여자부(kovo/wkovo), WKBL(여자프로농구 wkbl), 한국바둑리그(baduk), KBSN스포츠 배구 프로그램(volleyballetc).
  B. 유료 (리그별 국내 중계권 — 공개 발표로 확인한 것만 이름을 적는다)
     · epl/england2/facup → 쿠팡플레이 (스포츠 패스): 2025/26~2027/28 EPL 한국 중계권 Coupang,
       쿠팡 뉴스룸 2025-03-24 "EFL 챔피언십·FA컵·카라바오컵·커뮤니티 실드 이어 프리미어리그까지".
     · primera(라리가)/bundesliga(분데스리가)/ligue1(리그 1) → 쿠팡플레이: 쿠팡 뉴스룸 2025-03-24 "유럽 주요 4개 리그 모두 중계",
       온에어 바로보기 정리(2026-12-06): 분데스리가 전 경기 독점, 라리가·리그1 쿠팡플레이 편성.
     · copadelrey(코파 델 레이)/eredivisie(에레디비시) → 쿠팡플레이: 온에어 바로보기 정리(2026-12-06),
       쿠팡플레이 스포츠 패스 페이지 기준.
     · seria(세리에 A) → SPOTV NOW: SPOTV 공지 2026-08-14 "26-27 세리에A 주요 경기 독점 생중계 SPOTV Prime·SPOTV NOW".
     · nba → 쿠팡플레이 (스포츠 패스): 쿠팡 뉴스룸 2026-10-20 "2026-27 NBA 쿠팡플레이 생중계".
     · kbl → TVING: 미디어펜 2026-09-22 "티빙, 2026-2027 KCC 프로농구 전 경기 OTT 단독 생중계",
       CJ ENM 2024-06-27 (2024-25~2027-28 KBL 중계권, tvN SPORTS·TVING).
  C. 그 밖 — 국내 중계처를 공개 자료로 확인하지 못한 리그(사우디·포르투갈·스코틀랜드·쿠프 드 프랑스·아시안컵·H리그·KBL D리그 등)는
     "중계처 미확인"으로 두고 유료/무료 어느 쪽으로도 단정하지 않는다. (지어내지 않기)
     · 아시안컵: 2027 AFC 아시안컵은 2027-12로 연기 발표(AFC 2026-11-03)돼, 1월 초 편성 경기의 중계처는 확인하지 못함.
  D. '기타' 토크·분석 프로그램(etc, kbaseballetc, basketballetc, kfootballetc, wbaseballetc, wfootballetc)은
     경기가 아니라 방송 프로그램이라 일정에서 뺀다. (단 '배구기타'는 KBSN스포츠 실제 중계가 있어 남긴다.)
"""
import json
import os
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw", "naver_schedule_raw.json")
OUT = os.path.join(ROOT, "data", "sports.json")
KST = timezone(timedelta(hours=9))

# 경기가 아닌 토크/분석 프로그램 카테고리
EXCLUDED_CATEGORIES = {"etc", "kbaseballetc", "basketballetc", "kfootballetc", "wbaseballetc", "wfootballetc"}

PLATFORMS = {
    "coupang": {"platform": "쿠팡플레이", "plan": "스포츠 패스 가입 필요", "url": "https://www.coupangplay.com/"},
    "spotvnow": {"platform": "SPOTV NOW", "plan": "유료 구독", "url": "https://www.spotvnow.co.kr/"},
    "tving": {"platform": "TVING", "plan": "유료 구독", "url": "https://www.tving.com/"},
}

# 리그별 국내 중계권 (공개 발표로 확인한 것만)
LEAGUE_RIGHTS = {
    "epl": ("coupang", "쿠팡 뉴스룸 2025-03-24 · PL 2025/26~2027/28 한국 중계권 Coupang"),
    "england2": ("coupang", "쿠팡 뉴스룸 2025-03-24 (EFL 챔피언십)"),
    "facup": ("coupang", "쿠팡 뉴스룸 2025-03-24 (FA컵)"),
    "primera": ("coupang", "쿠팡 뉴스룸 2025-03-24 (유럽 4대 리그) · 온에어 정리 2026-12-06"),
    "bundesliga": ("coupang", "쿠팡 뉴스룸 2025-03-24 · 온에어 정리 2026-12-06 (전 경기 독점)"),
    "ligue1": ("coupang", "쿠팡 뉴스룸 2025-03-24 (유럽 4대 리그) · 온에어 정리 2026-12-06"),
    "copadelrey": ("coupang", "온에어 정리 2026-12-06 (쿠팡플레이 공식 페이지 기준)"),
    "eredivisie": ("coupang", "온에어 정리 2026-12-06 (쿠팡플레이 공식 페이지 기준)"),
    "seria": ("spotvnow", "SPOTV 공지 2026-08-14 (26-27 세리에A SPOTV Prime·SPOTV NOW)"),
    "nba": ("coupang", "쿠팡 뉴스룸 2026-10-20 (2026-27 NBA 쿠팡플레이)"),
    "kbl": ("tving", "미디어펜 2026-09-22 (티빙 KBL OTT 단독 생중계) · CJ ENM 2024-06-27"),
}

SPORT_LABEL = {"football": "축구", "basketball": "농구", "volleyball": "배구", "baseball": "야구", "general": "기타"}

# 특정 리그의 표시 이름 보정 (네이버 categoryName 그대로 쓰되, 일부는 덧붙임)
LEAGUE_DISPLAY = {
    "kovo": "V리그 남자부",
    "wkovo": "V리그 여자부",
    "wkbl": "WKBL 여자프로농구",
    "kbl": "KBL 프로농구",
    "baduk": "한국바둑리그·기전",
    "volleyballetc": "배구 프로그램 (KBSN)",
    "koha": "H리그 남자부",
    "wkoha": "H리그 여자부",
    "dleague": "KBL D리그",
}


def build():
    raw = json.load(open(RAW, encoding="utf-8"))
    games = []
    leagues = {}
    for r in raw:
        (gid, date, hm, sport, lid, cname, home, away, title, status, free_sig,
         live_names, chzzk, sched_tv, relay, on_air) = r
        if lid in EXCLUDED_CATEGORIES:
            continue
        lname = LEAGUE_DISPLAY.get(lid, cname)
        live = [x for x in (live_names or "").split("|") if x]
        naver_url = "https://m.sports.naver.com/game/%s" % gid
        g = {
            "id": gid, "date": date, "time": hm, "ts": "%sT%s:00+09:00" % (date, hm),
            "sport": sport, "sportLabel": SPORT_LABEL.get(sport, "기타"),
            "leagueId": lid, "league": lname,
            "home": home or "", "away": away or "", "title": title or "",
            "status": status,
            "naverUrl": naver_url,
        }
        if free_sig:
            # A. 네이버 스포츠/치지직에서 무료 생중계가 붙어 있는 경기
            chans = live[:] if live else (["네이버 스포츠"] + (["치지직"] if chzzk else []))
            g["free"] = True
            g["watch"] = {
                "type": "free", "label": "무료", "via": " · ".join(chans),
                "platform": (" · ".join(chans)), "url": naver_url,
                "note": "네이버 스포츠 앱/웹에서 무료 시청" if chzzk else "네이버 스포츠에서 무료 중계",
            }
        elif lid in LEAGUE_RIGHTS:
            pk, src = LEAGUE_RIGHTS[lid]
            p = PLATFORMS[pk]
            g["free"] = False
            g["watch"] = {
                "type": "paid", "label": "유료", "platform": p["platform"], "plan": p["plan"],
                "url": p["url"], "note": "%s · %s" % (p["platform"], p["plan"]), "source": src,
            }
        else:
            g["free"] = False
            g["watch"] = {
                "type": "unknown", "label": "중계처 미확인", "platform": "", "plan": "",
                "url": naver_url, "note": "국내 중계처를 확인하지 못했어요 · 네이버 스포츠에서 일정 확인",
            }
        games.append(g)
        l = leagues.setdefault(lid, {"id": lid, "name": lname, "sport": sport, "sportLabel": g["sportLabel"],
                                     "count": 0, "freeCount": 0})
        l["count"] += 1
        if g["free"]:
            l["freeCount"] += 1
        # 리그 대표 상태
        if g["watch"]["type"] == "free":
            l["status"] = "free"
            l["watch"] = {"label": "무료", "platform": g["watch"]["platform"], "url": naver_url}
        elif g["watch"]["type"] == "paid" and l.get("status") != "free":
            l["status"] = "paid"
            l["watch"] = {"label": "유료", "platform": g["watch"]["platform"], "plan": g["watch"].get("plan", ""), "url": g["watch"]["url"]}
        elif l.get("status") is None:
            l["status"] = "unknown"
            l["watch"] = {"label": "중계처 미확인", "platform": "", "url": ""}

    games.sort(key=lambda x: (x["ts"], x["league"], x["home"]))
    # 같은 리그의 다른 경기에 네이버 무료 중계가 있으면(편성이 아직 안 잡힌 먼 날짜 경기),
    # 그 사실을 힌트로 붙인다 — 무료로 단정하지 않고 "편성 전"으로만 안내.
    free_leagues = {l["id"] for l in leagues.values() if l.get("freeCount", 0) > 0}
    for g in games:
        if g["watch"]["type"] == "unknown" and g["leagueId"] in free_leagues:
            g["watch"]["hint"] = "sameLeagueFree"
    league_list = sorted(leagues.values(), key=lambda x: (-x["count"], x["name"]))
    return games, league_list


def main():
    games, leagues = build()
    free = [g for g in games if g["free"]]
    today = "2026-12-29"
    payload = {
        "generated_at": "2026-12-29T11:45:45+09:00",
        "today": today,
        "window": {"from": "2026-12-29", "to": "2027-01-11"},
        "source": {
            "name": "네이버 스포츠",
            "api": "api-gw.sports.naver.com/schedule/games",
            "endpoint": "https://api-gw.sports.naver.com/schedule/games?fields=all&fromDate=2026-12-29&toDate=2027-01-11&size=500",
            "collected": "2026-12-29 11:45 KST (원본 응답 457건 → 방송 프로그램 제외 %d건)" % len(games),
            "rights": "리그별 중계권은 각 사 공개 발표(쿠팡 뉴스룸·SPOTV 공지·미디어펜·CJ ENM)로 확인",
        },
        "count": len(games),
        "freeCount": len(free),
        "leagues": leagues,
        "games": games,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print("저장:", OUT, "게임", len(games), "무료", len(free))
    print("오늘 무료:", [(g["time"], g["league"], g["home"], g["away"], g["watch"]["via"]) for g in free if g["date"] == today])
    from collections import Counter
    print("상태:", Counter(g["watch"]["type"] for g in games))
    print("리그별:", [(l["name"], l["count"], l["status"]) for l in leagues])


if __name__ == "__main__":
    main()
