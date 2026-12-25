// 端對端 smoke test：開 build 後的網站（vite preview），用真的瀏覽器走過幾個容易壞、單元測試測不到的地方。
// 開發伺服器沒有 CSP、沒有 service worker，所以一定要對 build 的結果測。
//
// 執行：npm run build && npm run e2e（CI 在 build 之後跑）
// 瀏覽器：CI 用 Playwright 下載的 Chromium（npx playwright install chromium）；
// 本機沒有下載的話可以用系統的 Edge 或 Chrome：E2E_CHANNEL=msedge npm run e2e（PowerShell：$env:E2E_CHANNEL='msedge'; npm run e2e）
// Safari 的引擎：npx playwright install webkit 之後 E2E_BROWSER=webkit npm run e2e，手機版的測試會模擬 iPhone。
// 和 iPhone 上的 Safari 不完全一樣（聲音、分享選單、加到主畫面測不到），那些還是要用實機看。
// 同時跑兩份要錯開連接埠：E2E_PORT=4175
//
// Supabase 和 Turnstile 的請求全部擋掉：測的是沒登入的使用情境，不碰線上資料庫。
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { preview, type PreviewServer } from 'vite'
import { chromium, devices, webkit, type Browser, type BrowserContext, type LaunchOptions, type Page } from 'playwright'
import { contentHash } from '../scripts/data-versions.ts'

const WEBKIT = process.env.E2E_BROWSER === 'webkit'
const PORT = Number(process.env.E2E_PORT ?? 4174)
const SITE = `http://localhost:${PORT}/`
let server: PreviewServer
let browser: Browser
const problems: string[] = [] // 所有頁面的 CSP 違規、未處理的例外和原生對話框，最後一起檢查
const dataRequests = new Set<string>() // 所有頁面讀過的資料檔網址，最後檢查版本

before(async () => {
  server = await preview({ root: fileURLToPath(new URL('..', import.meta.url)), preview: { port: PORT, strictPort: true }, logLevel: 'warn' })
  // 除了測試的網站，瀏覽器一律連不到外面：proxy 指向測試用的伺服器，它不會轉送。newContext 也會擋 Supabase，
  // 但 WebKit 的網頁歸 service worker 管之後，Playwright 攔不到請求，只靠它會把測試資料送進線上的使用統計
  const options: LaunchOptions = { proxy: { server: SITE, bypass: 'localhost' } }
  browser = WEBKIT ? await webkit.launch(options) : await chromium.launch({ ...options, channel: process.env.E2E_CHANNEL })
})

after(async () => {
  await browser?.close()
  await new Promise<void>((resolve) => server?.httpServer.close(() => resolve()))
})

