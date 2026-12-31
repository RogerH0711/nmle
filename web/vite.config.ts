import { fileURLToPath } from 'node:url'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { dataVersions } from './scripts/data-versions.ts'
import { APP_CSP } from './src/csp.ts'
import { SITE } from './src/site.ts'

// index.html 裡分享預覽要的絕對網址：__SITE__ 換成 src/site.ts 的網址（搬網域時只改那裡）
const site: Plugin = {
  name: 'site-url',
  transformIndexHtml: { order: 'pre', handler: (html) => html.replaceAll('__SITE__', SITE) },
}

// 只在 build 時把 CSP 加進 index.html（理由見 src/csp.ts）；放在 <head> 最前面，才會套用到後面所有的 script
const csp: Plugin = {
  name: 'csp',
  apply: 'build',
  transformIndexHtml: () => [{ tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: APP_CSP }, injectTo: 'head-prepend' }],
}

const DATA = fileURLToPath(new URL('../data', import.meta.url))

// 資料檔的快取規則。這兩個函式會被轉成文字寫進 sw.js，不能用到外面的變數。
const versionedData = {
  // 存進快取前，先確認下載到的內容和網址的雜湊（?v=）一致；不一致就只用這一次，不存。
  // GitHub Pages 的 CDN 不看 ?v=（12/23 實測），剛部署完用新網址可能抓到舊檔案，存起來的話 60 天內都是舊的。
  cacheWillUpdate: async ({ request, response }: { request: Request; response: Response }) => {
    const v = new URL(request.url).searchParams.get('v')
    if (response.status !== 200 || !v) return null
    const digest = await crypto.subtle.digest('SHA-256', await response.clone().arrayBuffer())
    const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
    return v.length >= 10 && hex.startsWith(v) ? response : null
  },
  // 沒存過這個版本又連不上網路：先用存著的舊版。網站在背景更新後，下次剛好在沒網路的地方打開，
  // 新版要的檔案都還沒下載過，不這樣做的話整個網站只剩「題庫載入失敗」（12/25 修）。
  handlerDidError: async ({ request }: { request: Request }) => {
    for (const name of await caches.keys()) {
      const versions = await (await caches.open(name)).matchAll(request, { ignoreSearch: true })
      if (versions.length) return versions[versions.length - 1] // 後存的比較新
    }
    return undefined
  },
}

