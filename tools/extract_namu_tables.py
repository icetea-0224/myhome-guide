"""namu.moe 에 저장된 나무위키 문서 HTML 에서 표를 그대로 뽑아 JSON 으로 쓴다.

가져오기는 이 스크립트가 하지 않는다. 먼저 namu.moe 에서 HTML 을 받아 두고
(namu.wiki 는 자동 요청을 막으므로 namu.moe 만 쓴다) 그 파일 경로를 넘긴다.

    curl -sSL -A "Mozilla/5.0" -o page.html \
      "https://namu.moe/w/%EB%86%80%EB%9F%AC%EC%99%80%20%EB%A7%88%EC%9D%B4%ED%99%88/%EC%9E%AC%EB%A3%8C"
    python -I tools/extract_namu_tables.py page.html data/namu-jaeryo.json \
      --title "놀러와 마이홈/재료" --section 2
    python -I tools/extract_namu_tables.py jejak.html data/namu-jejak.json \
      --title "놀러와 마이홈/제작" --section 2 --main 2,3

규칙
- 셀 글자는 화면에 보이는 그대로 둔다(단위, '?', 띄어쓰기 차이 포함).
  공백 여러 칸은 한 칸으로, 셀 안 줄바꿈(<br>)은 "\\n" 으로 둔다.
- rowspan / colspan 은 값을 되풀이해 채워서 모든 행이 머리글과 같은 칸 수를 갖게 한다.
  어느 칸이 합쳐진 칸이었는지는 표의 "merged_cells" 에 남긴다.
- [1] 같은 각주 표시는 셀에서 빼고, 각주 글은 맨 아래 "footnotes" 에 모은다
  (어느 절 · 표 · 행 · 열에서 불렀는지 함께 적는다).
- 그림만 있는 칸은 "[이미지]" (alt 가 있으면 "[이미지: alt]").
- 머리글이 여러 줄이면 열마다 위아래 글자를 " / " 로 이어 한 줄로 만든다.
- 원문 행의 칸 수가 머리글 폭과 안 맞으면(위키 편집 실수) 다음만 고친다. 고친 행은 표의
  "repairs" 와 "uncertain_rows"(까닭) 에 남기고, 값은 지어내지 않는다.
  · 칸이 많음: 윗행에서 내려온 합친 칸과 같은 자리 · 같은 글자인 칸을 이 행이 또 적었으면 그 칸을 뺀다
    (/제작 재봉틀 '가봉을 마친 트위스트 후드 바지').
  · 칸이 모자람: 바로 위에서 끝난 합친 칸 자리 수가 모자란 칸 수와 같으면 그 자리를 빈칸으로,
    아니면 끝에 빈칸을 채운다(/제작 도자기 물레 두 번째 '해피바스 리본 스트랩 러그').
"""

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
from html.parser import HTMLParser

VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "col", "source"}
HEADING = {"h2", "h3", "h4", "h5", "h6"}
BLOCK = {"div", "p", "ul", "ol", "li", "blockquote"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []
        self.parent = parent

    def cls(self):
        return (self.attrs.get("class") or "").split()

    def iter(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.iter()

    def find_all(self, tag):
        return [n for n in self.iter() if n.tag == tag]


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:  # 짝이 없는 닫는 태그는 무시
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def norm_lines(raw, joiner="\n"):
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return joiner.join(lines)


def fn_number(a):
    m = re.search(r"#fn-(\w+)", a.attrs.get("href", ""))
    return m.group(1) if m else None


def node_text(node, refs, images):
    """셀 · 문단 글자. 각주 표시는 refs 에, 그림은 images 에 모으고 글자에서는 뺀다."""
    out = []

    def walk(n):
        if isinstance(n, str):
            out.append(n.replace("\n", " "))
            return
        if n.tag == "a" and "wikiFootnote" in n.cls():
            num = fn_number(n)
            if num:
                refs.append(num)
            return
        if n.tag == "span" and "target" in n.cls():
            return
        if n.tag == "br":
            out.append("\n")
            return
        if n.tag == "img":
            alt = (n.attrs.get("alt") or "").strip()
            images.append(alt)
            out.append(f"[이미지: {alt}]" if alt else "[이미지]")
            return
        block = n.tag in BLOCK
        if block:
            out.append("\n")
        if n.tag == "del":
            out.append("~~")
        for c in n.children:
            walk(c)
        if n.tag == "del":
            out.append("~~")
        if block:
            out.append("\n")

    for c in node.children:
        walk(c)
    return "".join(out)


def has_bg(node):
    return "background-color:" in (node.attrs.get("style") or "").replace(" ", "").lower()


def is_header_row(tr, cells):
    """맨 앞 행 중 배경색이 칠해진 행을 머리글로 본다.
    /재료 는 칸마다(td style), /제작 은 행 전체(tr style) 에 배경색이 있다."""
    if not cells:
        return False
    if all(c.tag == "th" for c in cells):
        return True
    return has_bg(tr) or all(has_bg(c) for c in cells)


REASON_DUP = (
    "원문 표에서 이 행이 윗행의 합친 칸({cols})을 한 번 더 적어 뒤 칸들이 밀려 있었음. "
    "겹친 칸은 윗칸과 글자가 같아 빼고 맞췄지만, 원문 오류 행이라 값 확인 필요"
)
REASON_GAP = (
    "원문 표에서 이 행에 칸이 모자람. 바로 위 합친 칸이 끝난 자리({cols})가 빠진 것으로 보고 "
    "그 칸을 빈칸으로 둠. 값 확인 필요"
)
REASON_PAD = "원문 표에서 이 행에 칸이 모자라 끝에 빈칸을 채움. 값 확인 필요"
REASON_OVER = "원문 표에서 이 행의 칸이 머리글보다 많음. 값 확인 필요"


def plan_row(r, items, grid, origin, span_last, width):
    """원문 행의 칸 수가 머리글 폭과 맞지 않을 때 고치는 방법을 정한다.

    items: [(글자, rowspan, colspan)]. 돌려주는 값: (뺄 칸 번호 set, 비워 둘 열 set, 고친 내용 dict 또는 None)
    - 칸이 많을 때: 윗행에서 내려온 합친 칸과 같은 자리 · 같은 글자인 칸을 이 행이 또 적은 경우 그 칸을 뺀다.
    - 칸이 모자랄 때: 바로 위 행에서 끝난 합친 칸 자리 수가 모자란 칸 수와 같으면 그 자리를 비우고,
      아니면 (원래 하던 대로) 끝에 빈칸을 채운다.
    """
    occupied = {c for c in range(width) if (r, c) in grid}
    free = width - len(occupied)
    demand = sum(cs for _, _, cs in items)
    if demand == free:
        return set(), set(), None
    if demand > free:
        drop, excess, c = set(), demand - free, 0
        for i, (txt, _rs, cs) in enumerate(items):
            if excess > 0 and cs == 1 and (r, c) in grid and grid[(r, c)] == txt and origin[(r, c)][0] < r:
                drop.add(i)
                excess -= 1
                c += 1
                continue
            while (r, c) in grid:
                c += 1
            c += cs
        if drop:
            dropped_cols = []
            c = 0
            for i, (txt, _rs, cs) in enumerate(items):
                if i in drop:
                    dropped_cols.append(c)
                    c += 1
                    continue
                while (r, c) in grid:
                    c += 1
                c += cs
            return drop, set(), {"kind": "dropped_duplicate_spanned_cells", "cols": dropped_cols,
                                 "values": [items[i][0] for i in sorted(drop)], "resolved": excess == 0}
        return set(), set(), {"kind": "too_many_cells", "cols": [], "resolved": False}
    gaps = [
        c for c in range(width)
        if (r, c) not in grid and (r - 1, c) in grid
        and span_last.get((r - 1, c)) == r - 1 and origin[(r - 1, c)][0] < r - 1
    ]
    if gaps and len(gaps) == free - demand:
        return set(), set(gaps), {"kind": "blank_after_ended_rowspan", "cols": gaps, "resolved": True}
    return set(), set(), {"kind": "padded_at_end", "cols": [], "resolved": True}


def parse_table(table):
    trs = [tr for tr in table.find_all("tr") if closest(tr, "table") is table]
    grid = {}  # (r, c) -> value
    origin = {}  # (r, c) -> (r0, c0)
    span_last = {}  # (r, c) -> 그 칸을 덮는 합친 칸의 마지막 행
    merged = []
    cell_refs = []  # (r, c, num)
    row_cells = [[c for c in tr.children if isinstance(c, Node) and c.tag in ("td", "th")] for tr in trs]
    hdr_flags = [is_header_row(tr, cells) for tr, cells in zip(trs, row_cells)]
    # 머리글: 앞쪽에서 연달아 회색 배경인 행
    n_hdr = 0
    while n_hdr < len(hdr_flags) and hdr_flags[n_hdr]:
        n_hdr += 1
    width = None
    fixes = []  # (r, 고친 내용)
    for r, cells in enumerate(row_cells):
        if r == n_hdr and n_hdr:
            width = max(k[1] for k in grid if k[0] < n_hdr) + 1
        items, refs_list = [], []
        for td in cells:
            refs, imgs = [], []
            txt = norm_lines(node_text(td, refs, imgs))
            items.append((txt, int(td.attrs.get("rowspan") or 1), int(td.attrs.get("colspan") or 1)))
            refs_list.append(refs)
        drop, blank_cols = set(), set()
        if width is not None:
            drop, blank_cols, fix = plan_row(r, items, grid, origin, span_last, width)
            if fix:
                fixes.append((r, fix))
        c = 0
        for i, (txt, rs, cs) in enumerate(items):
            if i in drop:
                continue
            while (r, c) in grid or c in blank_cols:
                c += 1
            if rs > 1 or cs > 1:
                merged.append({"row": r, "col": c, "rowspan": rs, "colspan": cs, "value": txt})
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r + dr, c + dc)] = txt
                    origin[(r + dr, c + dc)] = (r, c)
                    span_last[(r + dr, c + dc)] = r + rs - 1
            for num in refs_list[i]:
                cell_refs.append((r, c, num))
            c += cs
    nrows = max([k[0] for k in grid] + [len(trs) - 1]) + 1
    ncols = max([k[1] for k in grid] + [-1]) + 1
    matrix = [[grid.get((r, c)) for c in range(ncols)] for r in range(nrows)]

    headers = []
    for c in range(ncols):
        parts = []
        for r in range(n_hdr):
            v = matrix[r][c]
            v = norm_lines(v or "", " ")
            if v and (not parts or parts[-1] != v):
                parts.append(v)
        headers.append(" / ".join(parts) if parts else f"열{c + 1}")

    rows, irregular = [], []
    for r in range(n_hdr, nrows):
        row = matrix[r]
        missing = [c for c, v in enumerate(row) if v is None]
        if missing:
            irregular.append({"row": r - n_hdr, "missing_cols": [headers[c] for c in missing]})
        rows.append(["" if v is None else v for v in row])

    for m in merged:
        m["row"] -= n_hdr  # rows 기준 번호(머리글 안이면 음수)
        m["column"] = headers[m.pop("col")]
    refs_out = [
        {"row": r - n_hdr, "column": headers[c], "footnote": num, "in_header": r < n_hdr}
        for r, c, num in cell_refs
    ]
    repairs, uncertain = [], []
    for r, fix in fixes:
        cols = [headers[c] for c in fix["cols"] if c < len(headers)]
        item = {"row": r - n_hdr, "kind": fix["kind"], "columns": cols}
        if "values" in fix:
            item["dropped_values"] = fix["values"]
        repairs.append(item)
        reason = {
            "dropped_duplicate_spanned_cells": REASON_DUP if fix["resolved"] else REASON_OVER,
            "too_many_cells": REASON_OVER,
            "blank_after_ended_rowspan": REASON_GAP,
            "padded_at_end": REASON_PAD,
        }[fix["kind"]].format(cols=", ".join(cols))
        uncertain.append({"row": r - n_hdr, "reason": reason})
    return {
        "headers": headers,
        "header_rows_in_source": n_hdr,
        "rows": rows,
        "merged_cells": merged,
        "irregular_rows": irregular,
        "repairs": repairs,
        "uncertain_rows": uncertain,
        "footnote_refs": refs_out,
    }