/** 新的瀏覽器環境（乾淨的 localStorage、沒有 service worker）。characterMode：角色模式；預設關掉，直接是題目畫面 */
async function newContext({ characterMode = false, mobile = false, serviceWorkers = true } = {}): Promise<BrowserContext> {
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

async function open(ctx: BrowserContext, path = ''): Promise<Page> {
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

const answerCount = (page: Page) =>
  page.evaluate(() => (localStorage.getItem('nmle.answers.v2.anon') ?? '').split('\n').filter(Boolean).length)

async function waitForCount(page: Page, n: number) {
  await page.waitForFunction((n) => (localStorage.getItem('nmle.answers.v2.anon') ?? '').split('\n').filter(Boolean).length === n, n)
}

test('作答會存起來；兩個分頁輪流作答不會互相蓋掉', async () => {
  const ctx = await newContext()
  const a = await open(ctx)
  const b = await open(ctx)
  await a.locator('button.option').first().click()
  await waitForCount(a, 1)
  await b.locator('button.option').first().click()
  await waitForCount(b, 2)
  await a.getByRole('button', { name: '下一題 →' }).click()
  await a.locator('button.option').first().click()
  await waitForCount(a, 3) // A 存檔時帶著 B 的那一筆
  await ctx.close()
})

test('返回鍵：關掉排行榜、說明，不會離開網站', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await page.getByRole('button', { name: '排行榜' }).click()
  await page.locator('.board').waitFor()
  await page.goBack()
  await page.locator('.board').waitFor({ state: 'detached' })
  assert.ok(page.url().startsWith(SITE))

  // 用按鈕關掉的那一層，history 要退掉：之後按返回關的是下一層
  await page.getByRole('button', { name: '說明' }).click()
  await page.getByRole('button', { name: '開始讀書' }).click()
  await page.getByRole('button', { name: '排行榜' }).click()
  await page.getByRole('button', { name: '說明' }).click()
  await page.locator('.guide').waitFor()
  await page.goBack()
  await page.locator('.guide').waitFor({ state: 'detached' })
  assert.equal(await page.locator('.board').count(), 1)
  await page.goBack()
  await page.locator('.board').waitFor({ state: 'detached' })
  assert.ok(page.url().startsWith(SITE))
  await ctx.close()
})

test('角色模式：劇情、題目畫面按返回都回到上一層', async () => {
  const ctx = await newContext({ characterMode: true, mobile: true })
  const page = await open(ctx)
  await page.locator('.pin, .spot-main').first().click()
  await page.locator('.story').waitFor() // 第一次和她讀書，先播初識劇情
  await page.goBack()
  await page.locator('.story').waitFor({ state: 'detached' })
  await page.locator('button.option').first().waitFor() // 劇情看完（跳過）就開始讀書
  await page.goBack()
  await page.locator('.pin, .spot-main').first().waitFor()
  assert.ok(page.url().startsWith(SITE))
  await ctx.close()
})

test('手機標題列：360 px 寬時第一行放得下，畫面不會橫向捲動', async () => {
  const ctx = await newContext({ mobile: true })
  const page = await open(ctx)
  await page.setViewportSize({ width: 360, height: 640 })
  await page.locator('button.option').first().waitFor()
  const top = async (name: string) => (await page.getByRole('button', { name, exact: true }).boundingBox())!.y
  assert.equal(await top('說明'), await top('模擬考'), '「說明」被擠到下一行')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0)
  await ctx.close()
})

test('手機輸入框的字至少 16 px：再小的話 iPhone 點下去會放大整頁', async () => {
  const ctx = await browser.newContext({ ...devices['iPhone 15'], serviceWorkers: 'block' })
  await ctx.route(/supabase\.co|challenges\.cloudflare\.com/, (r) => r.abort())
  await ctx.addInitScript(() => {
    if (location.protocol === 'about:') return
    sessionStorage.setItem('nmle.title.seen.v1', '1')
    localStorage.setItem('nmle.guide.seen.v1', '1')
    localStorage.setItem('nmle.player.v1', '學弟')
    localStorage.setItem('nmle.characterMode', '0')
  })
  const page = await open(ctx)
  const sizes = new Map<string, number>()
  const measure = async () => {
    const found = await page.locator('input:visible, select:visible, textarea:visible').evaluateAll((els) =>
      els
        .filter((e) => !['checkbox', 'radio', 'range', 'file'].includes((e as HTMLInputElement).type))
        .map((e) => [`${e.closest('[class]')?.className} ${e.getAttribute('aria-label') ?? (e as HTMLInputElement).placeholder}`, parseFloat(getComputedStyle(e).fontSize)] as const),
    )
    for (const [k, v] of found) sizes.set(k, v)
  }
  await page.locator('button.option').first().click()
  await page.getByRole('button', { name: '寫筆記' }).click()
  await page.getByRole('button', { name: '回報疑義' }).click()
  await page.locator('.report-form textarea').waitFor()
  await measure()
  await page.locator('.goal-status').click()
  await page.getByRole('dialog').waitFor()
  await measure()
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: '登入', exact: true }).first().click()
  await page.locator('.login-form input').first().waitFor()
  await measure()
  assert.ok(sizes.size >= 7, `只量到 ${[...sizes.keys()].join('、')}`)
  assert.deepEqual([...sizes].filter(([, px]) => px < 16), [])
  await ctx.close()
})

test('對話框：焦點移進去、Tab 不跑出去、Esc 關掉後焦點回到按鈕', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  const inDialog = () => page.evaluate(() => !!document.activeElement?.closest('[role=dialog]'))
  await page.getByRole('button', { name: '說明' }).focus()
  await page.keyboard.press('Enter')
  await page.locator('.guide').waitFor()
  assert.ok(await inDialog(), '打開後焦點在對話框裡')
  for (let i = 0; i < 20; i++) {
    await page.keyboard.press('Tab')
    assert.ok(await inDialog(), `Tab 第 ${i + 1} 次跑出對話框`)
  }
  await page.keyboard.press('Escape')
  await page.locator('.guide').waitFor({ state: 'detached' })
  assert.equal(await page.evaluate(() => document.activeElement?.textContent?.trim()), '說明')
  await ctx.close()
})

