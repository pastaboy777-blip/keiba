"""scripts/jra_zure.py(予想の並びと実際の並びのずれ)の単体テスト。架空データ tests/fixtures/jra_zure/ だけを使う。

実行: python3 -m unittest tests.test_jra_zure -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import jra_tenkai_zu as Z  # noqa: E402
import jra_zure as J  # noqa: E402

FX = str(ROOT / "tests" / "fixtures" / "jra_zure" / "races.jsonl")
D = "2026-12-12"


def pred(path):
    Z._ROWS_CACHE.clear()
    return {(r["race_id"], h["ub"]): (round(h["y1"], 9), round(h["y4"], 9), h["kubun"])
            for r in J.measure(path, D, None) for h in r["horses"]}


class TestZure(unittest.TestCase):
    def test_kubun(self):
        p = pred(FX)
        self.assertEqual(p[("202606050101", 5)][2], "条件の材料なし")   # 近5走がダ1800だけで芝1200
        self.assertEqual(p[("202606050101", 6)][2], "材料なし")         # 過去走なし
        self.assertEqual(p[("202606050102", 12)][2], "古い材料")        # 6走前より前にダ1800
        self.assertEqual(p[("202606050101", 1)][2], "通常")

    def test_toujitsu_kekka_mazenai(self):
        """当日・翌日以降の結果を書き換えても、予想は1つも変わらない。"""
        base = pred(FX)
        rows = [json.loads(x) for x in open(FX, encoding="utf-8")]
        for d in rows:
            if d["date"] >= D:
                for x in d["result"]:
                    x["corner_pos"], x["finish_pos"], x["agari_rank"] = [99, 99], 1, 1
        with tempfile.TemporaryDirectory() as td:
            alt = Path(td) / "alt.jsonl"
            alt.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in rows) + "\n", encoding="utf-8")
            self.assertEqual(pred(str(alt)), base)

    def test_zure(self):
        Z._ROWS_CACHE.clear()
        races = J.measure(FX, D, ["中山"])
        h = next(h for h in races[0]["horses"] if h["ub"] == 2)   # 実際は 1-1(先頭)
        self.assertEqual(h["a1"], 0.0)
        self.assertAlmostEqual(h["z4"], h["a4"] - h["y4"])
        md = "\n".join(J.render(races, D, ["中山"], FX))
        self.assertIn("ずれが大きい条件", md)
        self.assertIn("（参考）", md)
        self.assertEqual(J.corner_list("3-3-2-1"), [3, 3, 2, 1])


if __name__ == "__main__":
    unittest.main()
