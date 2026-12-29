#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
영화·드라마 시청처 수집 — 대체 경로(JustWatch 웹페이지 HTML 안의 데이터)

왜 필요한가:
  · 기본 경로는 scripts/collect_movies.py (JustWatch 공개 GraphQL). 그런데 짧은 시간에 상세 요청을
    여러 번 보내면 apis.justwatch.com 이 IP 단위로 429(Too Many Requests)를 돌려준다(실제로 겪음).
  · 그동안에도 www.justwatch.com 페이지는 정상 응답하며, 페이지 안 <script id="__NUXT_DATA__"> 에
    서버가 렌더링한 작품 정보·시청처(offer)가 들어 있다. 이 스크립트는 그 데이터를 읽는다.

수집 범위:
  · https://www.justwatch.com/kr/영화  (한국 인기 영화 40)
  · https://www.justwatch.com/kr/시리즈 (한국 인기 시리즈 40)
  · 각 작품의 상세 페이지에서 모든 시청처(무료/광고형 무료/구독/대여/구매)를 읽는다.

저장 형식은 collect_movies.py 와 동일(data/titles.json).
사용법: python3 scripts/collect_movies_html.py [--delay 0.6] [--max 80]
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "titles.json")
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
BASE = "https://www.justwatch.com"

KIND_ORDER = {"FREE": 0, "ADS": 1, "FLATRATE": 2, "RENT": 3, "BUY": 4}
PRES_ORDER = {"_4K": 0, "4K": 0, "HD": 1, "SD": 2}


def get_html(url, timeout=30, use_cache=True):
    cache_dir = os.path.join(ROOT, "data", ".cache_html")
    os.makedirs(cache_dir, exist_ok=True)
    cp = os.path.join(cache_dir, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".html")
    if use_cache and os.path.exists(cp) and os.path.getsize(cp) > 10000:
        return open(cp, encoding="utf-8", errors="ignore").read()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9",
                                                "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        html = r.read().decode("utf-8", "ignore")
    if len(html) > 10000:
        with open(cp, "w", encoding="utf-8") as f:
            f.write(html)
    return html


def parse_nuxt(html):
    i = html.find('id="__NUXT_DATA__"')
    if i < 0:
        raise ValueError("NUXT_DATA 없음")
    j = html.find(">", i) + 1
    k = html.find("</script>", j)
    arr = json.loads(html[j:k])
    return arr, arr[4]  # arr[4] = Apollo 정규화 캐시 (키 -> 인덱스)


def resolve(arr, i, depth=0):
    if depth > 18:
        return None
    v = arr[i] if isinstance(i, int) else i
    if isinstance(v, dict):
        if "__ref" in v:
            return {"__ref": arr[v["__ref"]]}
        return {kk: resolve(arr, vv, depth + 1) for kk, vv in v.items()}
    if isinstance(v, list):
        if v and isinstance(v[0], str) and v[0] in ("ShallowReactive", "Reactive", "Ref", "EmptyRef", "ShallowRef"):
            return resolve(arr, v[1], depth + 1) if len(v) > 1 else None
        return [resolve(arr, x, depth + 1) for x in v]
    return v


def find_key(obj, prefix, contains=None):
    for k in obj:
        if k.startswith(prefix) and (contains is None or contains in k):
            return k
    return None


def list_titles(url):
    """목록 페이지 -> [(id, objectType, content, fullPath)]"""
    html = get_html(url)
    arr, ap = parse_nuxt(html)
    rq = resolve(arr, ap["ROOT_QUERY"])
    key = find_key(rq, "popularTitles(")
    if not key:
        return []
    conn = rq[key]
    edges = conn.get("edges", [])
    out = []
    seen = set()
    for e in edges:
        ref = e.get("node", {}).get("__ref")
        if not ref or ref in seen:
            continue
        seen.add(ref)
        node = resolve(arr, ap[ref])
        ckey = find_key(node, "content(")
        content = node.get(ckey) if ckey else {}
        out.append((node.get("id"), node.get("objectType"), content))
    return out


def title_detail(full_path, node_id):
    """상세 페이지 -> offers 목록 (정규화 전)"""
    url = BASE + urllib.parse.quote(full_path)
    html = get_html(url)
    arr, ap = parse_nuxt(html)
    key = node_id if node_id in ap else None
    if not key:
        # 키가 정확히 같지 않으면 접두사로 찾는다
        for k in ap:
            if k.startswith("Movie:" + node_id) or k.startswith("Show:" + node_id) or k == "Movie:" + node_id:
                key = k
                break
    if not key:
        return None, {}
    node = resolve(arr, ap[key])
    offers = []
    ok = [k for k in node if k.startswith("offers(") and "bestOnlyByPackageAndMonetization" in k]
    if ok:
        lst = node[ok[0]] or []
        for ref in lst:
            if not isinstance(ref, dict) or "__ref" not in ref:
                continue
            o = resolve(arr, ap[ref["__ref"]])
            pkg_ref = (o.get("package") or {}).get("__ref")
            pkg = resolve(arr, ap[pkg_ref]) if pkg_ref in ap else {}
            price = o.get("retailPriceValue")
            offers.append({
                "country": o.get("country"),
                "monetizationType": o.get("monetizationType"),
                "presentationType": (o.get("presentationType") or "").replace("_4K", "4K"),
                "retailPrice": price if price not in (0, None) else None,
                "currency": o.get("currency"),
                "package": {"clearName": pkg.get("clearName"), "technicalName": pkg.get("technicalName")},
                "standardWebURL": o.get("standardWebURL"),
            })
    ckey = find_key(node, "content(")
    content = node.get(ckey) or {}
    return offers, content


