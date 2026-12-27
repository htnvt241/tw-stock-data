"""
抓月營收：公開資訊觀測站「每月營收彙總表」（上市／上櫃、國內／國外公司，共 4 頁）
存成 data/revenue/YYYYMM.json（西元年月）和 data/revenue/index.json（各月家數、是否到齊），
並整理成每家公司一檔 data/revenue/co/代號.json（內容和各月檔案相同，給網頁查單一公司用）。

用法：
  python crawler/revenue.py           # 上個月（台灣時間），並重抓再前一個月（公司事後更正）
  python crawler/revenue.py 202611    # 指定月份

資料檢查：任何一項不通過就保留舊檔、結束並回報錯誤（GitHub 會寄信通知執行失敗）
  - 4 頁都要讀到；單位要是千元；每一列前幾欄要能解析
  - 家數不能比舊檔少超過 1%
  - 「去年當月營收」要和去年同月檔案的營收大致相符（≥ 85%，歷史實際值 94% 以上），防止網站改欄位而讀錯欄
  - 同一月份重抓時，營收和舊檔不同的公司不能超過 5%
  - 每月 11 日起還沒有任何資料、或 15 日起還沒到齊 → 失敗（法定期限是次月 10 日，遇假日順延）
"""
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "data" / "revenue"
URL = "https://mopsov.twse.com.tw/nas/t21/{market}/t21sc03_{y}_{m}_{kind}.html"
PAGES = [(market, kind) for market in ("sii", "otc") for kind in (0, 1)]
FIELDS = ["當月營收", "去年當月營收"]
COMPLETE = 0.97       # 家數達到上一個到齊月份的 97% 就算到齊
MAX_LOST = 0.01
MIN_LAST_YEAR = 0.85
MAX_CHANGED = 0.05


class DataError(RuntimeError):
    """資料有問題：不更新檔案"""


def shift(ym: str, n: int) -> str:
    k = int(ym[:4]) * 12 + int(ym[4:]) - 1 + n
    return f"{k // 12}{k % 12 + 1:02d}"


def fetch(url: str) -> str | None:
    """網頁內容；這一頁還沒產生（404）回傳 None"""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("cp950", "replace")
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
            err = ex
        except OSError as ex:
            err = ex
        if attempt < 3:
            print(f"  讀取失敗（{err}），{15 * (attempt + 1)} 秒後重試")
            time.sleep(15 * (attempt + 1))
    raise DataError(f"讀取失敗：{url}（{err}）")


def text(html: str) -> str:
    return re.sub(r"<[^>]+>|&nbsp;|\s", "", html)


def number(html: str) -> int | None:
    s = text(html).replace(",", "")
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def parse(html: str, where: str) -> dict[str, list[int]]:
    """{代號: [當月營收, 去年當月營收]}（千元）"""
    rows = {}
    for tr in re.split(r"<tr[^>]*>", html, flags=re.I):
        td = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
        if len(td) < 10 or not re.fullmatch(r"\d{4}", text(td[0])):
            continue
        code, now, last_year = text(td[0]), number(td[2]), number(td[4])
        if now is None or last_year is None:
            raise DataError(f"{where}：{code} 的營收不是數字，網頁格式可能改了")
        rows[code] = [now, last_year]
    if rows and "千元" not in text(html):
        raise DataError(f"{where}：找不到「單位：千元」，網頁格式可能改了")
    return rows


def fetch_month(ym: str) -> dict[str, list[int]]:
    rows = {}
    for market, kind in PAGES:
        url = URL.format(market=market, y=int(ym[:4]) - 1911, m=int(ym[4:]), kind=kind)
        html = fetch(url)
        page = parse(html, f"{ym} {market}_{kind}") if html else {}
        print(f"  {ym} {market}_{kind}：{len(page)} 家{'' if html else '（這一頁還沒有）'}")
        rows.update(page)
        time.sleep(2)
    return rows


def load(ym: str) -> dict[str, list[int]]:
    path = DIR / f"{ym}.json"
    return json.loads(path.read_text(encoding="utf-8"))["rows"] if path.exists() else {}