def closest(node, tag):
    n = node.parent
    while n is not None and n.tag != tag:
        n = n.parent
    return n


def dump_json(data):
    """들여쓰기 JSON. 단, 표의 각 행 · 머리글 · 합친 칸 · 각주 위치는 한 줄에 쓴다(읽기 · diff 쉽게)."""
    holders = []

    def mark(obj):
        holders.append(json.dumps(obj, ensure_ascii=False))
        return f"@@INLINE{len(holders) - 1}@@"

    def prep(o, key=None):
        if isinstance(o, dict):
            return {k: prep(v, k) for k, v in o.items()}
        if isinstance(o, list):
            if key in ("rows", "merged_cells", "irregular_rows", "repairs", "uncertain_rows", "referenced_in"):
                return [mark(x) for x in o]
            if key == "headers":
                return mark(o)
            return [prep(x) for x in o]
        return o

    text = json.dumps(prep(data), ensure_ascii=False, indent=2)
    return re.sub(r'"@@INLINE(\d+)@@"', lambda m: holders[int(m.group(1))], text)


def section_level(num):
    return num.count(".") + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html_path")
    ap.add_argument("out_path")
    ap.add_argument("--title", required=True)
    ap.add_argument("--section", default="2", help="'in_section_2' 판단에 쓸 절 번호")
    ap.add_argument("--main", default=None,
                    help="sections 에 넣을 큰 절 번호(쉼표로 여럿). 없으면 --section 하나. 나머지는 other_sections")
    ap.add_argument("--fetched-at", default=None, help="ISO 시각. 없으면 HTML 파일 수정 시각")
    args = ap.parse_args()

    with open(args.html_path, encoding="utf-8") as f:
        src = f.read()
    tb = TreeBuilder()
    tb.feed(src)
    root = tb.root

    enc_title = urllib.parse.quote(args.title, safe="/")
    namu_url = f"https://namu.wiki/w/{enc_title}"
    moe_url = f"https://namu.moe/w/{enc_title}"
    for ln in root.find_all("link"):
        if ln.attrs.get("rel") == "canonical" and ln.attrs.get("href"):
            moe_url = ln.attrs["href"]

    last_mod = None
    for n in root.iter():
        if n.tag == "div" and "last-modified" in n.cls():
            t = norm_lines(node_text(n, [], []), " ")
            m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", t)
            last_mod = m.group(1) if m else t
            break

    if args.fetched_at:
        fetched_at = args.fetched_at
    else:
        ts = os.path.getmtime(args.html_path)
        fetched_at = dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")

    article = root.find_all("article")[0]

    # 차례(목차)
    outline = []
    toc = next((n for n in article.iter() if n.attrs.get("id") == "toc"), None)
    if toc is not None:
        for item in toc.iter():
            if item.tag == "span" and "toc-item" in item.cls():
                t = norm_lines(node_text(item, [], []), " ")
                m = re.match(r"([0-9.]+)\.\s*(.*)", t)
                if m:
                    outline.append({"number": m.group(1), "title": m.group(2)})

    sections = []
    cur = None
    footnotes = {}
    fn_refs = {}  # num -> [where]
    prose_buf = []
    state = {"done": False}

    def flush_prose():
        if cur is not None:
            txt = norm_lines("".join(prose_buf))
            txt = "\n".join(l for l in txt.split("\n") if l)
            if txt:
                cur["text"] = (cur.get("text", "") + "\n" + txt).strip()
        prose_buf.clear()

    def walk(n):
        nonlocal cur
        if state["done"]:
            return
        if isinstance(n, str):
            if cur is not None:
                prose_buf.append(n.replace("\n", " "))
            return
        if n.attrs.get("id") == "toc":
            return
        if n.tag in HEADING:
            a = next((x for x in n.iter() if x.tag == "a" and (x.attrs.get("id") or "").startswith("s-")), None)
            if a is None:
                return
            flush_prose()
            num = a.attrs["id"][2:]
            title = norm_lines(node_text(n, [], []), " ")
            title = re.sub(r"^" + re.escape(num) + r"\.\s*", "", title)
            sec = args.section
            cur = {
                "number": num,
                "title": title,
                "level": section_level(num),
                "in_section_2": num == sec or num.startswith(sec + "."),
                "text": "",
                "tables": [],
            }
            sections.append(cur)
            return
        if n.tag == "hr":  # 본문 끝(아래는 각주)
            flush_prose()
            cur = None
            return
        if n.tag == "span" and "footnote-list" in n.cls():
            tgt = next((x for x in n.iter() if x.tag == "span" and (x.attrs.get("id") or "").startswith("fn-")), None)
            num = tgt.attrs["id"][3:] if tgt else str(len(footnotes) + 1)
            body = Node("span")
            body.children = [c for c in n.children if not (isinstance(c, Node) and c.tag in ("a", "span") and (c.tag == "span" or (c.attrs.get("href") or "").startswith("#rfn-")))]
            footnotes[num] = norm_lines(node_text(body, [], []), " ")
            return
        if n.tag in ("pre", "footer") or (n.tag == "div" and "category" in n.cls()):
            return
        if n.tag == "table":
            if cur is None:
                return
            flush_prose()
            t = parse_table(n)
            idx = len(cur["tables"])
            for ref in t["footnote_refs"]:
                fn_refs.setdefault(ref["footnote"], []).append(
                    {"section": cur["number"], "table": idx, "row": ref["row"], "column": ref["column"], "in_header": ref["in_header"]}
                )
            caption = ""
            cap = next((x for x in n.iter() if x.tag == "caption"), None)
            if cap is not None:
                caption = norm_lines(node_text(cap, [], []), " ")
            cur["tables"].append({
                "caption": caption,
                "headers": t["headers"],
                "row_count": len(t["rows"]),
                "rows": t["rows"],
                "merged_cells": t["merged_cells"],
                "irregular_rows": t["irregular_rows"],
                "repairs": t["repairs"],
                "uncertain_rows": t["uncertain_rows"],
            })
            return
        if n.tag == "a" and "wikiFootnote" in n.cls():
            num = fn_number(n)
            if num and cur is not None:
                fn_refs.setdefault(num, []).append({"section": cur["number"], "table": None, "row": None, "column": None, "in_header": False, "in_text": True})
            return
        if n.tag == "span" and "target" in n.cls():
            return
        if n.tag == "br":
            prose_buf.append("\n")
            return
        block = n.tag in BLOCK
        if block:
            prose_buf.append("\n")
        if n.tag == "del":
            prose_buf.append("~~")
        for c in n.children:
            walk(c)
        if n.tag == "del":
            prose_buf.append("~~")
        if block:
            prose_buf.append("\n")

    for c in article.children:
        walk(c)
    flush_prose()

    # 다른 문서에서 가져온 부분이 있다는 출처 틀(렌더되지 않은 코드 블록) 에서 문서 이름 · 판 번호만 뽑는다
    attributions = []
    for pre in article.find_all("pre"):
        code = node_text(pre, [], [])
        for m in re.finditer(r"\[\[https://namu\.wiki/w/([^\]|?]+)\?uuid=[^|\]]*\|(r\d+)\]\]", code):
            item = {"document": m.group(1), "revision": m.group(2)}
            if item not in attributions:
                attributions.append(item)

    sec = args.section
    mains = [x.strip() for x in (args.main or sec).split(",") if x.strip()]

    def is_main(num):
        return any(num == m or num.startswith(m + ".") for m in mains)

    main_secs = [s for s in sections if is_main(s["number"])]
    other_secs = [s for s in sections if not is_main(s["number"])]

    data = {
        "source": {
            "title": args.title,
            "url": namu_url,
            "fetched_via": moe_url,
            "fetched_at": fetched_at,
            "last_modified": last_mod,
            "last_modified_note": "namu.moe 화면의 '최근 수정 시각' 값(미러가 가진 판 기준)",
            "license": "CC BY-NC-SA 2.0 KR",
            "attribution_from_other_documents": attributions,
        },
        "outline": outline,
        "notes": {
            "cell_text": "화면 글자 그대로. 셀 안 줄바꿈(<br>)은 \\n, 공백 여러 칸은 한 칸.",
            "merged_cells": "rowspan/colspan 은 값을 되풀이해 채움. 원래 합쳐진 칸은 merged_cells(row 는 rows 기준 0부터).",
            "footnotes": "셀 · 문단의 [n] 표시는 뺐고 footnotes 에 본문과 불린 위치를 둠.",
            "strikethrough": "취소선(<del>) 글자는 ~~ ~~ 로 감쌈(지금은 문단 · 각주에만 있음, 표 안에는 없음).",
            "section_text": "sections[].text 는 그 절의 표 밖 문단 글(목록은 줄바꿈으로 나눔).",
            "main_section": sec,
            "main_sections": mains,
            "repairs": "원문 표의 칸 수가 머리글과 안 맞는 행만 고침(repairs). 고친 행은 uncertain_rows 에 까닭과 함께 적음(row 는 rows 기준 0부터).",
        },
        "sections": main_secs,
        "other_sections": other_secs,
        "footnotes": [
            {"number": k, "text": v, "referenced_in": fn_refs.get(k, [])}
            for k, v in sorted(footnotes.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)
        ],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out_path)), exist_ok=True)
    with open(args.out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(data))
        f.write("\n")

    n_tables = sum(len(s["tables"]) for s in sections)
    n_rows = sum(t["row_count"] for s in sections for t in s["tables"])
    print(f"sections={len(sections)} tables={n_tables} rows={n_rows} footnotes={len(footnotes)}", file=sys.stderr)


if __name__ == "__main__":
    main()
