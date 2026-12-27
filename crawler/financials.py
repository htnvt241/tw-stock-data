"""
抓財報：公開資訊觀測站「IFRSs 財務報告整季下載」（每季一個 zip，內含全部公司的 XBRL 財報，2013 年第 1 季起）

  data/financials/raw/2026Q3.json   那一季財報上的原始數字（損益、現金流量是年初累計，另存公司自己列的單季）
  data/financials/co/1101.json      每家公司一檔，已換算成單季，網站讀這個
  data/financials/index.json        各季家數、最新一季、抓取時間

用法：
  python crawler/financials.py                    # 最近兩個已結束的季
  python crawler/financials.py 2013Q1 2026Q3      # 指定範圍（含頭尾）
  python crawler/financials.py --build            # 不抓，只用 raw 重算每家公司的檔案

存檔前檢查：任何一項不通過，那一季就保留舊檔並回報錯誤（GitHub 會寄信通知執行失敗）
  - 家數不能比舊檔少超過 1%；至少 1,000 家（公布期間內的當季不限）
  - 資產 ＝ 負債 ＋ 權益：99% 以上的公司要成立（誤差 0.1% 內）
  - 營收 − 營業成本 ＝ 毛利：97% 以上的公司要成立（誤差 1% 內；生物資產損益會造成差異）
  - 重抓同一季時，總資產或營收和舊檔不同的公司不能超過 5%
"""
import datetime as dt
import html
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data"
DIR = ROOT / "financials"
LIST = "https://mopsov.twse.com.tw/mops/web/ajax_t203sb02"
URL = "https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&functionName=show_file2&fileName=tifrs-{y}Q{q}.zip&filePath=/ifrs/{y}/"
FIRST = "2013Q1"

# 欄位 → 財報科目（去掉前綴；依序取第一個有值的）。金額存千元，EPS 存元
FLOW = {                                   # 損益表、現金流量表：一段期間的數字
    "rev": ["Revenue", "OperatingRevenue"],                       # 營業收入
    "cogs": ["OperatingCosts"],                                   # 營業成本
    "gp": ["GrossProfitLossFromOperations", "GrossProfit"],       # 營業毛利
    "op": ["ProfitLossFromOperatingActivities", "NetOperatingIncomeLoss"],  # 營業利益
    "nonop": ["NonoperatingIncomeAndExpenses"],                   # 營業外收支
    "pretax": ["ProfitLossBeforeTax"],                            # 稅前淨利
    "tax": ["IncomeTaxExpenseContinuingOperations"],              # 所得稅
    "ni": ["ProfitLoss"],                                         # 稅後淨利（含非控制權益）
    "nip": ["ProfitLossAttributableToOwnersOfParent"],            # 歸屬母公司淨利
    "eps": ["BasicEarningsLossPerShare"],                         # 基本每股盈餘
    "cfo": ["CashFlowsFromUsedInOperatingActivities"],            # 營業活動現金流量
    "capex": ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "AcquisitionOfPropertyPlantAndEquipment"],  # 取得不動產廠房設備（正數＝支出）
}
STOCK = {                                  # 資產負債表：季底的數字
    "assets": ["Assets"], "liab": ["Liabilities"], "equity": ["Equity"],
    "eqp": ["EquityAttributableToOwnersOfParent"],                # 歸屬母公司權益
    "cap": ["OrdinaryShare", "IssuedCapital", "CapitalStock"],    # 普通股股本
    "cash": ["CashAndCashEquivalents"], "inv": ["Inventories"],   # 現金、存貨
    "ar": None,                                                   # 應收票據＋帳款（含關係人）
    "cl": ["CurrentContractLiabilities"],                         # 合約負債－流動
}
AR = ["NotesReceivableNet", "NotesReceivableDueFromRelatedPartiesNet", "NotesReceivableDuefromRelatedPartiesNet",
      "AccountsReceivableNet", "AccountsReceivableDueFromRelatedPartiesNet", "AccountsReceivableDuefromRelatedPartiesNet"]
