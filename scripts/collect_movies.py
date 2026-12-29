#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
영화·드라마 시청처(한국) 수집 스크립트

출처: JustWatch 공개 GraphQL 엔드포인트 (https://apis.justwatch.com/graphql)
  - API 키 없이 쓸 수 있는 비공식 공개 엔드포인트. locale = country: KR, language: ko.
  - 이 스크립트는 "인기작" 목록 + 검색어 몇 개로 카탈로그를 만든다.
  - 실제 시청처(제공 서비스·방식·가격·링크)는 전부 JustWatch 응답 그대로이며, 지어낸 값은 없다.

저장: data/titles.json
  { generated_at, source, country, language, titles: [ {id, type, title, year, desc, poster,
    genres, runtime, imdb, tmdb, offers:[{pkg, tech, kind, price, currency, url}]} ] }

kind 매핑 (JustWatch monetizationType -> 화면 표기)
  FREE     -> 무료
  ADS      -> 광고형 무료
  FLATRATE -> 구독
  RENT     -> 대여
  BUY      -> 구매

사용법:
  python3 scripts/collect_movies.py            # 수집 후 data/titles.json 저장
  python3 scripts/collect_movies.py --limit 50 # 디버그용 소량
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "titles.json")

ENDPOINT = "https://apis.justwatch.com/graphql"
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
KST = timezone(timedelta(hours=9))

# 인기작 (한국 기준)
POPULAR_QUERIES = [
    # (objectTypes 필터, 개수)
    (None, 70),           # 영화·시리즈 섞인 인기순
    (["MOVIE"], 40),      # 인기 영화
    (["SHOW"], 40),       # 인기 시리즈(드라마)
]

# 검색어로 추가로 확보할 작품 (사용자가 검색할 만한 대표작 + 스포츠 영화)
SEARCH_TERMS = [
    "인터스텔라", "기생충", "오징어 게임", "범죄도시", "타짜", "신세계", "극한직업",
    "해리 포터", "어벤져스", "왕좌의 게임", "더 글로리", "눈물의 여왕", "선재 업고 튀어",
    "국가대표", "챔피언", "킹콩을 들다", "맨발의 꿈", "글러브", "퍼펙트 게임", "머니볼",
    "드림", "1승", "리바운드", "코치 카터", "에어", "카운트", "위대한 쇼맨",
]

Q_POPULAR = """
query Popular($country: Country!, $language: Language!, $first: Int!, $sortBy: PopularTitlesSorting!, $types: [ObjectType!]) {
  popularTitles(country: $country, language: $language, first: $first, sortBy: $sortBy, filter: {objectTypes: $types}) {
    edges { node { id objectType content(country: $country, language: $language) { title originalReleaseYear } } }
  }
}
"""

Q_SEARCH = """
query Search($country: Country!, $language: Language!, $first: Int!, $q: String!) {
  popularTitles(country: $country, language: $language, first: $first, filter: {searchQuery: $q}) {
    edges { node { id objectType content(country: $country, language: $language) { title originalReleaseYear } } }
  }
}
"""

Q_DETAIL = """
query Detail($nodeId: ID!, $country: Country!, $language: Language!) {
  node(id: $nodeId) {
    ... on MovieOrShow {
      id
      objectId
      objectType
      content(country: $country, language: $language) {
        title
        originalTitle
        originalReleaseYear
        shortDescription
        posterUrl
        genres { shortName }
        runtime
        scoring { imdbScore tmdbScore }
        externalIds { imdbId tmdbId }
      }
      offers(country: $country, platform: WEB) {
        monetizationType
        presentationType
        retailPrice(language: $language)
        currency
        package { clearName technicalName }
        standardWebURL
      }
    }
  }
}
"""

# offers 정렬: 무료 → 광고형 무료 → 구독 → 대여 → 구매
KIND_ORDER = {"FREE": 0, "ADS": 1, "FLATRATE": 2, "RENT": 3, "BUY": 4}
PRES_ORDER = {"4K": 0, "HD": 1, "SD": 2}


def gql(query, variables, retries=3, timeout=25):
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=body,
        headers={"Content-Type": "application/json", "User-Agent": UA, "Accept": "application/json"},
    )
    last = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            if data.get("errors"):
                raise RuntimeError("GraphQL error: %s" % data["errors"][0].get("message"))
            return data["data"]
        except urllib.error.HTTPError as e:  # 429 포함
            last = e
            time.sleep(15 * (attempt + 1) if e.code == 429 else 1.0 * (attempt + 1))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.0 * (attempt + 1))
    raise last


def popular(types, first):
    d = gql(Q_POPULAR, {"country": "KR", "language": "ko", "first": first, "sortBy": "POPULAR", "types": types})
    return [e["node"]["id"] for e in d["popularTitles"]["edges"]]


def search(term):
    d = gql(Q_SEARCH, {"country": "KR", "language": "ko", "first": 3, "q": term})
    return [e["node"]["id"] for e in d["popularTitles"]["edges"]]


