#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
data/*.json -> data/*.js (file:// 로 index.html 을 열어도 읽히게 하는 폴백)

index.html 은 먼저 fetch('data/sports.json') 을 시도하고, file:// 처럼 fetch 가 막히면
window.__WF_sports / window.__WF_titles 를 씁니다. (내용은 항상 JSON 파일과 같은 것)
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

for name in ("sports", "titles"):
    p = os.path.join(DATA, name + ".json")
    if not os.path.exists(p):
        print("없음:", p)
        continue
    data = json.load(open(p, encoding="utf-8"))
    out = os.path.join(DATA, name + ".js")
    with open(out, "w", encoding="utf-8") as f:
        f.write("window.__WF_%s=" % name)
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    print("생성:", out, os.path.getsize(out), "bytes")