CASHFLOW = ("cfo", "capex")
FIELDS = list(FLOW) + list(STOCK)
WANT = {n for v in [*FLOW.values(), *STOCK.values()] if v for n in v} | set(AR)
PREFIX = re.compile(r"^(ifrs|ifrs-full|tifrs-bsci-\w+|tifrs-SCF)$")
CTX = re.compile(r"^(?:AsOf(\d{8})|From(\d{8})To(\d{8}))$")


class DataError(RuntimeError):
    """資料有問題：不更新檔案"""


# ── 讀一家公司的財報 ──────────────────────────────────────────────
def facts(s: str):
    """逐一回傳 (前綴, 科目, 期間, 數值)；數值單位是元（EPS 為元／股）"""
    if "ix:nonFraction" in s or "ix:nonfraction" in s:                 # 2019 年起：網頁格式（iXBRL）
        for a, body in re.findall(r"<ix:nonFraction\b([^>]*[^/])>(.*?)</ix:nonFraction>", s, re.S | re.I):
            at = dict(re.findall(r"([\w:]+)\s*=\s*[\"']([^\"']*)[\"']", a))
            name = at.get("name", "")
            if ":" not in name or name.split(":")[1] not in WANT:
                continue
            t = html.unescape(re.sub(r"<[^>]+>", "", body)).replace(",", "").strip()
            if t in ("-", "－", "—"):
                t = "0"
            if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", t):
                continue
            v = float(t) * 10 ** int(at.get("scale") or 0) * (-1 if at.get("sign") == "-" else 1)
            yield (*name.split(":"), at.get("contextRef", ""), v)
    else:                                                              # 2018 年以前：XML
        for p, n, a, t in re.findall(r"<([\w\-]+):(\w+)\b([^>]*?contextRef=[^>]*[^/])>([^<]*)<", s):
            c = re.search(r"contextRef=[\"']([^\"']+)", a)
            if n in WANT and c and re.fullmatch(r"\s*-?\d*\.?\d+\s*", t):
                yield p, n, c.group(1), float(t)


def qend(k: str) -> str:
    return k[:4] + {"1": "0331", "2": "0630", "3": "0930", "4": "1231"}[k[5]]


def parse(s: str, k: str) -> dict | None:
    """{"y": 年初累計, "q": 公司自己列的單季（只有第 2、3 季有）, "b": 季底}，沒有的科目是 None"""
    end, y0 = qend(k), k[:4] + "0101"
    q0 = k[:4] + {"1": "0101", "2": "0401", "3": "0701", "4": "1001"}[k[5]]
    got: dict[tuple, float] = {}
    for p, n, c, v in facts(s):
        m = CTX.match(c)
        if not m or not PREFIX.match(p):                               # 有附加維度（例如單一權益項目）的不要
            continue
        w = "b" if m.group(1) == end else "y" if (m.group(2), m.group(3)) == (y0, end) else \
            "q" if (m.group(2), m.group(3)) == (q0, end) else None
        if w:
            got.setdefault((w, n), v)
            if w == "y" and q0 == y0:
                got.setdefault(("q", n), v)
    pick = lambda w, names: next((got[w, n] for n in names if (w, n) in got), None)
    out = {}
    for w in ("y", "q"):
        out[w] = {f: pick(w, n) for f, n in FLOW.items() if w == "y" or f not in CASHFLOW}
    out["b"] = {f: pick("b", n) for f, n in STOCK.items() if n}
    ar = [got["b", n] for n in AR if ("b", n) in got]
    out["b"]["ar"] = sum(ar) if ar else None
    if out["b"]["assets"] is None:
        return None
    if out["y"]["capex"] is not None:
        out["y"]["capex"] = -out["y"]["capex"] or 0.0
    for d in out.values():
        for f, v in d.items():
            if v is not None:
                d[f] = round(v, 2) if f == "eps" else round(v / 1000)
    return out


