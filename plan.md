# 醫師一階刷題 galgame：目前狀態與待辦

最後更新：2026-12-31

開工只讀這份。各功能怎麼做、為什麼這樣決定、過去的回饋都在 `docs/design.md`（需要時查對應段落）；角色與台詞在 `characters.md`。

**更新方式**：做完一段，在這裡改狀態、刪掉做完的待辦；做法和理由寫進 `docs/design.md` 對應的段落。這份保持在一兩頁以內，不寫細節。

## 目前狀態

網址：https://rogerh0711.github.io/nmle/ 。10/18 起幾位朋友在用（邀請訊息 `docs/invite.md`），在「邊用邊收回饋」的階段。

已上線（括號是 `docs/design.md` 的段落）：

- **題庫**：105–115 年 42 份考卷、4,199 題可出題，CI 會抽檢（「題庫處理流程」）；瀏覽、同義詞搜尋、選項打亂、SEO 靜態頁（「題庫瀏覽與搜尋」「公開與作品集」）。
- **詳解**：110–115 年已比對 75.6%，分級顯示；105–109 年 1,770 題未經比對。兩批的名詞 12/24 都看過一遍，藥名和查不到出處的譯名以英文為準（「詳解與題目正確率」）。
- **學習功能**：錯題複習、模擬考、排行榜、收藏、筆記、不確定清單、83 個次主題；12/23 加上：考試倒數與每日目標、隨機組卷、常考排行、成績分享圖、全站各題正確率（「遊戲設計」「技術架構」）。
- **速度、手機版面與無障礙**：12/24 對照公開標準檢查過，38 個畫面用 axe 掃描零違規，CI 會擋（「技術架構」的「對照公開的網站標準」）。
- **角色**：五位學姊的立繪、台詞、各五段劇情、好感度、訊息、禮物、17 套服裝（「遊戲設計」「獎勵與商店」）。
- **聲音**：音效、七首 BGM、顏緋的反應台詞 64 句與劇情 37 句，預設靜音（「美術與內容」的「聲音」）。
- **封面**：12/23 換成新畫風，電腦版、手機版、分享預覽。中間檔在 `art/bakeoff/`，不進 repo，只有家裡 Windows 有（「美術與內容」的「封面」）。
- **帳號與安全**：Google 登入、帳號密碼登入、刪除帳號、備份檔、離線與 PWA、security review 修正（「技術架構」、`reports/security-review.md`）。

已經 commit、還沒上線（在家裡 Windows，等 Roger `git push`）：

- **試衣間**（12/25 Roger：造型當賣點）：全身試穿、沒解鎖的也能穿、穿搭圖，入口在校園地圖、商店和回合結束。README、邀請文、連結預覽的文字都提到，`docs/screenshots/outfits.webp` 是 17 套造型的一覽圖（「獎勵與商店」）。
- 顏緋的收禮台詞：每種禮物各念一次（12/25 定案）。
- 「怎麼玩」改成學姊們的漫畫，第一次打開網站才會自動出現；封面維持只有「開始」（「漫畫版說明」）。
- 網站改善（返回鍵、題庫搜尋加速、無障礙）、登入套件用到才下載、模擬考記每題花的時間。
- 題庫：52 處黏在一起的英文、3 題上下標、6 篇混進英文思考過程的詳解。pipeline 加了自動測試和原始 PDF 的雜湊。
- 斷線與慢網路：載入失敗留在原本的畫面、可以再試一次；更新後第一次離線打開不會整個打不開。
- Google 登入沒成功時說明原因和怎麼辦，自己按取消的不打擾（以前默默回到沒登入的畫面）。
- 離線打開也是登入的：以前隔天在沒網路的地方打開，會像沒登入、進度不見（紀錄還在）；離線、訊號差也登得出去（「離線打開也是登入的」）。
- 在 LINE、Dcard 裡打開時建議換瀏覽器；Safari 沒登入、寫了 20 題以上，提醒紀錄可能被清掉。
- 題庫搜尋：異名、縮寫、學名和不同寫法互通，短的字不再中一堆不相干的；題目和詳解的上下標照原卷顯示；慢手機打開題庫變快。
- 配音上線前的準備：語音的版本號用到才載入，離線快取和圖片分開（「技術架構」的「資料檔版本」）。README 換上新截圖，之後用 `npm run screenshots --prefix web` 重拍。

