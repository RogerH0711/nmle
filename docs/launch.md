# 公開前的步驟

**12/31 晚上已經在 Dcard 醫師板公開。** 沒打勾的是還可以補做的。

給 Roger 照著做的檢查表。12/23 整理，Google 的規定讀自官方說明頁（連結在最後），標「推論」的是沒有寫明的。

## 順序

1. 備份線上資料（`npm run db:backup`），再推 migration（`npm run db:push`）。12/23 做過一次；之後每週備份一次。
2. Google 登入按「發布應用程式」。不用等網域，現在就能做。
3. 搬到 `nmle.me`（12/31 完成）。
4. Google 品牌驗證。要先有自己的網域，所以排在搬家後面。12/31 完成。
5. 看過 Dcard 的規定，發文。

## Google 登入

**搬到個人帳號並發布（12/31 進行中）**

原本的專案在 Roger 的學校帳號（專案編號 `511917289572`），登入頁看得到支援信箱。12/31 Roger 決定換到個人帳號。大家的紀錄會留著：Google 給每個使用者的識別碼換了用戶端也一樣，Supabase 靠它認人。已經登入的人不會被登出。

開一個無痕視窗，只登入個人 Gmail，第 1–6 步都在裡面做，才不會跑到學校帳號。

1. [x] **Google 群組**，當支援信箱，登入頁才不會露出個人信箱。<https://groups.google.com> → 建立群組：名稱「醫師一階攻略」，群組電子郵件 `nmle-me`。搜尋群組、查看會話群組選「群組成員」，加入群組選「僅限受邀的使用者」，張貼內容選「網路上的所有人」。
2. [x] **新專案**。<https://console.cloud.google.com/projectcreate>，名稱 `nmle-me`。不用信用卡。建好後左上角換到這個專案。
3. [x] **同意畫面**。<https://console.cloud.google.com/auth/overview> → 開始使用：
   - 應用程式名稱「醫師一階攻略」，支援電子郵件選剛才的群組
   - 目標對象選「**外部**」。不要選「個人」（Personal），選了只有自己能登入，而且改不回來
   - 聯絡資訊填個人 Gmail，使用者看不到
4. [x] **品牌**。<https://console.cloud.google.com/auth/branding>，沒填完不能發布：
   - 標誌先不要上傳，上傳了就要送 Google 驗證
   - 首頁 `https://nmle.me/about.html`（介紹頁，不要填網站首頁，原因見下面「品牌驗證」）；隱私權政策、服務條款都填 `https://nmle.me/privacy.html`（使用條款在同一頁）
   - 已授權網域：`nmle.me` 和 `gppcwxkhkzfogdfudebu.supabase.co`
5. [ ] **發布**。<https://console.cloud.google.com/auth/audience> → 發布應用程式 → 確認。
6. [x] **用戶端**。<https://console.cloud.google.com/auth/clients/create>：類型「網頁應用程式」，名稱 `nmle-supabase`，JavaScript 來源留空，重新導向 URI 填 `https://gppcwxkhkzfogdfudebu.supabase.co/auth/v1/callback`。建立後的視窗先不要關，用戶端密碼只顯示這一次。
7. [x] **換到 Supabase**。平常的視窗打開 <https://supabase.com/dashboard/project/gppcwxkhkzfogdfudebu/auth/providers?provider=Google>，Client IDs 和 Client Secret (for OAuth) 都換成新的，其他不要動，按 Save。密碼只貼在這裡，不要傳給 Claude、不要進 repo。
8. [ ] **測試**。在網站登出，再用原本的 Google 帳號登入，確認紀錄還在。再用一個沒登入過網站的 Google 帳號試一次。

第 1–7 步 12/31 做完，新專案編號 `559752702274`，從外面看登入頁的支援信箱是 `nmle-me@googlegroups.com`。學校帳號的專案先留著，有問題可以換回去；確定沒問題之後再刪。

我們只要 Email、名稱、大頭貼這三項基本資料，官方說明寫這種情況**不強制**做應用程式驗證。沒做品牌驗證的話，同意畫面只顯示網域，不顯示網站名稱和 logo，登入照常能用。