def check(ym: str, new: dict, old: dict, last_year: dict) -> None:
    if len(new) < len(old) * (1 - MAX_LOST):
        raise DataError(f"{ym}：只抓到 {len(new)} 家，比原有的 {len(old)} 家少太多")
    both = [c for c in new if c in old]
    changed = sum(new[c][0] != old[c][0] for c in both)
    if changed > max(5, len(both) * MAX_CHANGED):
        raise DataError(f"{ym}：{len(both)} 家裡有 {changed} 家的營收和舊檔不同，太多了")
    both = [c for c in new if c in last_year]
    same = sum(new[c][1] == last_year[c][0] for c in both)
    if len(both) >= 20 and same < len(both) * MIN_LAST_YEAR:
        raise DataError(f"{ym}：去年當月營收只有 {same}/{len(both)} 家和去年的檔案相同，欄位可能讀錯")


def dump(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def save(ym: str, rows: dict) -> None:
    dump(DIR / f"{ym}.json", {"month": ym, "unit": "千元", "fields": FIELDS, "rows": dict(sorted(rows.items()))})


def build_index() -> dict:
    """各月家數與是否到齊；使用的網站應該只用 latest_complete 以前的月份"""
    months, base = {}, 0
    for path in sorted(DIR.glob("[0-9]" * 6 + ".json")):
        n = len(load(path.stem))
        complete = n >= base * COMPLETE
        if complete:
            base = n
        months[path.stem] = {"count": n, "complete": complete}
    index = {"latest_complete": max(m for m, v in months.items() if v["complete"]), "months": months}
    dump(DIR / "index.json", index)
    return index


def build_companies() -> int:
    """每家公司一檔（由各月檔案整理，不另外抓）；回傳內容有變的家數"""
    months = {p.stem: load(p.stem) for p in sorted(DIR.glob("[0-9]" * 6 + ".json"))}
    out: dict[str, dict] = {}
    for ym, rows in months.items():
        for code, v in rows.items():
            out.setdefault(code, {})[ym] = v
    folder = DIR / "co"
    folder.mkdir(exist_ok=True)
    changed = 0
    for code, m in out.items():
        path = folder / f"{code}.json"
        before = path.read_bytes() if path.exists() else None
        dump(path, {"code": code, "unit": "千元", "fields": FIELDS, "m": m})
        changed += path.read_bytes() != before
    for path in folder.glob("*.json"):
        if path.stem not in out:
            path.unlink()
    return changed


def update(ym: str) -> int:
    new, old = fetch_month(ym), load(ym)
    if not new:
        if old:
            raise DataError(f"{ym}：原本有 {len(old)} 家，這次卻一家都沒抓到")
        return 0
    check(ym, new, old, load(shift(ym, -12)))
    if new != old:
        save(ym, new)
    print(f"{ym}：{len(old)} → {len(new)} 家")
    return len(new)


def main() -> int:
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).date()
    if len(sys.argv) > 1:
        targets = [sys.argv[1]]
        if not re.fullmatch(r"20\d\d(0[1-9]|1[0-2])", targets[0]):
            print("月份要寫成西元年月，例如 202611")
            return 1
    else:
        last = shift(f"{today:%Y%m}", -1)
        targets = [shift(last, -1), last]
    errors = []
    for ym in targets:
        try:
            update(ym)
        except DataError as ex:
            errors.append(str(ex))
    index = build_index()
    print(f"每家公司一檔：{build_companies()} 家有更新")
    if len(sys.argv) == 1:
        got = index["months"].get(last, {"count": 0, "complete": False})
        if today.day >= 11 and not got["count"]:
            errors.append(f"{last}：已過公布期限，還是沒有任何資料")
        elif today.day >= 15 and not got["complete"]:
            errors.append(f"{last}：已過公布期限，只有 {got['count']} 家，還沒到齊")
    print("最新到齊月份：", index["latest_complete"])
    for e in errors:
        print("::error::" + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