## 做到一半（12/25）

- **配音**：四位改成整句一次念完、重挑了聲音（捲舌輕但要有）。全部錄完、檢查完了，等 Roger 聽過說可以，可以的那位先放上網站。選擇存在 `art/voice_picks.json`。
  12/26 凌晨 Roger 聽完夏以晴全部台詞，又標了 7 句（「漂亮」「短褲」「超冷」念不清楚、兩處不該停的地方停太久、一句太慢、「下次…」尾音太短），12/31 選好 5 句，剩兩句再改一次：「乙醯輔酶 A」的 A 被剪停頓時剪掉了（已補回，程式會擋）、「啊……傘放在社辦」的「啊」太平淡（重錄成懊惱的語氣）；其他句子都可以。其他三位也檢查了不該停卻停太久的地方，剪了 13 句。

  | 角色 | 設定 | Roger 要聽的頁面 |
  | --- | --- | --- |
  | 夏以晴 | `line-I_s9b-curl`（選了 B） | `fix-yiqing.html`（2 句，不到 1 分鐘）：1 句選一個、1 句確認。確認後匯出 |
  | 沈靜澄 | `line-R_s1c` | `full-jingcheng.html`（9 分鐘） |
  | 葉縈 | `line-I_s16-fast` | `full-ying.html`（13 分鐘），最上面是後來補錄的吃醋台詞 |
  | 溫芷薰 | `line-A_s3` | `full-zhixun.html`（11 分鐘） |

  - 四位的收禮台詞在 `full-gift.html`（13 分鐘），這頁沒有「可以」能按，聽完說一聲。
  - 顏緋已經上線的有 4 句可能怪怪的（`fei-wrong-003` 學弟版、`fei-wrong-013`、`fei-story-1-05`、`fei-start-003`），重念後放在 `fei-fix.html` 新舊對照。
  - 定案後匯出：`.venv-tts/Scripts/python.exe -X utf8 art/voice_export.py <角色> <設定>`（先加 `--dry-run` 看會放哪些、缺哪些），再跑測試、commit `data/audio/`。
  - 試聽頁：家裡 Windows 開 `.venv/Scripts/python.exe -X utf8 art/voice_server.py`，再開 `http://localhost:8765/<頁面>`；手機用 Tailscale 的網址。
- 暫存腳本和封面對照圖備份在 `art/bakeoff/scratch-1224/`（只有家裡 Windows 有）。

## 待辦

**Claude**

1. **配音**：狀態見上面「做到一半」。工具和做法已經寫進 `art/README.md`、`docs/design.md`。
2. **台詞與劇情**：11/06 五位都照「台詞寫法」改寫完，等 Roger 和同學看過再決定要不要調整。
3. **全面檢查剩下的項目**（`reports/improvement-review.md`，狀態在開頭的表）：
   - 先問 Roger 要不要：一般模式的能力值（32）、匿名計數（36）。
4. **之後再說**：好感度門檻與書籤賺法（等實際升階速度的資料）、劇情 CG（要先訓練 LoRA）。

**Roger**

- **線上資料備份**：12/23 跑過第一次（存在家裡 Windows 的 `~/nmle-backups`）。之後每週一次、`db:push` 有新 migration 之前也跑（`supabase/README.md`「備份線上資料」）。
- **看線上錯誤**：每次部署隔天、還有每週備份時，照 `supabase/README.md`「查線上錯誤」查一次。
- 部署 Supabase 延後載入那版之後，在電腦和 iPhone 各登入、登出一次（真的 Google 和 Turnstile 沒辦法自動測）。
- 公開前的步驟照 `docs/launch.md`，Google 登入的「發布應用程式」現在就能做。
- 配音：聽上面「做到一半」那幾頁，哪一位可以就先放哪一位，要改的勾起來。
- 登出要不要改成只登出這台裝置：現在會連其他裝置一起登出（supabase-js 的預設值）。
- 清掉測試送進線上的假統計（`dev`，查詢本來就排除，不急）：Supabase 的 SQL Editor 執行 `delete from public.usage_daily where build = 'dev';`。
- 配音放上網站後發一次通知給朋友（10/25 發過一次）：草稿在 `docs/invite.md` 最後面。
- 看五位學姊的劇本、調整語氣（10/25：之後再說）。