def resolve_poster(url):
    """JustWatch 포스터 템플릿 '/poster/ID/{profile}/name.{format}' -> 실제 이미지 주소."""
    if not url:
        return None
    return "https://images.justwatch.com" + url.replace("{profile}", "s166").replace("{format}", "jpg")


def norm_offers(offers):
    """같은 (서비스, 방식)의 화질별 중복을 합치고, 무료가 앞에 오게 정렬."""
    best = {}
    for o in offers or []:
        pkg = (o.get("package") or {})
        tech = pkg.get("technicalName") or pkg.get("clearName") or ""
        if tech == "justwatchtvbeta":  # JustWatch 자사 베타 채널(링크 없음)은 제외
            continue
        name = pkg.get("clearName") or tech
        kind = o.get("monetizationType")
        pres = o.get("presentationType") or ""
        price = o.get("retailPrice")
        key = (tech, kind, price)
        cur = best.get(key)
        if cur is None or PRES_ORDER.get(pres, 9) < PRES_ORDER.get(cur["pres"], 9):
            best[key] = {
                "pkg": name, "tech": tech, "kind": kind, "pres": pres,
                "price": price, "currency": o.get("currency"), "url": o.get("standardWebURL"),
            }
    out = sorted(best.values(), key=lambda x: (KIND_ORDER.get(x["kind"], 9), x["pkg"], x["price"] or 0))
    return out


def detail(node_id):
    d = gql(Q_DETAIL, {"nodeId": node_id, "country": "KR", "language": "ko"})
    n = d.get("node")
    if not n or not n.get("content"):
        return None
    c = n["content"]
    sc = c.get("scoring") or {}
    offers = norm_offers(n.get("offers"))
    desc = (c.get("shortDescription") or "").strip()
    if len(desc) > 220:
        desc = desc[:219].rstrip() + "…"
    return {
        "id": n["id"],
        "type": n.get("objectType"),
        "title": c.get("title") or "",
        "originalTitle": c.get("originalTitle") or "",
        "year": c.get("originalReleaseYear"),
        "desc": desc,
        "poster": resolve_poster(c.get("posterUrl")),
        "genres": [g["shortName"] for g in (c.get("genres") or [])],
        "runtime": c.get("runtime"),
        "imdb": sc.get("imdbScore"),
        "tmdb": sc.get("tmdbScore"),
        "offers": offers,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="디버그용 최대 작품 수")
    ap.add_argument("--delay", type=float, default=0.45)
    args = ap.parse_args()

    ids = []
    seen = set()

    def add(i):
        if i and i not in seen:
            seen.add(i)
            ids.append(i)

    errors = []
    for types, first in POPULAR_QUERIES:
        try:
            got = popular(types, first)
            for i in got:
                add(i)
            print("인기 목록 types=%s: %d건" % (types, len(got)), file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            errors.append("popular %s: %s" % (types, e))
            print("인기 목록 실패 types=%s: %s" % (types, e), file=sys.stderr)

    for term in SEARCH_TERMS:
        try:
            for i in search(term)[:1]:  # 검색어당 첫 결과(가장 일치하는 작품)
                add(i)
        except Exception as e:  # noqa: BLE001
            errors.append("search %s: %s" % (term, e))
        time.sleep(args.delay)
        if len(ids) >= 200:
            break

    if args.limit:
        ids = ids[: args.limit]

    # 중간 저장 캐시: 실행이 끊겨도 이미 받은 상세 정보는 다시 부르지 않는다(429 예방).
    cache_path = os.path.join(ROOT, "data", ".cache_titles_detail.json")
    cache = {}
    if os.path.exists(cache_path):
        try:
            cache = json.load(open(cache_path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}

    titles = []
    failed = 0
    aborted = False
    for k, i in enumerate(ids):
        if i in cache:
            t = cache[i]
        else:
            try:
                t = detail(i)
                cache[i] = t
                if k % 10 == 0:
                    json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                failed += 1
                errors.append("detail %s: %s" % (i, e))
                if "429" in str(e):
                    aborted = True  # 연속 호출 제한: 더 두드리지 않고 지금까지 받은 것으로 저장
                    print("429 제한에 걸려 중단 — 받은 것만 저장합니다", file=sys.stderr)
                    break
                t = None
            time.sleep(args.delay)
        if t:
            titles.append(t)
        if k % 20 == 0:
            print("상세 %d/%d" % (k, len(ids)), file=sys.stderr)
    json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)
    payload_aborted = aborted

    payload = {
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "JustWatch 공개 GraphQL (apis.justwatch.com/graphql) · country=KR · language=ko",
        "country": "KR",
        "language": "ko",
        "count": len(titles),
        "aborted": payload_aborted,
        "errors": errors,
        "titles": titles,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    with_free = sum(1 for t in titles if any(o["kind"] in ("FREE", "ADS") for o in t["offers"]))
    print("저장: %s (작품 %d개, 무료/광고형 무료 offer 보유 %d개, 실패 %d, 오류 %d)" % (OUT, len(titles), with_free, failed, len(errors)), file=sys.stderr)


if __name__ == "__main__":
    main()
