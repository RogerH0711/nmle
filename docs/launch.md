# 公開前的步驟

給 Roger 照著做的檢查表。12/23 整理，Google 的規定讀自官方說明頁（連結在最後），標「推論」的是沒有寫明的。

## 順序

1. 備份線上資料（`npm run db:backup`），再推 migration（`npm run db:push`）。12/23 做過一次；之後每週備份一次。
2. Google 登入按「發布應用程式」。不用等網域，現在就能做。
3. 搬到 `nmle.me`。
4. Google 品牌驗證。要先有自己的網域，所以排在搬家後面。
5. 看過 Dcard 的規定，發文。

## Google 登入

**發布應用程式（現在就能做）**

1. 打開 Google Cloud Console，選這個專案，左邊選 Google Auth Platform。
2. 選 Audience（目標對象），在 Publishing status 按 Publish app（發布應用程式）。
3. 狀態變成 In production 就完成。用一個沒登入過的 Google 帳號試一次登入。

我們只要 Email、名稱、大頭貼這三項基本資料，官方說明寫這種情況**不強制**做應用程式驗證。沒做品牌驗證的話，同意畫面只顯示網域，不顯示網站名稱和 logo，登入照常能用。

以前不確定的兩件事：

- 10/19 發現不在測試名單上的 Gmail 也能登入：官方說明寫，只用「使用 Google 帳號登入」的應用程式，在測試狀態也不受名單限制，所以是正常的。
- 100 位使用者的上限：說明頁寫的是針對未經核准的敏感權限，我們沒有用到，所以推論不受影響。

**品牌驗證（搬到 `nmle.me` 之後）**

做了之後，同意畫面會顯示「醫師一階攻略」和 logo。Google 要求：

- [ ] 首頁在自己擁有、而且用 Search Console 驗證過的網域上。`github.io` 不是我們的網域，所以要等搬家（推論）
- [x] 首頁說明網站的用途，不能只有登入畫面（12/23，`web/index.html` 的靜態介紹）
- [x] 首頁有隱私權政策的連結，政策在同一個網域、不用登入就能看（12/23）
- [ ] 同意畫面填的首頁和隱私權政策網址，和網站上的一致（搬家後改成 `https://nmle.me/` 和 `https://nmle.me/privacy.html`）

步驟：Branding（品牌）→ Verify Branding。自動判定通常幾分鐘，轉人工約 2–3 個工作天。通過後 7 天內要按 Publish branding。

## 搬到 `nmle.me`

注意事項見 `design.md`「技術架構」的自訂網域。

- [ ] 決定日期。把 `web/src/site.ts` 的 `MOVE` 改成那一天並部署，網站上方就會出現公告，請大家先登入或下載備份檔
- [ ] 公告至少掛一到兩週才切換：來過的人瀏覽器會直接從快取打開舊網站（12/23 實測），切換後不會被轉走，也更新不了。切換前打開過一次、拿到有公告的版本，日期過了才會看到「已經搬家」。`MOVE` 切換後留著
- [ ] 改網址：`web/src/site.ts`、README、`docs/invite.md`
- [ ] Namecheap 手動加 DNS 記錄，**不要用它的「GitHub Pages」自動設定**（11/05 讓所有網站中斷過）
- [ ] GitHub 驗證網域，`nmle` repo 設自訂網域、開 HTTPS
- [ ] Supabase 的 Site URL 與 Redirect URLs、Google OAuth 的授權網址、Turnstile 的網域
- [ ] Search Console 加新網域、提交 sitemap
- [ ] 通知朋友新網址

## Dcard

Dcard 擋自動讀取，下面幾頁要自己打開看。把內容貼給 Claude 可以幫忙整理和檢查貼文。

- [ ] [全站站規](https://www.dcard.tw/f/announcement/p/231997531)
- [ ] [商業內容規範](https://www.dcard.tw/f/announcement/p/234243656)：免費、沒有廣告的個人作品算不算宣傳
- [ ] 醫師板的板規：能不能貼自己做的網站、要不要先問板主
- [ ] 貼文說明是個人作品、非官方，立繪、配音和詳解是 AI 生成
- [ ] 配圖用造型當賣點（12/25 Roger）：第一張放 `docs/screenshots/outfits.webp`（17 套造型），再放試衣間（`mobile_fitting.webp`）和刷題畫面。改了服裝就用 `npm run screenshots --prefix web` 重拍
- [ ] 發文前先用 Dcard App 點一次自己的連結，看上面有沒有出現「現在是 App 內建的瀏覽器」。沒出現就跟 Claude 說，要補判斷規則。那裡不能用 Google 登入，貼文可以提醒大家用 Safari 或 Chrome 打開

## 其他

- [ ] Roger 看過 `data/privacy.html`
- [ ] 確認朋友真的會用、題庫錯誤修得差不多
- [x] 陽明醫國考詳解的作者群：Roger 決定不寄信（理由見 `design.md`「詳解與題目正確率」的本地模型與人工詳解比對）

## 來源

- Google 驗證與品牌：<https://support.google.com/cloud/answer/13463073>、<https://support.google.com/cloud/answer/13464321>、<https://support.google.com/cloud/answer/13464323>
- 發布狀態與目標對象：<https://support.google.com/cloud/answer/15549945>、<https://support.google.com/cloud/answer/15549049>
- 品牌驗證的要求：<https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification>