def norm_offers(offers):
    """한국(KR) 시청처만, 스트리밍/구독/대여/구매/무료/광고형 무료만 남긴다.
    페이지의 offer 질의가 fallbackToForeignOffers:true 라서 해외 서비스(독일 Joyn, 브라질 NetMovies 등)도
    섞여 들어오므로 offer.country == 'KR' 로 거른다. 극장(CINEMA)·FAST 는 스트리밍이 아니라 뺀다."""
    allow = {"FREE", "ADS", "FLATRATE", "RENT", "BUY"}
    best = {}
    for o in offers or []:
        if o.get("country") != "KR":
            continue
        # JustWatch 자사 베타 채널(링크 없음)은 실제 시청 서비스가 아니라서 뺀다
        if ((o.get("package") or {}).get("technicalName") or "") == "justwatchtvbeta":
            continue
        kind = o.get("monetizationType")
        if kind == "FLATRATE_AND_BUY":
            kind = "FLATRATE"
        if kind not in allow:
            continue
        pkg = o.get("package") or {}
        tech = pkg.get("technicalName") or pkg.get("clearName") or ""
        key = (tech, kind, o.get("retailPrice"))
        cur = best.get(key)
        if cur is None or PRES_ORDER.get(o.get("presentationType"), 9) < PRES_ORDER.get(cur["pres"], 9):
            best[key] = {
                "pkg": pkg.get("clearName") or tech, "tech": tech, "kind": kind,
                "pres": o.get("presentationType") or "", "price": o.get("retailPrice"),
                "currency": o.get("currency"), "url": o.get("standardWebURL"),
            }
    return sorted(best.values(), key=lambda x: (KIND_ORDER.get(x["kind"], 9), x["pkg"], x["price"] or 0))


def make_title(node_id, otype, content, offers):
    sc = content.get("scoring") or {}
    desc = (content.get("shortDescription") or "").strip()
    if len(desc) > 220:
        desc = desc[:219].rstrip() + "…"
    poster = content.get("posterUrl")
    if poster:
        poster = "https://images.justwatch.com" + poster.replace("{profile}", "s166").replace("{format}", "jpg")
    genres = []
    for g in (content.get("genres") or []):
        if isinstance(g, dict) and g.get("shortName"):
            genres.append(g["shortName"])
    return {
        "id": node_id,
        "type": otype,
        "title": content.get("title") or "",
        "originalTitle": content.get("originalTitle") or "",
        "year": content.get("originalReleaseYear"),
        "desc": desc,
        "poster": poster,
        "genres": genres,
        "runtime": content.get("runtime"),
        "imdb": sc.get("imdbScore"),
        "tmdb": sc.get("tmdbScore"),
        "offers": norm_offers(offers),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=0.6)
    ap.add_argument("--max", type=int, default=80)
    args = ap.parse_args()

    lists = [("https://www.justwatch.com/kr/%EC%98%81%ED%99%94", "영화"),
             ("https://www.justwatch.com/kr/TV-%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8", "TV 프로그램(시리즈)")]  # '/kr/시리즈'는 404, 실제 경로는 '/kr/TV-프로그램'
    entries = []
    seen = set()
    errors = []
    for url, label in lists:
        try:
            items = list_titles(url)
            print("%s 목록 %d개" % (label, len(items)), file=sys.stderr)
            for nid, otype, content in items:
                if nid in seen:
                    continue
                seen.add(nid)
                fp = content.get("fullPath")
                entries.append((nid, otype, content, fp))
        except Exception as e:  # noqa: BLE001
            errors.append("list %s: %s" % (label, e))
            print("목록 실패 %s: %s" % (label, e), file=sys.stderr)
        time.sleep(args.delay)

    entries = entries[: args.max]
    titles = []
    for k, (nid, otype, content, fp) in enumerate(entries):
        offers, dcontent = [], {}
        if fp:
            try:
                offers, dcontent = title_detail(fp, nid)
            except Exception as e:  # noqa: BLE001
                errors.append("detail %s: %s" % (nid, e))
            time.sleep(args.delay)
        content2 = dict(content)
        content2.update({kk: vv for kk, vv in (dcontent or {}).items() if vv not in (None, "", [])})
        titles.append(make_title(nid, otype, content2, offers))
        if k % 10 == 0:
            print("상세 %d/%d" % (k, len(entries)), file=sys.stderr)

    payload = {
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "JustWatch 웹(www.justwatch.com/kr) 페이지 내장 데이터 · country=KR · language=ko",
        "country": "KR",
        "language": "ko",
        "count": len(titles),
        "errors": errors,
        "titles": titles,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    wf = sum(1 for t in titles if any(o["kind"] in ("FREE", "ADS") for o in t["offers"]))
    print("저장: %s (작품 %d개, 무료/광고형 무료 있음 %d개, 오류 %d)" % (OUT, len(titles), wf, len(errors)), file=sys.stderr)


if __name__ == "__main__":
    main()