以前不確定的兩件事：

- 10/19 發現不在測試名單上的 Gmail 也能登入：官方說明寫，只用「使用 Google 帳號登入」的應用程式，在測試狀態也不受名單限制，所以是正常的。
- 100 位使用者的上限：說明頁寫的是針對未經核准的敏感權限，我們沒有用到，所以推論不受影響。

**品牌驗證（搬到 `nmle.me` 之後）**

做了之後，同意畫面會顯示「醫師一階攻略」和 logo，不再是 `gppcwxkhkzfogdfudebu.supabase.co` 那串（12/31 Roger 覺得看起來不安全）。Supabase 的自訂網域也能改掉，每月 10 美元，先不用。如果 Google 因為 Supabase 的網域不給過，可以改成登入後直接回 `nmle.me`（Google 的 implicit flow 加 `signInWithIdToken`），不用花錢。Google 要求：

- [x] 首頁在自己擁有、而且用 Search Console 驗證過的網域上（12/31）
- [x] 首頁說明網站的用途、為什麼要用 Google 的資料，並連到隱私權政策（12/31，介紹頁 `about.html`）
- [x] Branding 頁的「應用程式首頁」改成 `https://nmle.me/about.html`，上傳標誌

**12/31 第一次沒過**：「無法確認您的應用程式是否符合規定。請更新首頁，清楚說明應用程式的用途，並確保應用程式不會使用 Google API 生成 AI NCII（未經當事人同意的 AI 私密影像）」。當時填的首頁是 `https://nmle.me/`，程式載入後畫面上只有封面圖和「開始」，看不到用途和隱私權政策，靜態介紹又強調「幫她們換造型」（這是從外面看到的，Google 沒有說明實際原因）。封面要維持乾淨，所以另外做了介紹頁 `about.html`，把 Google 那邊的首頁改填它；官方說明寫明可以換另一個有說明用途的首頁。做法見 `design.md`「公開與作品集」的介紹頁。

**12/31 改填介紹頁後通過，已發布**。從外面看，Google 登入頁顯示「醫師一階攻略」。之後改名稱、標誌或首頁網址可能要重新驗證。

步驟：Branding（品牌）→ Verify Branding。自動判定通常幾分鐘，轉人工約 2–3 個工作天。通過後 7 天內要按 Publish branding。

## 搬到 `nmle.me`

12/31 Roger 決定今天就搬，搬完再公開。原本要先掛一到兩週公告，現在只有幾位朋友在用，改成直接傳訊息（`docs/invite.md`「搬家與配音通知」）。程式已經改好，照下面的順序設定：

1. [x] **GitHub 驗證網域**。先做這一步：`nmle.me` 現在指到 GitHub，但還沒有人認領，別人可以拿去放自己的網站。
   - 打開 <https://github.com/settings/pages>（是帳號的設定，不是 repo 的），按 Add a domain，填 `nmle.me`，會給一筆 TXT 記錄。
2. [x] **Namecheap** 的 Advanced DNS。手動改，**不要用它的「GitHub Pages」自動設定**（11/05 讓所有網站中斷過）。
   - 新增 TXT Record：Host 填 `_github-pages-challenge-RogerH0711`，Value 貼 GitHub 給的那串。以後也不要刪。
   - `www` 那筆 CNAME 的 Value 從 `nmle.me` 改成 `rogerh0711.github.io`。
   - `@` 的四筆 A Record（185.199.108–111.153）11/05 就設好了，不用動。
   - 回 GitHub 按 Verify。還沒好就等幾分鐘再按，官方說最慢 24 小時。
