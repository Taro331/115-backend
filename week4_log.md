\# Week 4 多工具與錯誤回填



\## 成功案例（week4\_success\_log.txt）

任務：先用 read\_file 讀取 hello.txt，再用 http\_get 抓取 https://example.com，最後各用一句話說明兩次結果。



| Step | type | 工具 | ok | messages | 結果 |

|---|---|---|---|---|---|

| 1 | tool\_call | read\_file | True | 1 -> 3 | {"path": "hello.txt", "text": "這是 Week 4 的測試檔案。"} |

| 2 | tool\_call | http\_get | True | 3 -> 5 | status\_code 200，body\_summary 開頭為 `<!doctype html><html lang=en><head>...` |

| 3 | final | 無 | 無 | 5 | 回應沒有 tool\_calls，停止 |



\- 兩次工具呼叫都是 ok True

\- 最後 reply：read\_file 讀取 hello.txt 成功，內容為「這是 Week 4 的測試檔案。」；http\_get 抓取 https://example.com 成功，HTTP 狀態碼 200，內容是以 `<!doctype html>` 開頭的標準 HTML 頁面



\## 失敗案例（week4\_fail\_log.txt）

任務：先用 read\_file 讀取 missing\_notes.txt；如果讀不到，就改用 http\_get 抓取 https://example.com，並說明兩次結果的差別。



| Step | type | 工具 | ok | messages | 結果 |

|---|---|---|---|---|---|

| 1 | tool\_call | read\_file | \*\*False\*\* | 1 -> 3 | error.type: \*\*file\_not\_found\*\*，error.message: no file at missing\_notes.txt |

| 2 | tool\_call | http\_get | True | 3 -> 5 | status\_code 200 |

| 3 | final | 無 | 無 | 5 | 回應沒有 tool\_calls，停止 |



\### 失敗被捕捉並回填

\- Step 1 的 read\_file 找不到檔案，dispatch 沒有拋出例外，而是回傳 ok False 與 error.type file\_not\_found

\- 這份失敗紀錄被轉成 JSON 字串，放進 role "tool" 的 content，所以 messages 從 1 增加到 3，程式沒有中斷

\- Step 2 模型讀到錯誤後，依任務指示改用 http\_get，成功取得 200



\### 下一輪回應有引用那個錯誤

最後的 reply 寫到：read\_file 讀取 missing\_notes.txt 失敗，回傳 ok: false，錯誤類型 file\_not\_found，訊息為 no file at missing\_notes.txt，原因是工作目錄中沒有這個檔案。並說明失敗純粹是因為目標檔案不存在，不是網路問題。



\## messages 數量變化

成功與失敗兩次都是 1 -> 3 -> 5。失敗那筆和成功那筆一樣，各佔一則 tool 訊息。



\## 我的觀察

\- dispatch 用 return fail(...) 而不是 raise：例外會讓程式在 dispatch 當場結束，模型收不到任何東西；回傳失敗信封後，模型能在下一輪讀到錯誤並決定下一步

\- ok 代表工具有沒有把工作做完，不是結果好不好。對方回 404 仍是 ok True（HTTP 交易完成，答案是 404）；unknown\_tool 是 ok False（工具根本沒開始跑）

\- 模型的 reply 有區分「本機檔案不存在」與「網路請求成功」，是因為 error.type 和 error.message 提供了足夠的資訊

