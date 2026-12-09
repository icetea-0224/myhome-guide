"""data/namu-jaeryo.json · data/namu-jejak.json 을 합쳐 검색용 data/index.json 을 만든다.

표준 라이브러리만 쓰고, 같은 입력이면 늘 같은 바이트를 쓴다(generated_at 도 입력에서 정함).

    python -I tools/build_index.py           # data/index.json 을 다시 씀
    python -I tools/build_index.py --check   # 다시 만든 결과가 지금 파일과 같은지만 확인(다르면 종료 코드 1)

index.json 모양(웹 페이지 · 카카오톡 봇이 함께 씀 — 바꾸면 둘 다 고쳐야 함)
{
  "generated_at": "ISO8601",   # 원본 JSON 들의 fetched_at 중 가장 늦은 값
  "sources": [{"id", "title", "url", "last_modified", "license"}],
  "tables":  [{"id": "jaeryo:2", "source", "section", "title", "path", "headers", "name_col"}],
  "rows":    [{"t": 표 번호(tables 의 자리), "cells": [...원문 그대로...], "name", "uncertain"}]
}
- path: "재료 › 농작물", "제작 › 요리용 화덕", "제작 › 업그레이드 › 요리용 화덕", "재료 › 기타 › 빈그릇 치우기"
- name: name_col 칸에서 줄바꿈을 띄어쓰기로 바꾸고 공백을 한 칸으로 줄인 글자
- name_col: 0. 첫 열이 분류(예: 재료 비법서 "분류 | 종류 …")이면 1
- uncertain: 원문 표가 깨져 추출기가 고친 행(namu-*.json 의 uncertain_rows)
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "index.json")
SEP = " › "

# 문서마다: 어느 큰 절의 표를 넣는지, 그 큰 절 제목을 path 에 넣는지.
#  재료 2 "농작물" 은 큰 절 제목이지만 사실 그 절 첫 표(농작물) 이름이라 아래 절(나무 채집류 …) path 에는 안 넣는다.
#  제작 2 "제작" 은 문서 이름과 같아 안 넣고, 제작 3 "업그레이드" 는 넣는다.
SOURCES = [
    {"id": "jaeryo", "file": "namu-jaeryo.json", "label": "재료", "top": {"2": False}},
    {"id": "jejak", "file": "namu-jejak.json", "label": "제작", "top": {"2": False, "3": True}},
]
CATEGORY_HEADERS = {"분류"}  # 첫 열이 이 머리글이면 이름은 둘째 열


def clean_name(s):
    return re.sub(r"\s+", " ", s.replace("\n", " ")).strip()


def parse_time(s):
    return dt.datetime.fromisoformat(s)


def build(data_dir=DATA):
    sources, tables, rows = [], [], []
    fetched = []
    for cfg in SOURCES:
        with open(os.path.join(data_dir, cfg["file"]), encoding="utf-8") as f:
            doc = json.load(f)
        src = doc["source"]
        sources.append({
            "id": cfg["id"],
            "title": src["title"],
            "url": src["url"],
            "last_modified": src["last_modified"],
            "license": src["license"],
        })
        fetched.append(src["fetched_at"])
        secs = doc["sections"] + doc.get("other_sections", [])
        titles = {s["number"]: s["title"] for s in secs}
        for o in doc.get("outline", []):
            titles.setdefault(o["number"], o["title"])

        def section_key(num):
            return [int(x) for x in num.split(".")]

        for sec in sorted(secs, key=lambda s: section_key(s["number"])):
            num = sec["number"]
            top = num.split(".")[0]
            if top not in cfg["top"] or not sec["tables"]:
                continue
            parts = num.split(".")
            chain = [titles[".".join(parts[:i])] for i in range(2, len(parts) + 1)]
            if not chain:  # 큰 절 바로 아래 표(재료 2 농작물)
                chain = [sec["title"]]
            path = [cfg["label"]] + ([titles[top]] if cfg["top"][top] else []) + chain
            many = len(sec["tables"]) > 1
            for ti, tab in enumerate(sec["tables"]):
                headers = tab["headers"]
                name_col = 1 if headers and headers[0] in CATEGORY_HEADERS and len(headers) > 1 else 0
                t_index = len(tables)
                tables.append({
                    "id": f"{cfg['id']}:{num}" + (f"#{ti + 1}" if many else ""),
                    "source": cfg["id"],
                    "section": num,
                    "title": sec["title"],
                    "path": SEP.join(path),
                    "headers": headers,
                    "name_col": name_col,
                })
                unsure = {u["row"] for u in tab.get("uncertain_rows", [])}
                for ri, cells in enumerate(tab["rows"]):
                    if len(cells) != len(headers):
                        raise ValueError(f"{cfg['id']}:{num} {ri}행 칸 수 {len(cells)} ≠ 머리글 {len(headers)}")
                    rows.append({
                        "t": t_index,
                        "cells": cells,
                        "name": clean_name(cells[name_col]),
                        "uncertain": ri in unsure,
                    })
    ids = [t["id"] for t in tables]
    if len(ids) != len(set(ids)):
        raise ValueError("표 id 가 겹침")
    generated_at = max(fetched, key=parse_time)
    return {"generated_at": generated_at, "sources": sources, "tables": tables, "rows": rows}


def render(index):
    """키 순서 고정, 표 · 행은 한 줄씩(diff 보기 쉽게)."""
    def one(o):
        return json.dumps(o, ensure_ascii=False)

    out = ["{", f'  "generated_at": {one(index["generated_at"])},']
    for key in ("sources", "tables", "rows"):
        items = index[key]
        out.append(f'  "{key}": [')
        for i, item in enumerate(items):
            out.append("    " + one(item) + ("," if i < len(items) - 1 else ""))
        out.append("  ]" + ("," if key != "rows" else ""))
    out.append("}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="검색용 data/index.json 만들기")
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 지금 파일과 같은지만 확인")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    if not sys.stderr.isatty() and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")  # 파이프로 받을 때 한글이 깨지지 않게
    index = build()
    text = render(index)
    if args.check:
        try:
            with open(args.out, encoding="utf-8", newline="") as f:
                same = f.read().replace("\r\n", "\n") == text  # git 이 CRLF 로 꺼낸 경우도 같게 봄
        except FileNotFoundError:
            same = False
        print("같음" if same else "다름: python -I tools/build_index.py 로 다시 만드세요", file=sys.stderr)
        sys.exit(0 if same else 1)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    n_unsure = sum(r["uncertain"] for r in index["rows"])
    print(f"tables={len(index['tables'])} rows={len(index['rows'])} uncertain={n_unsure} -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
