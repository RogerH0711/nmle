// e2e 共用的部分：開 build 後的網站（vite preview）和瀏覽器，並收集所有頁面的問題。執行方式見 smoke.test.ts。
// 每個 *.test.ts 都在自己的程序裡跑，import 這個檔案就會在開始前打開、結束後關掉。
import { after, before } from 'node:test'
import { readFileSync } from 'node:fs'
import type { AddressInfo } from 'node:net'
import { fileURLToPath } from 'node:url'
import { preview, type Plugin, type PreviewServer } from 'vite'
import { chromium, devices, webkit, type Browser, type BrowserContext, type LaunchOptions, type Page } from 'playwright'

export const WEBKIT = process.env.E2E_BROWSER === 'webkit'
export let SITE: string // 開好之後才知道連接埠，測試裡面才能用
let server: PreviewServer
export let browser: Browser
export const problems: string[] = [] // 所有頁面的 CSP 違規、未處理的例外和原生對話框，最後一起檢查
export const dataRequests = new Set<string>() // 所有頁面讀過的資料檔網址，最後檢查版本
export const downloads: string[] = [] // 伺服器收到的每個請求（路徑），service worker 在背景下載的也算
/** 讓伺服器對某個路徑改回傳這個內容，null 是 404：模擬網站更新過。用完要刪掉 */
export const replaced = new Map<string, string | null>()
const replacing: Plugin = {
  name: 'e2e-replaced',
  configurePreviewServer({ middlewares }) {
    middlewares.use((req, res, next) => {
      const path = (req.url ?? '').split('?')[0]
      downloads.push(path)
      if (!replaced.has(path)) return next()
      const body = replaced.get(path)
      res.statusCode = body == null ? 404 : 200
      res.setHeader('Content-Type', body == null ? 'text/html' : 'text/javascript')
      res.end(body ?? 'not found')
    })
  },
}

before(async () => {
  // 連接埠預設由系統挑空的，幾個測試檔、同時跑兩份都不會撞到；要固定就給 E2E_PORT
  const port = Number(process.env.E2E_PORT ?? 0)
  server = await preview({ root: fileURLToPath(new URL('..', import.meta.url)), preview: { port, strictPort: true }, logLevel: 'warn', plugins: [replacing] })
  SITE = `http://localhost:${(server.httpServer.address() as AddressInfo).port}/`
  // 除了測試的網站，瀏覽器一律連不到外面：proxy 指向測試用的伺服器，它不會轉送。newContext 也會擋 Supabase，
  // 但 WebKit 的網頁歸 service worker 管之後，Playwright 攔不到請求，只靠它會把測試資料送進線上的使用統計
  const options: LaunchOptions = { proxy: { server: SITE, bypass: 'localhost' } }
  // 不經過真的音效裝置：測試時不會出聲，也不受這台電腦的音效卡影響（12/31 USB 音效卡卡住，聲音的測試跟著失敗）
  const args = ['--disable-audio-output']
  browser = WEBKIT ? await webkit.launch(options) : await chromium.launch({ ...options, args, channel: process.env.E2E_CHANNEL })
})

after(async () => {
  await browser?.close()
  await new Promise<void>((resolve) => server?.httpServer.close(() => resolve()))
})

/** 新的瀏覽器環境（乾淨的 localStorage、沒有 service worker）。characterMode：角色模式；預設關掉，直接是題目畫面 */
export async function newContext({ characterMode = false, mobile = false, serviceWorkers = true } = {}): Promise<BrowserContext> {
  const ctx = await browser.newContext({
    ...(mobile ? (WEBKIT ? devices['iPhone 15'] : { viewport: { width: 390, height: 844 } }) : {}),
    serviceWorkers: serviceWorkers ? 'allow' : 'block', // 要攔截資料檔的測試關掉：service worker 發的請求攔不到
  })
  await ctx.route(/supabase\.co|challenges\.cloudflare\.com/, (r) => r.abort())
  await ctx.addInitScript((mode: boolean) => {
    if (location.protocol === 'about:') return
    sessionStorage.setItem('nmle.title.seen.v1', '1') // 跳過封面
    localStorage.setItem('nmle.guide.seen.v1', '1') // 跳過第一次的說明
    localStorage.setItem('nmle.player.v1', '學弟')
    if (localStorage.getItem('nmle.characterMode') === null) localStorage.setItem('nmle.characterMode', mode ? '1' : '0')
  }, characterMode)
  return ctx
}