# ── 整季 ──────────────────────────────────────────────────────
def get(url: str, timeout: int = 900) -> bytes:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
                return r.read()
        except OSError as ex:
            err = ex
        print(f"  讀取失敗（{err}），{20 * (attempt + 1)} 秒後重試")
        time.sleep(20 * (attempt + 1))
    raise DataError(f"讀取失敗：{url}（{err}）")


def companies() -> set[str]:
    """2020 年以後出現在月營收彙總表的上市櫃公司"""
    return {c for p in (ROOT / "revenue").glob("[0-9]*.json") for c in json.loads(p.read_text(encoding="utf-8"))["rows"]}


def read_zip(data: bytes, k: str, codes: set[str]) -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        text = re.sub(r"<[^>]+>|\s+", " ", data[:600].decode("utf-8", "replace")).strip()
        raise DataError(f"{k}：下載到的不是完整的壓縮檔（{len(data) / 1e6:.1f} MB，開頭「{text[:80]}」）")
    best = {}                                                          # 合併 cr > 個體 ir > 其他
    for n in z.namelist():
        m = re.search(r"-(cr|ir|er)-(\d{4})-" + k + r"\.\w+$", n)
        if m and m.group(2) in codes:
            rank = {"cr": 0, "ir": 1, "er": 2}[m.group(1)]
            if m.group(2) not in best or rank < best[m.group(2)][0]:
                best[m.group(2)] = (rank, n)
    rows = {}
    for c, (_, n) in sorted(best.items()):
        r = parse(z.read(n).decode("utf-8", "replace"), k)
        if r:
            rows[c] = r
        else:
            print(f"  {k} {c}：讀不到總資產，略過（{n}）")
    return rows


def ratio(ok: list[bool]) -> float:
    return sum(ok) / len(ok) if ok else 1.0


def check(k: str, new: dict, old: dict, recent: bool) -> None:
    if len(new) < len(old) * 0.99 or (len(new) < 1000 and not recent):
        raise DataError(f"{k}：只有 {len(new)} 家（舊檔 {len(old)} 家）")
    b = [r["b"] for r in new.values()]
    bal = ratio([abs(x["assets"] - x["liab"] - x["equity"]) <= abs(x["assets"]) * 0.001 + 2 for x in b if None not in (x["liab"], x["equity"])])
    y = [r["y"] for r in new.values()]
    gp = ratio([abs(x["rev"] - x["cogs"] - x["gp"]) <= abs(x["rev"]) * 0.01 + 2 for x in y if None not in (x["rev"], x["cogs"], x["gp"])])
    both = [c for c in new if c in old]
    chg = 1 - ratio([(new[c]["b"]["assets"], new[c]["y"]["rev"]) == (old[c]["b"]["assets"], old[c]["y"]["rev"]) for c in both])
    print(f"  {k}：{len(new)} 家，資產平衡 {bal:.1%}，毛利相符 {gp:.1%}，和舊檔不同 {chg:.1%}")
    few = 2 / max(len(new), 1)                                         # 公布初期家數很少，容許 2 家以內
    if new and (1 - bal > max(0.01, few) or 1 - gp > max(0.03, few)):
        raise DataError(f"{k}：資產平衡 {bal:.1%}、毛利相符 {gp:.1%}，低於標準")
    if len(both) >= 100 and chg > 0.05:
        raise DataError(f"{k}：{chg:.1%} 的公司和舊檔不同，太多了")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")


def pack(r: dict) -> list:
    return [[r["y"][f] for f in FLOW], [r["q"].get(f) for f in FLOW], [r["b"][f] for f in STOCK]]


def load(k: str) -> dict:
    p = DIR / "raw" / f"{k}.json"
    if not p.exists():
        return {}
    j = json.loads(p.read_text(encoding="utf-8"))
    if j["flow"] != list(FLOW) or j["stock"] != list(STOCK):
        raise DataError(f"{k}：舊檔欄位和程式不同，要先決定怎麼轉換")
    return {c: {"y": dict(zip(FLOW, y)), "q": dict(zip(FLOW, q)), "b": dict(zip(STOCK, b))} for c, (y, q, b) in j["rows"].items()}