test('備份：匯入會合併，重複匯入不會重複計算', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.locator('button.option').first().click()
  await waitForCount(page, 1)
  const data = await page.evaluate(() => {
    const out: Record<string, string> = {}
    for (const k of Object.keys(localStorage)) if (k.startsWith('nmle.')) out[k] = localStorage.getItem(k) ?? ''
    return out
  })
  data['nmle.answers.v2.anon'] += '\nbbbbbbbb-0000-4000-8000-000000000009,115090_1_001,A,1,mhzz0000,0'
  data['nmle.story.seen.v1'] = '["fei-0"]'
  const file = join(mkdtempSync(join(tmpdir(), 'nmle-e2e-')), 'backup.json')
  writeFileSync(file, JSON.stringify({ app: 'nmle', version: 1, exported_at: new Date().toISOString(), data }))

  for (let round = 0; round < 2; round++) {
    await page.getByRole('button', { name: '說明' }).click()
    await page.getByRole('tab', { name: '帳號與聲音' }).click()
    const reloaded = page.waitForEvent('load')
    await page.locator('.backup-import input').setInputFiles(file)
    await page.getByRole('alertdialog').getByRole('button', { name: '匯入' }).click()
    await reloaded
    assert.equal(await answerCount(page), 2, `第 ${round + 1} 次匯入後`)
  }
  assert.match((await page.evaluate(() => localStorage.getItem('nmle.story.seen.v1'))) ?? '', /fei-0/)
  await ctx.close()
})

test('離線：打開過的網站重新整理還能作答', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload() // 讓 service worker 接手，這次載入的題庫才會進快取
  await page.locator('button.option').first().waitFor()
  await page.waitForFunction(() => caches.keys().then(async (keys) => {
    for (const k of keys) if ((await (await caches.open(k)).keys()).some((r) => r.url.includes('/questions/'))) return true
    return false
  }))
  await ctx.setOffline(true)
  await page.reload()
  await page.locator('button.option').first().waitFor({ timeout: 10_000 })
  await ctx.close()
})

test('資料檔快取：內容和網址的雜湊一致才存，剛部署完抓到的舊檔案不會留下來', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await page.waitForFunction(() => !!navigator.serviceWorker.controller)
  const good = `gifts.json?v=${contentHash(readFileSync(new URL('../../data/gifts.json', import.meta.url)))}`
  const stale = 'gifts.json?v=0123456789' // 網址是別的版本，伺服器卻回傳目前的內容
  const status = await page.evaluate((urls) => Promise.all(urls.map((u) => fetch(u).then((r) => r.status))), [stale, good])
  assert.deepEqual(status, [200, 200], '內容不一致時這一次還是能用')
  await page.waitForFunction((u) => caches.match(new URL(u, location.href).href).then((r) => !!r), good) // 存進快取是背景進行的
  assert.equal(await page.evaluate((u) => caches.match(new URL(u, location.href).href).then((r) => !!r), stale), false)
  await ctx.close()
})

test('收藏、筆記；圖書館的不確定清單再答一次就移出', async () => {
  const marks = (page: Page) => page.evaluate(() => JSON.parse(localStorage.getItem('nmle.marks.v1.anon') ?? '{}'))
  const ctx = await newContext()
  const page = await open(ctx)
  await page.getByRole('button', { name: '收藏這題' }).click()
  await page.locator('button.option').first().click()
  await page.getByRole('button', { name: '寫筆記' }).click()
  await page.getByRole('textbox', { name: '這題的筆記' }).fill('  記得看圖  ')
  await page.getByRole('button', { name: '下一題 →' }).focus() // 離開輸入框就存
  const [[id, m]] = Object.entries(await marks(page)) as [string, { favorite: boolean; note: string }][]
  assert.deepEqual([m.favorite, m.note], [true, '記得看圖'])
  await page.reload()
  await page.getByRole('button', { name: '取消收藏' }).waitFor() // 重新整理後還在
  await ctx.close()

  // 角色模式：圖書館 → 不確定清單（先放一題進去）→ 作答後移出
  const ctx2 = await newContext({ characterMode: true })
  await ctx2.addInitScript((qid: string) => {
    if (location.protocol === 'about:' || localStorage.getItem('nmle.marks.v1.anon')) return
    localStorage.setItem('nmle.marks.v1.anon', JSON.stringify({ [qid]: { favorite: false, unsure: true, note: null, updated_at: new Date().toISOString(), synced: false } }))
  }, id)
  const map = await open(ctx2)
  await map.locator('.pin-review, .spot-review .spot-main').first().click()
  await map.locator('.library').waitFor()
  await map.goBack() // 返回鍵關掉圖書館
  await map.locator('.library').waitFor({ state: 'detached' })
  await map.locator('.pin-review, .spot-review .spot-main').first().click()
  await map.locator('.library li').nth(1).getByRole('button', { name: '開始' }).click()
  await map.locator('button.option').first().click()
  assert.equal((await marks(map))[id].unsure, false)
  await map.getByRole('button', { name: /加入不確定清單/ }).or(map.locator('.feedback.bad')).first().waitFor()
  await ctx2.close()
})

