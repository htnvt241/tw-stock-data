import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "crawler"))
import financials as f  # noqa: E402


def ix(name, ctx, val, scale="3", sign=""):
    return f'<ix:nonFraction name="{name}" contextRef="{ctx}" scale="{scale}" unitRef="TWD"{sign and " sign=" + chr(34) + "-" + chr(34)}> {val}</ix:nonFraction>'


HTML = "".join([
    ix("ifrs-full:Assets", "AsOf20260930", "1,000"), ix("ifrs-full:Assets", "AsOf20250930", "900"),
    ix("ifrs-full:Liabilities", "AsOf20260930", "400"), ix("ifrs-full:Equity", "AsOf20260930", "600"),
    ix("ifrs-full:Equity", "AsOf20260930_RetainedEarningsMember", "5"),
    ix("tifrs-bsci-ci:NotesReceivableNet", "AsOf20260930", "10"), ix("tifrs-bsci-ci:AccountsReceivableNet", "AsOf20260930", "20"),
    ix("tifrs-notes:Inventories", "AsOf20260930", "77"),
    ix("ifrs-full:Revenue", "From20260701To20260930", "300"), ix("ifrs-full:Revenue", "From20260101To20260930", "800"),
    ix("ifrs-full:ProfitLoss", "From20260701To20260930", "50", sign="-"),
    ix("ifrs-full:BasicEarningsLossPerShare", "From20260701To20260930", "0.24", scale="0"),
    ix("ifrs-full:CashFlowsFromUsedInOperatingActivities", "From20260101To20260930", "120"),
    ix("ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "From20260101To20260930", "70", sign="-"),
])
XML = """<ifrs:Assets contextRef="AsOf20130331" decimals="-3" unitRef="TWD">5000000</ifrs:Assets>
<tifrs-bsci-ci:OperatingRevenue contextRef="From20130101To20130331" decimals="-3" unitRef="TWD">1234000</tifrs-bsci-ci:OperatingRevenue>
<ifrs:ProfitLoss contextRef="From20130101To20130331" decimals="-3" unitRef="TWD">-8000</ifrs:ProfitLoss>"""


class Parse(unittest.TestCase):
    def test_html(self):
        r = f.parse(HTML, "2026Q3")
        self.assertEqual((r["b"]["assets"], r["b"]["equity"], r["b"]["ar"], r["b"]["inv"]), (1000, 600, 30, None))
        self.assertEqual((r["y"]["rev"], r["q"]["rev"], r["q"]["ni"], r["q"]["eps"]), (800, 300, -50, 0.24))
        self.assertEqual((r["y"]["cfo"], r["y"]["capex"]), (120, 70))

    def test_xml(self):
        r = f.parse(XML, "2013Q1")
        self.assertEqual((r["b"]["assets"], r["y"]["rev"], r["q"]["rev"], r["q"]["ni"]), (5000, 1234, 1234, -8))

    def test_wrong_quarter(self):
        self.assertIsNone(f.parse(HTML, "2026Q2"))


class Single(unittest.TestCase):
    def row(self, **y):
        return {"y": {**dict.fromkeys(f.FLOW), **y}, "q": dict.fromkeys(f.FLOW), "b": dict.fromkeys(f.STOCK)}

    def test_q4(self):
        out = dict(zip(f.FIELDS, f.single("2025Q4", self.row(rev=100, eps=1.0, cfo=9), self.row(rev=70, eps=1.36, cfo=12))))
        self.assertEqual((out["rev"], out["eps"], out["cfo"], out["gp"]), (30, -0.36, -3, None))

    def test_missing_previous(self):
        self.assertIsNone(f.single("2025Q4", self.row(rev=100), None)[0])
        self.assertEqual(f.single("2025Q1", self.row(rev=100), None)[0], 100)

    def test_reported_first(self):
        cur = self.row(rev=100); cur["q"]["rev"] = 41
        self.assertEqual(f.single("2025Q2", cur, self.row(rev=60))[0], 41)


class Check(unittest.TestCase):
    def rows(self, n, assets=10):
        return {str(i): f.parse(HTML, "2026Q3") | {"b": {**dict.fromkeys(f.STOCK), "assets": assets, "liab": 4, "equity": 6}} for i in range(n)}

    def test_ok_and_bad(self):
        f.check("x", self.rows(1200), self.rows(1200), False)
        with self.assertRaises(f.DataError):
            f.check("x", self.rows(1100), self.rows(1200), False)      # 家數變少
        few = self.rows(20)
        few["0"]["b"]["assets"] = 99
        f.check("x", few, {}, True)                                    # 公布初期：1 家不平衡不擋
        with self.assertRaises(f.DataError):
            f.check("x", self.rows(1200, 99), {}, False)               # 不平衡


if __name__ == "__main__":
    unittest.main()
