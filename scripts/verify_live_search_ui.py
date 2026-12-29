#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
'실시간 검색' 화면 코드 경로 검증 (네트워크 대신 미리 받아 둔 실제 응답 사용)

왜: 이 환경 IP 는 apis.justwatch.com 에 429 를 받고 있어, 브라우저에서 바로 실시간 검색을 띄워 볼 수 없다.
    그래서 11:48 KST 에 같은 GraphQL 로 실제로 받아 둔 응답(.jw_title.json — 인터스텔라, KR 시청처 포함)을
    Playwright 의 요청 가로채기로 돌려주어, 화면의 검색 결과 렌더링(시청처 정렬·링크·가격)이 맞는지만 확인한다.
    이 스크린샷은 '실시간으로 받은 화면'이 아니라 '응답을 받았을 때의 화면' 검증용이다.
"""
import functools
import http.server
import json
import os
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads/보는곳찾기-영화-실시간검색-응답했을때-검증.png"
PORT = 8766


class Quiet(socketserver.TCPServer):
    allow_reuse_address = True


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    threading.Thread(target=Quiet(("127.0.0.1", PORT), handler).serve_forever, daemon=True).start()


def main():
    serve()
    saved = json.load(open(os.path.join(ROOT, "data", "raw", "justwatch_title_interstellar_20261229.json"), encoding="utf-8"))
    node = saved["data"]["node"]
    search_resp = {"data": {"popularTitles": {"edges": [{"node": {
        "id": node["id"], "objectType": node["objectType"],
        "content": {"title": node["content"]["title"], "originalReleaseYear": node["content"]["originalReleaseYear"]}}}]}}}

    def handler(route):
        body = route.request.post_data or ""
        if "Search(" in body or "popularTitles" in body:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(search_resp, ensure_ascii=False))
        elif node["id"] in body:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(saved, ensure_ascii=False))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"data": {"node": None}}))

    errs = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="light")
        ctx.route("**/apis.justwatch.com/graphql", handler)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("http://127.0.0.1:%d/index.html" % PORT, wait_until="networkidle")
        pg.click('.tabbar button[data-tab="movies"]')
        pg.wait_for_timeout(500)
        pg.fill("#movieQ", "인터스텔라")
        pg.click("#movieSearchBtn")
        pg.wait_for_selector("text=JustWatch 실시간 검색", timeout=10000)
        pg.wait_for_timeout(1200)
        st = pg.evaluate("() => ({live: STATE.movies.live.status, n: STATE.movies.live.items.length, offers: STATE.movies.live.items[0] ? STATE.movies.live.items[0].offers.map(o => o.kind + ':' + o.pkg + ':' + (o.price||'') + ':' + (o.url ? 'link' : 'nolink')) : null, cards: document.querySelectorAll('.mcard').length})")
        print("상태:", st)
        print("페이지 에러:", errs)
        pg.screenshot(path=OUT, full_page=False)
        print("저장:", OUT)
        ctx.close()
        b.close()


if __name__ == "__main__":
    main()