test('手機寫完筆記直接按「下一題」：按一次就換題，筆記有存', async () => {
  const ctx = await newContext({ mobile: true })
  const page = await open(ctx)
  const first = await page.locator('.stem').textContent()
  await page.locator('button.option').first().click()
  await page.getByRole('button', { name: '寫筆記' }).click()
  await page.getByRole('textbox', { name: '這題的筆記' }).fill('陷阱在第二個選項')
  await page.getByRole('button', { name: '下一題 →' }).click()
  await page.waitForFunction((t) => document.querySelector('.stem')?.textContent !== t, first, { timeout: 5000 })
  assert.match(await page.evaluate(() => localStorage.getItem('nmle.marks.v1.anon') ?? ''), /陷阱在第二個選項/)
  await ctx.close()
})

test('陪讀時先預載她的全部表情：第一次換表情不會空白一下', async () => {
  const ctx = await newContext({ characterMode: true })
  const page = await open(ctx)
  await page.locator('.pin, .spot-main').first().click()
  await page.locator('.story').waitFor() // 第一次先播初識劇情
  await page.keyboard.press('Escape') // 跳過劇情，開始讀書
  const src = (await page.locator('.stage .portrait img').getAttribute('src')) ?? ''
  const id = /characters\/([a-z]+)\//.exec(src)?.[1]
  const { characters } = JSON.parse(readFileSync(new URL('../../data/characters.json', import.meta.url), 'utf-8')) as {
    characters: { id: string; expressions: string[] }[]
  }
  const want = characters.find((c) => c.id === id)?.expressions.map((e) => `/characters/${id}/${e}.webp`) ?? []
  assert.ok(want.length >= 5, `找不到 ${src} 的表情清單`)
  await page.waitForFunction(
    (paths) => {
      const got = performance.getEntriesByType('resource').map((e) => new URL(e.name).pathname)
      return paths.every((p) => got.some((g) => g.endsWith(p)))
    },
    want,
    { timeout: 10_000 },
  )
  await ctx.close()
})

test('確認對話框：模擬考的開始與交卷；Esc、返回鍵等於取消，對話框開著時數字鍵不會作答', async () => {
  const ctx = await newContext({ mobile: true })
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  const startButton = page.getByRole('row').getByRole('button', { name: '開始' }).first()
  const dialog = page.getByRole('alertdialog')

  await startButton.click()
  await dialog.waitFor()
  assert.match((await dialog.textContent()) ?? '', /限時/)
  await page.keyboard.press('Escape')
  await dialog.waitFor({ state: 'detached' })
  assert.equal(await page.locator('.mock-bar').count(), 0, '取消後不會開始')

  await startButton.click()
  await dialog.getByRole('button', { name: '開始' }).click()
  const bar = page.locator('.mock-bar')
  await bar.waitFor()

  await bar.getByRole('button', { name: '交卷' }).click()
  await dialog.waitFor()
  await page.keyboard.press('1')
  assert.match((await page.locator('.mock-count').textContent()) ?? '', /已答 0/, '對話框開著時按 1 不能選到底下題目的答案')
  await page.goBack() // 手機返回鍵：只關掉對話框，模擬考還在
  await dialog.waitFor({ state: 'detached' })
  assert.equal(await bar.count(), 1)

  await bar.getByRole('button', { name: '交卷' }).click()
  await dialog.getByRole('button', { name: '交卷' }).click()
  await bar.waitFor({ state: 'detached' })
  await ctx.close()
})

