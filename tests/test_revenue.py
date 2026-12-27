import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "crawler"))
import revenue as r  # noqa: E402


def page(rows, unit="單位：千元"):
    body = "".join(f"<tr align=right><td align=center>{c}</td><td>名稱</td><td nowrap>&nbsp;{a:,}</td><td>1</td>"
                   f"<td>{b:,}</td>" + "<td>0</td>" * 6 + "</tr>" for c, (a, b) in rows.items())
    return f"<table><tr><td>{unit}</td></tr>{body}<tr><th>合計</th><td>9</td></tr></table>"


BASE = {f"{1000 + i}": [5000 + i, 4000 + i] for i in range(200)}


class Test(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(r.parse(page({"2330": [1234567, -89]}), "x"), {"2330": [1234567, -89]})
        self.assertEqual(r.parse("<p>查無資料</p>", "x"), {})

    def test_parse_format_change(self):
        with self.assertRaises(r.DataError):
            r.parse(page({"2330": [1, 2]}, unit="單位：元"), "x")
        with self.assertRaises(r.DataError):
            r.parse(page({"2330": [1, 2]}).replace(">&nbsp;1<", ">N/A<"), "x")

    def test_check(self):
        last_year = {c: [v[1], 0] for c, v in BASE.items()}
        r.check("202611", BASE, {}, last_year)
        r.check("202611", BASE, BASE, last_year)
        few = dict(list(BASE.items())[:190])
        wrong = {c: [v[0] + 1, v[1]] for c, v in BASE.items()}
        for new, old, ly in [(few, BASE, {}), (wrong, BASE, {}), (BASE, {}, BASE)]:
            with self.assertRaises(r.DataError):
                r.check("202611", new, old, ly)

    def test_bad_fetch_keeps_file_and_index_marks_partial(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "DIR", Path(d)):
            r.save("202610", BASE)
            before = (Path(d) / "202610.json").read_bytes()
            for got in ({}, dict(list(BASE.items())[:50])):
                with mock.patch.object(r, "fetch_month", return_value=got), self.assertRaises(r.DataError):
                    r.update("202610")
            self.assertEqual((Path(d) / "202610.json").read_bytes(), before)
            with mock.patch.object(r, "fetch_month", return_value=dict(list(BASE.items())[:50])):
                r.update("202611")
            index = r.build_index()
            self.assertEqual(index["latest_complete"], "202610")
            self.assertFalse(index["months"]["202611"]["complete"])

    def test_company_files_match_months(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "DIR", Path(d)):
            r.save("202610", {"1101": [10, 9], "2330": [30, 20]})
            r.save("202611", {"2330": [31, 21]})
            self.assertEqual(r.build_companies(), 2)
            self.assertEqual(r.build_companies(), 0)  # 沒有新資料就沒有變動
            got = r.json.loads((Path(d) / "co" / "2330.json").read_text(encoding="utf-8"))
            self.assertEqual(got, {"code": "2330", "unit": "千元", "fields": r.FIELDS,
                                   "m": {"202610": [30, 20], "202611": [31, 21]}})
            r.save("202611", {"1101": [11, 9], "2330": [31, 21]})
            self.assertEqual(r.build_companies(), 1)
            self.assertEqual(set(r.build_index()["months"]), {"202610", "202611"})  # co/ 不影響各月清單

    def test_shift(self):
        self.assertEqual(r.shift("202601", -1), "202512")
        self.assertEqual(r.shift("202612", 1), "202701")


if __name__ == "__main__":
    unittest.main()
