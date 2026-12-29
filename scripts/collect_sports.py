#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
스포츠 일정 수집 — 네이버 스포츠 일정 API

  GET https://api-gw.sports.naver.com/schedule/games
      ?fields=all&fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD&size=500

  · fields=all 로 받으면 경기마다 liveList(무료 생중계 채널명), chzzkLive(네이버가 치지직으로 내보내는 무료 중계),
    hasLiveStream, scheduledTv, gameOnAir 등이 들어 있어 무료/유료 판단 근거가 된다.
  · 날짜 파라미터 이름은 fromDate / toDate (from/to 는 무시되고 오늘만 돌아온다 — 실제로 확인함).
  · 이 스크립트는 응답 원문에서 필요한 필드만 추려 data/raw/naver_schedule_raw.json 으로 저장한다.

중요 — 이 작업 환경(해외 IP)에서는 api-gw.sports.naver.com 이 응답을 주지 않는다(연결은 되지만 본문이 안 옴, 타임아웃).
  그래서 이번 시안의 원본은 한국 IP의 브라우저 세션으로 같은 URL을 열어 받은 응답(457건)을 옮겨 저장한 것이다:
      data/raw/naver_schedule_raw.json   (2026-12-29 11:45 KST 수집)
  나중에 GitHub Actions나 한국 내 PC에서 돌릴 때는 아래처럼 직접 받을 수 있다:

      python3 scripts/collect_sports.py                       # API에서 새로 받기
      python3 scripts/collect_sports.py --api-json resp.json  # 브라우저로 저장해 둔 응답 원문을 변환
      python3 scripts/build_sports.py                         # raw -> data/sports.json (무료/유료 분류)

  ※ GitHub Actions(미국 러너)에서도 같은 차단이 생길 수 있으므로, 정기 갱신은 한국 네트워크에서 돌리거나
    실패 시 화면에는 지난 데이터 기준 시각만 표시되도록 두는 편이 안전하다.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "raw", "naver_schedule_raw.json")
KST = timezone(timedelta(hours=9))

API = "https://api-gw.sports.naver.com/schedule/games?fields=all&fromDate={frm}&toDate={to}&size=500"
UA = ("Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0.0.0 Mobile Safari/537.36")


def compact(games):
    """응답의 games[] -> 필요한 필드만 담은 배열 목록 (build_sports.py 가 읽는 형식)."""
    out = []
    for x in games:
        live = [l.get("streamTitle") for l in (x.get("liveList") or []) if l.get("streamTitle")]
        chzzk = bool(x.get("chzzkLive") or x.get("chzzkLives"))
        free = bool(x.get("hasLiveStream") or live or chzzk)
        out.append([
            x.get("gameId"), x.get("gameDate"), (x.get("gameDateTime") or "")[11:16],
            x.get("superCategoryId"), x.get("categoryId"), x.get("categoryName"),
            x.get("homeTeamName") or "", x.get("awayTeamName") or "", x.get("title") or "",
            x.get("statusCode"), 1 if free else 0, "|".join(live), 1 if chzzk else 0,
            1 if x.get("scheduledTv") else 0, "M" if x.get("manualRelayUrl") else "",
            1 if x.get("gameOnAir") else 0,
        ])
    return out


def save(arr):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False, separators=(",", ":"))
    print("저장:", OUT, "(%d건)" % len(arr))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="frm", default=datetime.now(KST).strftime("%Y-%m-%d"))
    ap.add_argument("--to", dest="to", default=None, help="기본: 오늘 +13일")
    ap.add_argument("--api-json", default=None, help="브라우저 등으로 저장해 둔 응답 원문 파일")
    ap.add_argument("--timeout", type=float, default=20)
    args = ap.parse_args()
    if not args.to:
        args.to = (datetime.now(KST) + timedelta(days=13)).strftime("%Y-%m-%d")

    if args.api_json:
        raw = json.load(open(args.api_json, encoding="utf-8"))
        games = raw["result"]["games"] if "result" in raw else raw["games"]
        save(compact(games))
        return

    url = API.format(frm=args.frm, to=args.to)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json",
        "Referer": "https://m.sports.naver.com/", "Origin": "https://m.sports.naver.com",
    })
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as r:
            raw = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print("네이버 스포츠 API 요청 실패: %s" % e, file=sys.stderr)
        print("이 환경(해외 IP)에서는 api-gw.sports.naver.com 이 응답하지 않습니다. "
              "한국 IP 브라우저로 같은 URL을 열어 받은 JSON을 --api-json 으로 넘기거나, "
              "기존 data/raw/naver_schedule_raw.json 을 그대로 두고 build_sports.py 를 실행하세요.", file=sys.stderr)
        sys.exit(2)
    games = raw["result"]["games"]
    print("응답 %d건 (gameTotalCount=%s)" % (len(games), raw["result"].get("gameTotalCount")))
    save(compact(games))


if __name__ == "__main__":
    main()