**等 Roger 決定**

- 什麼時候公開、什麼時候切換到 `nmle.me`。公告已經做好（12/23），決定日期後改 `web/src/site.ts` 的 `MOVE` 就會出現；要掛一到兩週才切換，理由見 `docs/launch.md`。

## 公開前要完成

確認朋友真的會用、題庫錯誤修得差不多之後才公開（Dcard）。理由見 `docs/design.md`「公開與作品集」。暱稱、伺服器判分、回報與免責、出處標示、隱私權政策、刪除帳號、README、登入說明、CAPTCHA、security review、題庫抽檢都已完成。步驟和規定整理在 `docs/launch.md`，剩下：

- [ ] Google 登入：按「發布應用程式」（不用驗證）；搬到 `nmle.me` 後再做品牌驗證，同意畫面才會顯示網站名稱
- [ ] 搬到自訂網域 `nmle.me`（security review L3；11/05 已註冊）：舊網站公告請先登入或下載備份 → 改網址（`web/src/site.ts`，README、`docs/invite.md` 另外改）、手動設 DNS、GitHub 驗證網域、`nmle` repo 設自訂網域 → 更新 Supabase、Google OAuth、Turnstile、Search Console、朋友的連結。注意事項見「技術架構」的自訂網域
- [ ] 確認 Dcard 站規與醫師板板規（擋自動讀取，要 Roger 自己看）
- [ ] Roger 看過 `data/privacy.html`（12/23 加了全站正確率那一項）

## 里程碑

| 階段 | 內容 | 狀態 |
| --- | --- | --- |
| 0–2 | 題庫 pipeline、核心功能、排行榜與角色 | 完成（10/15） |
| **關卡：朋友開始使用** | 開始累積使用數據 | 10/18 起 |
| 3. 完整遊戲 | 劇情、商店、BGM（完成）；配音、劇情 CG | 進行中 |
| 4. 公開與作品集 | 上面「公開前要完成」 | 朋友用 1–2 個月後 |
| **關卡：醫師一階考試** | 116 年第二次（七月，日期還沒公告；考選部公告後改 `web/src/goal.ts` 的 `EXAMS`）。12/23 Roger：一月那次來不及，以七月為主 | |

## 開工時注意

- 改 pipeline 後先跑 `python -m pytest pipeline`（要有原始 PDF，會列出哪些題目變了），都符合預期再重跑 `pipeline/build_exam.py --years 105 115`，確認每份考卷的自動檢查都通過；正解有變動就重跑 `pipeline/export_keys.py`，再請 Roger 執行 `npm run db:push`；最後跑 `npm --prefix web run topics` 更新常考排行。
- 資料庫變更：`supabase/migrations/` 新檔案加 `supabase/tests/` 的測試（`npm run test:db`），每張新表開 RLS；推送後從外部測一次未登入的讀寫。流程見 `supabase/README.md`。
- 有 migration 的 PR：合併前先在 branch 上 `npm run db:push`，確認線上舊版前端正常再合併（合併就會自動部署前端）。所以 migration 要寫成和舊版前端相容。
- push 到 main 後 GitHub Actions 先跑測試，沒過不部署。
- `data/google329b5f494802031d.html` 是 Search Console 的驗證檔，不能刪。
- 本機 GPU 環境：`.venv-gpu/`（PyTorch + CUDA）、Windows 版 Ollama；都不進 repo，只有家裡 Windows 有。
