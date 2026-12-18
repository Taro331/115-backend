# Week 3 多步執行 log

## 任務
先抓 https://example.com，找出 More information 連結的網址，再抓那個網址，最後說明兩個頁面的差異。

## 每一步的紀錄
| Step | 送出 messages 數 | type | 模型建議 | 程式執行結果 |
|---|---|---|---|---|
| 1 | 1 則 [user] | tool_call | http_get({"url":"https://example.com"}) | status_code 200 |
| 2 | 3 則 [user, assistant, tool] | tool_call | http_get({"url":"https://example.com/s.js"}) | status_code 200（JavaScript，內含多語言段落） |
| 3 | 5 則 [user, assistant, tool, assistant, tool] | tool_call（2 個） | http_get 抓 iana.org/help/example-domains 與 www.iana.org/domains/example | 兩個都是 status_code 200 |
| 4 | 8 則 | final | 無 | 模型整理出最終回答，沒有 tool_calls |

## messages 數量變化
1 → 3 → 5 → 8 → 9

- Step 1 → 2：多了 assistant（含 tool_calls）與 tool，共 +2
- Step 2 → 3：同樣 +2
- Step 3 → 4：這輪有 2 個工具呼叫，多了 1 個 assistant 與 2 個 tool，共 +3
- Step 4 結束：加入最終的 assistant 回答，+1，總共 9 則

## 停止原因
Step 4 的回應沒有 tool_calls（finish_reason=stop），所以迴圈停止，沒有碰到 MAX_STEPS=6。

## 觀察
Step 1 的 body_summary 裡看不到 More information 連結，因為連結是由 /s.js 以 JavaScript 動態插入的，所以模型在 Step 2 自己決定去抓 /s.js。這個路徑不是我預先設計的，是模型根據上一輪結果決定的。/s.js 內含阿拉伯文段落（lang=ar、dir=rtl），終端機顯示順序顛倒，但資料本身正常。

## 完整原始 log
見 week3_log.txt