3. [x] **Supabase** 的 Authentication → URL Configuration：Site URL 改成 `https://nmle.me/`；Redirect URLs 加一筆 `https://nmle.me/`。舊的留著，還在用舊網址的人才登入得了。
4. [x] **Cloudflare Turnstile**：選原本的 widget → Settings → Hostname Management → Add Hostnames，加 `nmle.me`，舊的留著。沒加的話，帳號密碼登入會一直停在人機驗證。
5. [x] `git push`，等 [Actions](https://github.com/RogerH0711/nmle/actions) 變綠色勾勾。
6. [x] **`nmle` 這個 repo** 的 Settings → Pages：Custom domain 填 `nmle.me`，按 Save。等下面出現 DNS check successful，再勾 Enforce HTTPS。HTTPS 憑證官方說最多等一小時，還不能勾就晚點再來。設在這個 repo，不是 `RogerH0711.github.io`（理由見 `design.md`「技術架構」）。
7. [x] 跟 Claude 說一聲，從外面檢查：憑證、舊網址有沒有轉過來、Supabase 和 Turnstile 的設定。12/31 都正常，`http`、`www` 和舊網址都會轉到 `https://nmle.me/`。憑證到 2027-03-31，GitHub 會自動續；網域到 2027-11-05，要自己續約。
8. [ ] 用手機和電腦打開 `https://nmle.me/`，各登入、登出一次（Google 和帳號密碼都試）。
9. [ ] 傳訊息給朋友。
10. [ ] Search Console：`nmle.me` 12/31 用個人帳號加好了（TXT 記錄在 Namecheap，不要刪）。還要提交 `https://nmle.me/sitemap.xml`，不急。

搬家後 `web/src/site.ts` 的 `MOVE` 要留著：來過的人瀏覽器會直接從快取打開舊網站（12/23 實測），不會被轉走，靠它顯示「已經搬到 nmle.me」。

## Dcard

Dcard 擋自動讀取，下面幾頁要自己打開看。把內容貼給 Claude 可以幫忙整理和檢查貼文。

12/31 Roger 請另一個 Claude 讀過全站站規、商業內容規範（都是 2026/08/17 版）和醫師板板規（2026/10/21 版），結論是可以發（推論：沒有條文直接講到個人的免費網站）。條文是摘要，沒有核對原文：

- 不能引導別人註冊外部網站，不限營利網站。貼文不邀請登入、註冊。
- 不能假裝路人推薦、找人捧場，會被當成業配帳號，永久停權。
- 沒標示 AI 詳解可能有錯，被檢舉可能停權 30 天。
- 醫師板被板主刪文一次就會禁言，所以發之前要先看規則。話題只選相關的。

- [x] 看醫師板的[規則頁](https://www.dcard.tw/f/meddr/rule)和置頂公告，有沒有禁止宣傳或放連結（12/31 Roger 看過，沒問題）
- [x] 貼文說明是個人作品、非官方，立繪、配音和詳解是 AI 生成（12/31，草稿在 `docs/invite.md`「Dcard 貼文」）
- [x] 配圖用造型當賣點（12/25 Roger）：第一張放 `docs/screenshots/outfits.webp`（17 套造型），再放試衣間和刷題畫面，清單在草稿裡。不要用露出登入按鈕的圖。改了服裝就用 `npm run screenshots --prefix web` 重拍
- [ ] 用 Dcard App 點一次自己的連結，看上面有沒有出現「現在是 App 內建的瀏覽器」。沒出現就跟 Claude 說，要補判斷規則。那裡不能用 Google 登入，但貼文不要提登入，靠網站自己提醒

## 其他

- [ ] Roger 看過 `data/privacy.html`
- [x] 確認朋友真的會用、題庫錯誤修得差不多（12/31 Roger 決定公開）
- [x] 陽明醫國考詳解的作者群：Roger 決定不寄信（理由見 `design.md`「詳解與題目正確率」的本地模型與人工詳解比對）

## 來源

- Google 驗證與品牌：<https://support.google.com/cloud/answer/13463073>、<https://support.google.com/cloud/answer/13464321>、<https://support.google.com/cloud/answer/13464323>
- 發布狀態與目標對象：<https://support.google.com/cloud/answer/15549945>、<https://support.google.com/cloud/answer/15549049>
- 品牌驗證的要求：<https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification>、<https://support.google.com/cloud/answer/13807376>（首頁）
