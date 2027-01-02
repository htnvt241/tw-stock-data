# tw-stock-data

台股共用資料 repo，資料格式與檢查規則見 README.md。使用者用繁體中文溝通。

## 誰在使用（改格式、檔名、路徑前必看）

| 資料 | 使用的網站 | 用途 |
|---|---|---|
| `data/revenue/`（各月檔案與 `index.json` 的 `latest_complete`） | `htnvt241/insiders` | 多空信號的月營收年增率、營收創 12 個月新高：`crawler/bull.py`（產生 `data/bull.json`）、`crawler/stock_data.py`（產生 `data/stock/`）。直接讀 main 分支的檔案，格式不符會讓 insiders 執行失敗 |
| `data/revenue/co/`（每家公司月營收） | `htnvt241/value-line-report` | 「財報圖表」分頁 `js/fin-data.js`，瀏覽器直接讀 main 分支。欄位或單位不符會顯示錯誤 |
| `data/financials/co/`（每家公司單季財報） | `htnvt241/value-line-report` | 同上 |
| `data/financials/co/`（每家公司單季財報） | `htnvt241/tw-earnings` | 歷史單季毛利率、營益率、EPS：`fetch_shared.py` 每天數次讀 main 分支，用到 rev、gp、op、eps 和 unit（千元），不符就停止更新並通知 |

- 新增使用者時，在這張表登記，並在該網站的 repo 註明依賴這裡。
- 已有使用者的檔案，只能新增欄位或新檔案；要改名、改單位、改欄位順序或刪除，先改好所有使用的網站。

## 規則

- 檢查不通過時保留舊檔並讓執行失敗，不要為了讓流程通過而放寬門檻。
- 新增一種資料時，放在 `data/<名稱>/`，抓取程式放 `crawler/<名稱>.py`，並附存檔前檢查和測試。
- 做過的驗證（不論結果）寫進 README「已做過的評估」。
- 測試：`python -m unittest discover -s tests`