test('考試倒數與每日目標：設定後顯示倒數和進度，重新整理還在', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  const status = page.locator('.goal-status')
  await status.click()
  const dialog = page.getByRole('dialog', { name: '考試倒數與每日目標' })
  await dialog.getByLabel('我的考試日期').fill(`${new Date().getFullYear() + 2}-07-17`)
  await dialog.getByRole('button', { name: '20 題' }).click()
  assert.match((await dialog.textContent()) ?? '', /每天約 \d+ 題可以全部寫過一次/)
  await dialog.getByRole('button', { name: '儲存' }).click()
  await dialog.waitFor({ state: 'detached' })
  await page.locator('button.option').first().click()
  assert.match((await status.textContent()) ?? '', /距離考試 \d+ 天・今天 1 \/ 20 題/)
  await page.reload()
  assert.match((await status.textContent()) ?? '', /距離考試 \d+ 天・今天 1 \/ 20 題/)
  await ctx.close()
})

test('隨機組卷：100 題、題號 1–100，重新整理接著考；交卷後可以檢討、分享成績', async () => {
  const ctx = await newContext({ mobile: true })
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('region', { name: '隨機組卷' }).getByRole('button', { name: '醫學(二)' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '開始' }).click()
  const cells = page.locator('.mock-grid .cell')
  await cells.first().waitFor()
  assert.equal(await cells.count(), 100)
  assert.deepEqual([await cells.first().textContent(), await cells.last().textContent()], ['第 1 題', '第 100 題']) // 畫面上只有數字，「第」「題」給螢幕報讀器
  await page.locator('button.option').first().click()
  const stem = await page.locator('.stem').textContent()
  await page.reload()
  await cells.first().waitFor()
  assert.equal(await page.locator('.stem').textContent(), stem, '重新整理後題目順序不變')
  assert.match((await page.locator('.mock-count').textContent()) ?? '', /已答 1 \/ 100/)

  await page.locator('.mock-bar').getByRole('button', { name: '交卷' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '交卷' }).click()
  await page.locator('.mock-result').waitFor()
  assert.match((await page.locator('.mock-result').textContent()) ?? '', /隨機組卷 醫學\(二\).*隨機組卷不列入排行榜/s)
  await waitForCount(page, 1) // 有作答的那題進作答紀錄

  await page.getByRole('button', { name: '分享成績' }).click()
  const preview = page.locator('.share-preview')
  await preview.waitFor()
  assert.deepEqual(await preview.evaluate((img: HTMLImageElement) => img.decode().then(() => [img.naturalWidth, img.naturalHeight])), [1080, 1350])
  const file = page.waitForEvent('download')
  await page.getByRole('button', { name: '下載圖片' }).click()
  assert.match((await file).suggestedFilename(), /^nmle-\d{4}-\d{2}-\d{2}\.png$/)
  await page.goBack() // 返回鍵只關掉分享圖
  await preview.waitFor({ state: 'detached' })

  await page.getByRole('button', { name: '檢討全部' }).click()
  await page.locator('button.option').first().waitFor()
  assert.equal(await page.locator('.stem').textContent(), stem)
  await ctx.close()
})

test('常考排行：點一列看到的題數和排行一致；網址可以直接打開', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await page.goto(`${SITE}#/bank/topics`)
  await page.reload()
  const row = page.locator('.topic-list button').first()
  await row.waitFor()
  const total = /^\d+/.exec((await row.locator('.topic-total').textContent()) ?? '')![0]
  await row.click()
  await page.getByRole('button', { name: `刷這 ${total} 題` }).waitFor()
  assert.match(page.url(), /#\/bank\/all\?s=\w+&t=\w+$/)
  await page.getByRole('button', { name: '常考排行' }).click()
  await page.getByLabel('排行的種類').selectOption('concepts')
  const concept = page.locator('.topic-list button').first()
  const n = /^\d+/.exec((await concept.locator('.topic-total').textContent()) ?? '')![0]
  await concept.click()
  await page.getByRole('button', { name: `刷這 ${n} 題` }).waitFor()
  await ctx.close()
})

