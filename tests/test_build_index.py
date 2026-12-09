"""python -m unittest discover -s tests"""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_index  # noqa: E402

INDEX = os.path.join(ROOT, "data", "index.json")


class BuildIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = build_index.build(os.path.join(ROOT, "data"))
        with open(INDEX, encoding="utf-8", newline="") as f:
            cls.text = f.read().replace("\r\n", "\n")  # git 이 CRLF 로 꺼낸 경우
        cls.ix = json.loads(cls.text)

    def test_regenerates_identically(self):
        self.assertEqual(build_index.render(self.built), self.text,
                         "data/index.json 이 원본과 다름: python -I tools/build_index.py 로 다시 만드세요")
        # 두 번 만들어도 같음
        self.assertEqual(build_index.render(build_index.build(os.path.join(ROOT, "data"))), self.text)

    def test_contract_keys(self):
        self.assertEqual(list(self.ix), ["generated_at", "sources", "tables", "rows"])
        for s in self.ix["sources"]:
            self.assertEqual(list(s), ["id", "title", "url", "last_modified", "license"])
            self.assertTrue(s["url"].startswith("https://namu.wiki/w/"))
            self.assertEqual(s["license"], "CC BY-NC-SA 2.0 KR")
        for t in self.ix["tables"]:
            self.assertEqual(list(t), ["id", "source", "section", "title", "path", "headers", "name_col"])
        for r in self.ix["rows"]:
            self.assertEqual(list(r), ["t", "cells", "name", "uncertain"])
            self.assertIsInstance(r["uncertain"], bool)

    def test_every_row_matches_headers(self):
        tables = self.ix["tables"]
        for i, r in enumerate(self.ix["rows"]):
            t = tables[r["t"]]
            self.assertEqual(len(r["cells"]), len(t["headers"]), f"rows[{i}] {r['name']} @ {t['id']}")
            self.assertTrue(r["name"], f"rows[{i}] 이름이 빔 @ {t['id']}")
            self.assertNotIn("\n", r["name"])
            self.assertEqual(r["name"], " ".join(r["cells"][t["name_col"]].split()))

    def test_tables(self):
        tables = self.ix["tables"]
        by_id = {t["id"]: t for t in tables}
        self.assertEqual(len(by_id), len(tables))
        self.assertEqual(sum(t["source"] == "jaeryo" for t in tables), 15)
        self.assertEqual(sum(t["source"] == "jejak" for t in tables), 14)
        self.assertEqual(by_id["jaeryo:2"]["path"], "재료 › 농작물")
        self.assertEqual(by_id["jaeryo:2.7.4"]["path"], "재료 › 기타 › 빈그릇 치우기")
        self.assertEqual(by_id["jejak:2.2"]["path"], "제작 › 요리용 화덕")
        self.assertEqual(by_id["jejak:3.2"]["path"], "제작 › 업그레이드 › 요리용 화덕")
        self.assertEqual([t["id"] for t in tables if t["name_col"] != 0], ["jaeryo:2.7.5"])
        self.assertEqual(by_id["jejak:2.3"]["headers"][-1], "로빈샵 구입 비용")
        counts = {}
        for r in self.ix["rows"]:
            counts[tables[r["t"]]["id"]] = counts.get(tables[r["t"]]["id"], 0) + 1
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("jaeryo:")), 208)
        self.assertEqual(sum(v for k, v in counts.items() if k.startswith("jejak:")), 448)

    def test_uncertain_rows(self):
        tables = self.ix["tables"]
        got = [(r["name"], tables[r["t"]]["id"]) for r in self.ix["rows"] if r["uncertain"]]
        self.assertEqual(got, [("가봉을 마친 트위스트 후드 바지", "jejak:2.3"), ("해피바스 리본 스트랩 러그", "jejak:2.5")])

    def test_sewing_rows_aligned(self):
        """재봉틀 표: 원문 오류 뒤 행들이 제 칸에 있음."""
        t_index = next(i for i, t in enumerate(self.ix["tables"]) if t["id"] == "jejak:2.3")
        rows = {r["name"]: r["cells"] for r in self.ix["rows"] if r["t"] == t_index}
        self.assertEqual(rows["트위스트 후드 원피스"][1], "28/5")
        self.assertEqual(rows["트위스트 후드 원피스"][4], "180")
        self.assertEqual(rows["트위스트 후드 반바지"][5], "남성복\n염색 가능")
        self.assertEqual(rows["네이비 도트 방석 체어"][1:2] + rows["네이비 도트 방석 체어"][4:], ["29/6", "545", "2x2\n데코 94", "?골드"])
        self.assertEqual(rows["가봉을 마친 트위스트 후드 바지"][4], "12322")


if __name__ == "__main__":
    unittest.main()
