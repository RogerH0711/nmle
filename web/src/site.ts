import type { Move } from './move.ts'

// 網站的正式網址（結尾要有 /）。12/31 從 GitHub Pages 的預設網址搬到自己的網域。之後要換網址只改這裡（改進清單第 15 項）：
// - index.html 的分享預覽（og:url、og:image）：vite.config.ts 在 build 時把 __SITE__ 換成這個
// - SEO 靜態頁的 canonical、JSON-LD、sitemap.xml 與 robots.txt：staticPages.ts
// 網站本身用相對路徑（vite.config.ts 的 base: './'、manifest 的 start_url），換網域不用改；
// site.test.ts 會檢查其他檔案沒有寫死這個網址。
export const SITE = 'https://nmle.me/'

// 聯絡信箱（Google 群組，任何人都能寄）。介紹頁用這個；隱私權頁是靜態檔案（data/privacy.html），要改時兩邊一起改
export const CONTACT = 'nmle-me@googlegroups.com'

// 搬網域的公告（MoveNotice.tsx），只有從舊網址打開才看得到。來過的人瀏覽器會直接從快取打開舊網站，不會被轉走，
// 所以切換後也要留著。原本打算先掛一到兩週，12/31 只有幾位朋友在用，改成直接傳訊息通知。步驟見 docs/launch.md
export const MOVE: Move | null = { date: '2026-12-31', from: 'rogerh0711.github.io', url: SITE }