// 離線與加到主畫面（PWA）：service worker 和 web manifest。開發伺服器不啟用。做法見 docs/design.md「技術架構」的離線。
// - 預先快取的只有網站程式（index.html、JS、CSS、圖示），不含題庫和美術（data/ 有 50 MB）。
//   supabase-js 也不含：登入的人才需要，用到時才快取（supabase.ts）。
// - 題庫、台詞、立繪、音檔用到時才快取（CacheFirst）。這些檔案的網址帶著內容雜湊 ?v=（bank.ts 的 dataUrl），
//   同一個網址的內容不會變；部署新版後，沒改過的檔案網址不變，快取繼續能用（離線也是）。
// - 只有首頁（/）由 service worker 回應，離線才打得開。其他頁面直接連網路：SEO 靜態頁（q/）、隱私權政策，
//   還有打錯的網址，GitHub Pages 才能回 404 頁（以前全部接去首頁，來過的人看不到 404）。
// - 新版部署後，打開網站時在背景下載新版，下載好就接手（skipWaiting），下次打開或重新整理就是新版。不會自己重新整理，
//   免得打斷作答。沒有 skipWaiting 的話要等網站的分頁全部關掉，一直開著分頁的人會停在舊版（12/25 修）。
const pwa = VitePWA({
  registerType: 'autoUpdate',
  includeManifestIcons: false,
  injectRegister: 'script', // 外部的 registerSW.js；'inline' 會被 CSP 擋下
  manifest: {
    name: '醫師一階攻略～五位學姊陪你考過～',
    short_name: '醫師一階攻略',
    description: '用考選部醫師一階歷屆試題刷題，五位學姊陪你讀書，寫題目賺書籤幫她們換造型。免費，不登入也能用。',
    lang: 'zh-Hant',
    start_url: './',
    scope: './',
    display: 'standalone',
    background_color: '#f6f4f1',
    theme_color: '#e8772e',
    icons: [
      { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png' },
      { src: 'icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  },
  workbox: {
    globPatterns: ['index.html', 'assets/*.{js,css}', 'icons/favicon-*.png'], // 主畫面的大圖示共 850 KB，安裝時系統自己會下載
    globIgnores: ['assets/supabase-*.js'],
    skipWaiting: true,
    navigateFallback: 'index.html',
    // 後面那條給還在用舊網址的人（12/31 搬家，瀏覽器直接從快取打開舊網站）：在那裡按 Google 登入，轉回來的 /nmle/?code=…
    // 也要由它回應，否則會被轉到新網址，登不進去
    navigateFallbackAllowlist: [/^\/(index\.html)?(\?|$)/, /^\/nmle\/\?/],
    cleanupOutdatedCaches: true,
    runtimeCaching: [
      {
        urlPattern: ({ url, sameOrigin }) => sameOrigin && /\/assets\/supabase-[^/]+\.js$/.test(url.pathname),
        handler: 'CacheFirst',
        options: { cacheName: 'nmle-supabase', expiration: { maxEntries: 2 } }, // 檔名帶著內容雜湊；多留一版給還沒關掉的舊分頁
      },
      {
        urlPattern: ({ url, sameOrigin }) => sameOrigin && /\/assets\/[^/]+\.woff2$/.test(url.pathname),
        handler: 'CacheFirst',
        options: { cacheName: 'nmle-fonts', expiration: { maxEntries: 2 } }, // 漫畫字型（comic.css），看漫畫時才會下載
      },
      {
        urlPattern: ({ url, sameOrigin }) => sameOrigin && url.pathname.endsWith('.json'),
        handler: 'CacheFirst',
        options: { cacheName: 'nmle-data', expiration: { maxEntries: 200, maxAgeSeconds: 60 * 24 * 3600 }, plugins: [versionedData] },
      },
      {
        // 語音有幾百個，和圖片分開放：聽多了才不會把題目附圖、立繪擠出快取，離線時看不到
        urlPattern: ({ url, sameOrigin }) => sameOrigin && /\/audio\/voice\/[^/]+\.mp3$/.test(url.pathname),
        handler: 'CacheFirst',
        options: { cacheName: 'nmle-voice', expiration: { maxEntries: 800, maxAgeSeconds: 60 * 24 * 3600 }, plugins: [versionedData] },
      },
      {
        urlPattern: ({ url, sameOrigin }) => sameOrigin && /\.(webp|png|jpe?g|mp3)$/.test(url.pathname),
        handler: 'CacheFirst',
        options: { cacheName: 'nmle-media', expiration: { maxEntries: 500, maxAgeSeconds: 60 * 24 * 3600 }, plugins: [versionedData] },
      },
    ],
  },
})

/** bank.ts 的 dataUrl、voiceVersions.ts 用；開發時檔案隨時會改，不算雜湊 */
function versionDefines(build: boolean) {
  const { data, voice } = build ? dataVersions(DATA) : { data: {}, voice: {} }
  return { __DATA_VERSIONS__: JSON.stringify(data), __VOICE_VERSIONS__: JSON.stringify(voice) }
}

// 題庫 JSON 和圖片放在 repo 根目錄的 data/，直接當成靜態檔案一起部署
export default defineConfig(({ command }) => ({
  plugins: [react(), site, csp, pwa],
  define: versionDefines(command === 'build'),
  publicDir: '../data',
  base: './',
  build: {
    // 線上錯誤回報的位置靠它還原成原始碼（scripts/stack.ts）。repo 本來就公開；只有打開開發者工具才會下載
    sourcemap: true,
    // 用到才載入的檔案（supabase.ts）不要先插 <link rel="modulepreload">：Safari 會記住它失敗的結果，
    // 連上網路後在同一頁再試也不會重新下載。index.html 裡的照舊
    modulePreload: { resolveDependencies: (_, deps, { hostType }) => (hostType === 'html' ? deps : []) },
    rollupOptions: {
      output: {
        // 套件和網站程式分開打包：套件很少更新，部署新版時瀏覽器可以沿用快取，只重新下載網站程式
        manualChunks(id) {
          if (id.includes('node_modules/@supabase')) return 'supabase' // 用到時才載入（supabase.ts）
          if (id.includes('node_modules/react') || id.includes('node_modules/scheduler')) return 'react'
        },
      },
    },
  },
}))