export async function open(ctx: BrowserContext, path = ''): Promise<Page> {
  const page = await ctx.newPage()
  page.on('console', (m) => {
    if (m.type() === 'error' && /Content Security Policy|Refused to/.test(m.text())) problems.push(`CSP：${m.text()}`)
  })
  page.on('request', (r) => {
    const url = r.url()
    if (url.startsWith(SITE) && /\.(json|webp|png|jpe?g|mp3)(\?|$)/.test(url) && !url.includes('/icons/')) dataRequests.add(url)
  })
  page.on('pageerror', (e) => {
    // WebKit 把取消的連線也寫成例外：newContext 故意擋掉的，和重新整理時還在下載的。網頁本身不會收到錯誤，不是網站的問題
    if (/(supabase\.co|challenges\.cloudflare\.com|localhost:\d+)\S* due to access control checks/.test(e.message)) return
    problems.push(`例外：${e.message}`)
  })
  // 原生的 confirm／alert／prompt 在 App 內建的瀏覽器可能被擋，網站一律用 ConfirmDialog.tsx
  page.on('dialog', (d) => {
    problems.push(`原生對話框：${d.message()}`)
    void d.dismiss()
  })
  await page.goto(SITE + path)
  return page
}

/** 等到頁面裡的條件成立，條件可以是 async。Playwright 的 waitForFunction 拿到 Promise 就當作成立，等於沒有等 */
export async function waitUntil(page: Page, condition: (arg: string) => Promise<boolean>, arg = '') {
  const start = Date.now()
  while (!(await page.evaluate(condition, arg))) {
    if (Date.now() - start > 10_000) throw new Error(`等了 10 秒還沒成立：${condition}`)
    await new Promise((resolve) => setTimeout(resolve, 50))
  }
}

/** 作答，停在有詳解的那一題。抽題是隨機的，全部有 69 題沒有詳解，抽到就換下一題 */
export async function answerExplained(page: Page) {
  for (;;) {
    await page.locator('button.option').first().click()
    await page.locator('.feedback').waitFor()
    const id = await page.evaluate(() => {
      const run = JSON.parse(localStorage.getItem('nmle.run.v2')!)
      return run.queue[run.pos] as string
    })
    const [, paper, number] = /^(.+)_(\d+)$/.exec(id)!
    const { questions } = JSON.parse(readFileSync(new URL(`../../data/explanations/${paper}.json`, import.meta.url), 'utf-8'))
    if (questions[Number(number)]) return
    await page.keyboard.press('Enter')
    await page.locator('.feedback').waitFor({ state: 'detached' })
  }
}

/** 等到題庫進了 service worker 的快取，離線才打得開 */
export const waitForCachedQuestions = (page: Page) =>
  waitUntil(page, async () => (await (await caches.open('nmle-data')).keys()).some((r) => r.url.includes('/questions/')))

/** 存在瀏覽器裡的作答有幾題。owner：帳號 id，沒登入是 anon */
export const answerCount = (page: Page, owner = 'anon') =>
  page.evaluate((o) => (localStorage.getItem(`nmle.answers.v2.${o}`) ?? '').split('\n').filter(Boolean).length, owner)

export async function waitForCount(page: Page, n: number, owner = 'anon') {
  await page.waitForFunction(
    ([o, n]) => (localStorage.getItem(`nmle.answers.v2.${o}`) ?? '').split('\n').filter(Boolean).length === n,
    [owner, n] as const,
  )
}
