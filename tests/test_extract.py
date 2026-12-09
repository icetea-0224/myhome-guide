"""추출기의 표 칸 맞추기(합친 칸 · 원문 오류 고치기) 확인. python -m unittest discover -s tests"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from extract_namu_tables import TreeBuilder, parse_table  # noqa: E402

HEAD = "<tr style='background-color:#c0ffee'><td>이름</td><td>Lv</td><td>재료</td><td>경험치</td><td>기타</td></tr>"


def table(body):
    tb = TreeBuilder()
    tb.feed(f"<table>{HEAD}{body}</table>")
    return parse_table(tb.root.find_all("table")[0])


class ParseTableTest(unittest.TestCase):
    def test_rowspan_filled(self):
        t = table("<tr><td>가</td><td rowspan='2'>1/1</td><td>밀(1)<br>1골드</td><td>3</td><td>x</td></tr>"
                  "<tr><td>나</td><td>밀(2)</td><td>4</td><td>y</td></tr>")
        self.assertEqual(t["headers"], ["이름", "Lv", "재료", "경험치", "기타"])
        self.assertEqual(t["rows"], [["가", "1/1", "밀(1)\n1골드", "3", "x"], ["나", "1/1", "밀(2)", "4", "y"]])
        self.assertEqual(t["repairs"], [])
        self.assertEqual(t["uncertain_rows"], [])

    def test_duplicate_spanned_cells_dropped(self):
        """재봉틀 꼴: 둘째 행이 윗행의 합친 칸(Lv · 재료)을 또 적음 → 빼고 맞춤."""
        t = table(
            "<tr><td>가봉 원피스</td><td rowspan='4'>28/5</td><td rowspan='2'>고무(6)</td><td>12322</td><td>여</td></tr>"
            "<tr><td>가봉 바지</td><td rowspan='4'>28/5</td><td rowspan='2'>고무(6)</td><td>12322</td><td>남</td></tr>"
            "<tr><td>원피스</td><td>별(2)</td><td>180</td><td>여</td></tr>"
            "<tr><td>반바지</td><td>별(2)</td><td>180</td><td>남</td></tr>"
            "<tr><td>체어</td><td>29/6</td><td>천(2)</td><td>545</td><td>2x2</td></tr>"
        )
        self.assertEqual(len(t["headers"]), 5)
        self.assertEqual(t["rows"], [
            ["가봉 원피스", "28/5", "고무(6)", "12322", "여"],
            ["가봉 바지", "28/5", "고무(6)", "12322", "남"],
            ["원피스", "28/5", "별(2)", "180", "여"],
            ["반바지", "28/5", "별(2)", "180", "남"],
            ["체어", "29/6", "천(2)", "545", "2x2"],
        ])
        self.assertEqual(t["irregular_rows"], [])
        self.assertEqual([u["row"] for u in t["uncertain_rows"]], [1])
        self.assertEqual(t["repairs"][0]["kind"], "dropped_duplicate_spanned_cells")
        self.assertEqual(t["repairs"][0]["columns"], ["Lv", "재료"])

    def test_missing_cell_after_ended_rowspan(self):
        """도자기 물레 꼴: 합친 칸이 끝난 바로 다음 행에 그 칸이 없음 → 그 자리를 빈칸으로."""
        t = table(
            "<tr><td>그릇</td><td rowspan='2'>28/4</td><td>점토(2)</td><td>233</td><td>2차</td></tr>"
            "<tr><td>비누</td><td>라벤더(5)</td><td>990</td><td>2x2</td></tr>"
            "<tr><td>러그</td><td>토끼털(5)</td><td>?</td><td>4x2</td></tr>"
        )
        self.assertEqual(t["rows"][2], ["러그", "", "토끼털(5)", "?", "4x2"])
        self.assertEqual(t["repairs"], [{"row": 2, "kind": "blank_after_ended_rowspan", "columns": ["Lv"]}])
        self.assertEqual([u["row"] for u in t["uncertain_rows"]], [2])

    def test_missing_cell_padded_at_end(self):
        t = table("<tr><td>가</td><td>1/1</td><td>밀</td><td>3</td></tr>")
        self.assertEqual(t["rows"], [["가", "1/1", "밀", "3", ""]])
        self.assertEqual(t["repairs"][0]["kind"], "padded_at_end")
        self.assertEqual(t["irregular_rows"], [{"row": 0, "missing_cols": ["기타"]}])


if __name__ == "__main__":
    unittest.main()
