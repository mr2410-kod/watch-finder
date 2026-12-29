#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Playwright(Chromium) 로 시안 화면을 찍고 검사한다.
  - 1280px 라이트/다크 (홈 · 스포츠 · 영화)
  - 390px 모바일 라이트/다크 (홈 · 스포츠 · 영화)
  - 콘솔 에러 0, 페이지 에러 0, 가로 넘침 0, 빈 카드/깨진 이미지 확인
결과: /workspace/downloads/보는곳찾기-*.png  + 검사 결과 출력
"""
import os
import sys
import threading
import functools
import http.server
import socketserver
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8765


class Quiet(socketserver.TCPServer):
    allow_reuse_address = True


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    handler.log_message = lambda *a, **k: None
    httpd = Quiet(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def check(page, label, errs=0):
    info = page.evaluate("""() => {
      const de = document.documentElement;
      const over = de.scrollWidth - window.innerWidth;
      const cards = document.querySelectorAll('.gcard, .free-card, .mcard, .card');
      let empty = 0, imgs = 0, broken = 0;
      cards.forEach(c => { if (c.innerText.trim().length < 2) empty++; });
      document.querySelectorAll('.poster img').forEach(i => { imgs++; if (i.complete && i.naturalWidth === 0) broken++; });
      return {over, cards: cards.length, empty, imgs, broken, title: document.title, h: de.scrollHeight};
    }""")
    return {"label": label, **info, "errs": errs}


def main():
    httpd = serve()
    os.makedirs(OUT, exist_ok=True)
    results = []
    console_errors = []
    page_errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        for scheme, w, h, tag in [
            ("light", 1280, 900, "데스크톱-라이트"),
            ("dark", 1280, 900, "데스크톱-다크"),
            ("light", 390, 844, "모바일-라이트"),
            ("dark", 390, 844, "모바일-다크"),
        ]:
            ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, device_scale_factor=1)
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            mark = len(console_errors)
            page.goto("http://127.0.0.1:%d/index.html" % PORT, wait_until="networkidle")
            page.wait_for_timeout(500)

            # 홈
            page.screenshot(path=os.path.join(OUT, "보는곳찾기-홈-%s.png" % tag), full_page=False)
            results.append(check(page, "홈/" + tag, len(console_errors) - mark))
            if w == 390:
                page.screenshot(path=os.path.join(OUT, "보는곳찾기-홈-%s-전체.png" % tag), full_page=True)

            # 스포츠 일정
            page.click('.tabbar button[data-tab="sports"]')
            page.wait_for_timeout(400)
            page.screenshot(path=os.path.join(OUT, "보는곳찾기-스포츠-%s.png" % tag), full_page=False)
            results.append(check(page, "스포츠/" + tag, len(console_errors) - mark))
            # 무료만 보기 + 배구 필터
            page.click('.chip[data-sport="volleyball"]')
            page.check('#freeOnly')
            page.wait_for_timeout(300)
            if w == 390 and scheme == "light":
                page.screenshot(path=os.path.join(OUT, "보는곳찾기-스포츠-무료만-모바일.png"), full_page=False)
            results.append(check(page, "스포츠(무료만·배구)/" + tag, len(console_errors) - mark))

            # 영화·드라마
            page.click('.tabbar button[data-tab="movies"]')
            page.wait_for_timeout(1500)
            page.screenshot(path=os.path.join(OUT, "보는곳찾기-영화-%s.png" % tag), full_page=False)
            results.append(check(page, "영화/" + tag, len(console_errors) - mark))
            if w == 390 and scheme == "light":
                page.screenshot(path=os.path.join(OUT, "보는곳찾기-영화-모바일-전체.png"), full_page=True)
            ctx.close()

        # 영화 검색(로컬 + JustWatch 실시간) — 모바일 라이트 한 번
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="light")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.goto("http://127.0.0.1:%d/index.html" % PORT, wait_until="networkidle")
        page.click('.tabbar button[data-tab="movies"]')
        page.wait_for_timeout(600)
        mark2 = len(console_errors)
        page.fill("#movieQ", "듄")
        page.click("#movieSearchBtn")
        try:
            page.wait_for_selector("text=JustWatch 실시간 검색", timeout=15000)
            page.wait_for_timeout(2500)
        except Exception as e:  # noqa: BLE001
            print("검색 대기 실패:", e)
        page.screenshot(path=os.path.join(OUT, "보는곳찾기-영화-검색-모바일.png"), full_page=False)
        results.append(check(page, "영화검색(듄)/모바일-라이트", len(console_errors) - mark2))
        live_state = page.evaluate("() => ({live: STATE.movies.live.status, n: STATE.movies.live.items.length, err: STATE.movies.live.error, local: STATE.data.titles ? STATE.data.titles.titles.length : -1})")
        print("검색 상태(듄):", live_state)

        # 임의 제목(목록에 없는 제목) 실시간 검색 — JustWatch가 응답하면 결과가, 아니면 안내가 보인다
        mark3 = len(console_errors)
        page.fill("#movieQ", "인터스텔라")
        page.click("#movieSearchBtn")
        try:
            page.wait_for_selector("text=JustWatch 실시간 검색", timeout=15000)
            page.wait_for_timeout(3000)
        except Exception as e:  # noqa: BLE001
            print("검색 대기 실패(인터스텔라):", e)
        page.screenshot(path=os.path.join(OUT, "보는곳찾기-영화-검색-인터스텔라-모바일.png"), full_page=False)
        results.append(check(page, "영화검색(인터스텔라)/모바일-라이트", len(console_errors) - mark3))
        live_state2 = page.evaluate("() => ({live: STATE.movies.live.status, n: STATE.movies.live.items.length, err: STATE.movies.live.error, first: STATE.movies.live.items[0] ? STATE.movies.live.items[0].title : null, offers: STATE.movies.live.items[0] ? STATE.movies.live.items[0].offers.slice(0,5).map(o => o.kind + ':' + o.pkg + (o.price ? ':' + o.price : '')) : null})")
        print("검색 상태(인터스텔라):", live_state2)
        ctx.close()
        browser.close()

    httpd.shutdown()
    print("\n=== 검사 결과 ===")
    for r in results:
        print(r)
    jw_err = [e for e in console_errors if 'justwatch' in e.lower()]
    other_err = [e for e in console_errors if 'justwatch' not in e.lower()]
    print("콘솔 에러(전체):", len(console_errors), "| JustWatch 실시간검색 429/CORS 관련:", len(jw_err), "| 그 외(기본 화면):", len(other_err), other_err[:5])
    print("페이지 에러:", len(page_errors), page_errors[:5])
    bad = [r for r in results if r["over"] > 0 or r["empty"] > 0 or r["broken"] > 0]
    print("문제 있는 화면:", bad)


if __name__ == "__main__":
    main()