test('首頁的 HTML 不跑程式也有用途說明和隱私權政策連結', async () => {
  const ctx = await browser.newContext({ javaScriptEnabled: false })
  const page = await ctx.newPage()
  await page.goto(SITE)
  assert.match((await page.locator('#root').textContent()) ?? '', /歷屆試題刷題/)
  for (const name of ['隱私權政策與使用條款', '歷屆試題總覽', '常考主題排行']) {
    const href = await page.getByRole('link', { name }).getAttribute('href')
    assert.equal((await ctx.request.get(new URL(href!, SITE).href)).status(), 200, name)
  }
  await ctx.close()
})

interface ErrorReport {
  kind: string
  message: string
  stack: string
}

/** 讓錯誤回報送得出去，收下來檢查（不會真的送到線上） */
async function catchReports(ctx: BrowserContext) {
  const sent: { body: ErrorReport; headers: Record<string, string> }[] = []
  await ctx.route('**/rest/v1/rpc/report_error', async (r) => {
    sent.push({ body: r.request().postDataJSON() as ErrorReport, headers: await r.request().allHeaders() })
    await r.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*' } })
  })
  return sent
}

const pendingErrors = (page: Page) =>
  page.evaluate(() => (JSON.parse(localStorage.getItem('nmle.errors.v1') ?? '{"pending":[]}') as { pending: unknown[] }).pending.length)

test('線上錯誤回報：送不出去先留著，下次打開再送；同一個錯誤只送一次', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  await ctx.route('**/index.json?*', (r) => r.fulfill({ status: 500, body: '' }))
  const page = await open(ctx)
  await page.getByText('題庫載入失敗').waitFor()
  assert.equal(await pendingErrors(page), 1) // Supabase 的請求被擋掉，留在瀏覽器

  const sent = await catchReports(ctx)
  await page.reload()
  await page.waitForFunction(() => localStorage.getItem('nmle.errors.v1')?.includes('"pending":[]'))
  await page.getByText('題庫載入失敗').waitFor() // 又遇到同一個錯誤
  await page.reload()
  await page.getByText('題庫載入失敗').waitFor()
  assert.equal(await pendingErrors(page), 0)
  assert.equal(sent.length, 1)

  const { body, headers } = sent[0]
  assert.deepEqual(Object.keys(body).sort(), ['browser', 'build', 'kind', 'message', 'page', 'stack'])
  assert.equal(body.kind, 'load')
  assert.equal(body.message, 'index.json 500')
  assert.equal(headers.authorization, undefined) // 不帶登入身分

  // 壓縮過的位置還原得回原始碼
  const web = fileURLToPath(new URL('..', import.meta.url))
  const original = execFileSync(process.execPath, ['scripts/stack.ts', '--dist', 'dist'], { cwd: web, input: body.stack, encoding: 'utf-8' })
  assert.match(original, /src\/bank\.ts:\d+:\d+/, `${body.stack}\n→\n${original}`)
  await ctx.close()
})

test('畫面整個壞掉：顯示說明，並回報是哪裡壞的', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  const sent = await catchReports(ctx)
  await ctx.route('**/index.json?*', (r) => r.fulfill({ json: {} })) // 格式不對的題庫清單，畫面會讀不到考卷
  const page = await open(ctx, '?code=secret#/bank/115090_1?q=heart')
  await page.getByRole('heading', { name: '畫面出錯了' }).waitFor()
  assert.match(await page.getByLabel('錯誤訊息').inputValue(), /網址：http:\/\/localhost:\d+\/#\/bank\/115090_1\n/) // 看得出是哪個畫面，不含參數和搜尋字
  await page.waitForFunction(() => localStorage.getItem('nmle.errors.v1')?.includes('"pending":[]'))
  const crash = sent.find((s) => s.body.kind === 'render')
  assert.ok(crash, JSON.stringify(sent.map((s) => s.body)))
  assert.match(crash.body.stack, /\n--\n/) // 後半是元件的位置
  await ctx.close()
})

test('資料檔網址都帶著檔案內容的雜湊', () => {
  assert.ok(dataRequests.size >= 10, `只看到 ${dataRequests.size} 個資料檔`)
  const wrong = [...dataRequests].filter((url) => {
    const { pathname, searchParams } = new URL(url)
    if (searchParams.get('v') === '0123456789') return false // 上面快取測試故意用的
    return searchParams.get('v') !== contentHash(readFileSync(new URL(`../../data${pathname}`, import.meta.url)))
  })
  assert.deepEqual(wrong, [])
})

test('所有頁面沒有 CSP 違規、沒有未處理的例外、沒有原生對話框', () => {
  assert.deepEqual(problems, [])
})