# ── 換算單季，每家公司一檔 ─────────────────────────────────────
def shift(k: str, n: int) -> str:
    t = int(k[:4]) * 4 + int(k[5]) - 1 + n
    return f"{t // 4}Q{t % 4 + 1}"


def single(k: str, cur: dict, prev: dict | None) -> list:
    """單季數字：第 1 季＝累計；第 2、3 季用公司自己列的單季；其餘＝本季累計 − 上季累計。缺上一季就是 None"""
    out = []
    for f in FLOW:
        v, q = cur["y"][f], cur["q"].get(f)
        if k[5] == "1":
            out.append(v)
        elif k[5] in "23" and q is not None:
            out.append(q)
        elif v is None or prev is None or prev["y"][f] is None:
            out.append(None)
        else:
            out.append(round(v - prev["y"][f], 2) if f == "eps" else v - prev["y"][f])
    return out + [cur["b"][f] for f in STOCK]


def build() -> dict:
    ks = sorted(p.stem for p in (DIR / "raw").glob("*.json"))
    raw = {k: load(k) for k in ks}
    cos: dict[str, dict] = {}
    for k in ks:
        prev = raw.get(shift(k, -1), {}) if k[5] != "1" else {}
        for c, r in raw[k].items():
            cos.setdefault(c, {})[k] = single(k, r, prev.get(c))
    for c, q in cos.items():
        dump(DIR / "co" / f"{c}.json", {"code": c, "unit": "千元", "fields": FIELDS, "q": q})
    old = json.loads((DIR / "index.json").read_text(encoding="utf-8")) if (DIR / "index.json").exists() else {}
    index = {"unit": "千元", "fields": FIELDS, "quarters": {k: len(raw[k]) for k in ks}, "latest": {c: max(q) for c, q in sorted(cos.items())},
             "updated": old.get("updated", {})}
    return index


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)
    args = [a for a in sys.argv[1:] if a]
    last = max(k for k in (f"{y}Q{q}" for y in (now.year - 1, now.year) for q in "1234") if qend(k) < f"{now:%Y%m%d}")
    errors, done = [], []
    if args != ["--build"]:
        if any(not re.fullmatch(r"20\d\dQ[1-4]", a) for a in args) or len(args) not in (0, 1, 2):
            print("季別要寫成 2026Q3 這種格式")
            return 1
        a, b = (args[0], args[-1]) if args else (shift(last, -1), last)
        want, k = [], a
        while k <= b:
            want.append(k)
            k = shift(k, 1)
        have = set(re.findall(r"tifrs-(\d{4}Q\d)\.zip", get(LIST, 90).decode("utf-8", "replace")))
        if len(have) < 40:
            print("::error::觀測站下載頁的格式可能改了，找不到各季檔案")
            return 1
        codes = companies()
        for k in want:
            if k not in have:
                print(f"  {k}：觀測站還沒有檔案")
                continue
            try:
                old = load(k)
                new = read_zip(get(URL.format(y=k[:4], q=k[5])), k, codes)
                check(k, new, old, recent=k >= shift(last, -1))
                if new:
                    dump(DIR / "raw" / f"{k}.json", {"quarter": k, "unit": "千元", "flow": list(FLOW), "stock": list(STOCK),
                                                     "rows": {c: pack(r) for c, r in new.items()}})
                    done.append(k)
            except DataError as ex:
                errors.append(str(ex))
            time.sleep(10)
    index = build()
    index["updated"].update({k: f"{now:%Y-%m-%d %H:%M}" for k in done})
    dump(DIR / "index.json", index)
    print("完成：", done, "公司檔", len(index["latest"]))
    for e in errors:
        print("::error::" + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
