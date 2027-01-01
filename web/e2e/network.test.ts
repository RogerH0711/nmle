// 端對端測試：斷線與慢網路。載入不到題目時要留在原本的畫面、說明原因、能再試一次，不能整個網站只剩一行錯誤。
// 執行方式和 smoke.test.ts 一樣（要先 build）。service worker 發的請求攔不到，除了離線那條都關掉。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { BrowserContext, Page } from 'playwright'
import { answerExplained, newContext, open, problems, waitForCachedQuestions, WEBKIT } from './helpers.ts'

const question = (page: Page) => page.locator('button.option').first()
const stem = (page: Page) => page.locator('.stem').first().textContent()
const paper = (page: Page) => page.getByLabel('考卷')
const map = (page: Page) => page.locator('.pin, .spot-main').first()

/** 讓符合的資料檔下載不到，回傳恢復的函式 */
async function block(ctx: BrowserContext, pattern: string) {
  await ctx.route(pattern, (r) => r.abort('internetdisconnected'))
  return () => ctx.unroute(pattern)
}

/** 跳出來的通知，看完按「知道了」 */
async function dismiss(page: Page, title: string) {
  const notice = page.getByRole('alertdialog')
  await notice.getByText(title).waitFor()
  await notice.getByRole('button', { name: '知道了' }).click()
  await notice.waitFor({ state: 'detached' })
}

test('斷線時換考卷：說明原因、留在原本的題目；連上網路再選一次就好', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  const page = await open(ctx)
  await question(page).waitFor()
  const before = [await paper(page).inputValue(), await stem(page)]
  await ctx.setOffline(true)
  await paper(page).selectOption('108030_2')
  await page.getByRole('alertdialog').getByText('現在沒有網路').waitFor()
  await dismiss(page, '考卷載入失敗')
  assert.deepEqual([await paper(page).inputValue(), await stem(page)], before)
  await question(page).click() // 還能繼續作答
  await page.locator('.feedback').waitFor()

  await ctx.setOffline(false)
  await paper(page).selectOption('108030_2')
  await page.waitForFunction((s) => document.querySelector('.stem')?.textContent !== s, before[1])
  assert.equal(await paper(page).inputValue(), '108030_2')
  await ctx.close()
})

test('一打開就載入不了：說明原因，按「再試一次」就好', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  const restore = await block(ctx, '**/index.json*')
  const page = await open(ctx)
  await page.getByRole('alert').getByText('題庫載入失敗').waitFor()
  await restore()
  await page.getByRole('button', { name: '再試一次' }).click()
  await question(page).waitFor()
  await ctx.close()
})

test('慢網路：等久了顯示「題目載入中」；又選了別份考卷，先選的不會蓋掉後選的', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  await ctx.route('**/questions/108030_2.json*', async (r) => {
    await held
    await r.continue()
  })
  const page = await open(ctx)
  await question(page).waitFor()
  await paper(page).selectOption('108030_2')
  await page.getByRole('status').getByText('題目載入中').waitFor()
  await paper(page).selectOption('109020_1')
  await page.getByText('題目載入中').waitFor({ state: 'detached' })
  assert.equal(await paper(page).inputValue(), '109020_1')

  const late = page.waitForResponse('**/questions/108030_2.json*')
  release()
  await (await late).finished()
  await page.waitForTimeout(200) // 給它機會蓋掉
  assert.equal(await paper(page).inputValue(), '109020_1')
  await ctx.close()
})

test('和學姊讀書、隨機組卷載入不了：留在地圖、模擬考的畫面', async () => {
  const ctx = await newContext({ characterMode: true, mobile: true, serviceWorkers: false })
  await ctx.addInitScript(() => localStorage.setItem('nmle.story.seen.v1', JSON.stringify(['fei-0']))) // 第一段劇情看過了，直接開始讀書
  const page = await open(ctx)
  await map(page).waitFor()
  const restore = await block(ctx, '**/questions/*.json*')
  await page.getByRole('button', { name: /顏緋.*一起讀書/ }).first().click()
  await dismiss(page, '題庫載入失敗')
  assert.equal(await map(page).isVisible(), true)

  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('region', { name: '隨機組卷' }).getByRole('button', { name: '醫學(二)' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '開始' }).click()
  await dismiss(page, '題庫載入失敗')
  assert.equal(await page.locator('.mock-bar').count(), 0)

  await restore()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('button', { name: /顏緋.*一起讀書/ }).first().click()
  await question(page).waitFor()
  await ctx.close()
})

test('模擬考作答中重新整理，剛好載入不到考卷：連上網路就自己接著考', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  const page = await open(ctx)
  await question(page).waitFor()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('row').getByRole('button', { name: '開始' }).nth(5).click() // 不是刷題那份，下面只擋這一份
  const loaded = page.waitForRequest('**/questions/*.json*')
  await page.getByRole('alertdialog').getByRole('button', { name: '開始' }).click()
  const file = new URL((await loaded).url()).pathname
  await page.locator('.mock-bar').waitFor()
  await question(page).click()
  await page.locator('.mock-grid .cell.answered').waitFor()

  const restore = await block(ctx, `**${file}*`)
  await page.reload()
  await page.getByRole('alert').getByText('考卷載入失敗').waitFor()
  await restore()
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await page.locator('.mock-grid .cell.answered').waitFor()
  await ctx.close()
})

test('題庫、常考排行、詳解載入失敗：都能再試一次', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  let restore = await block(ctx, '**/explanations/*.json*')
  const page = await open(ctx)
  await answerExplained(page)
  await page.getByRole('alert').getByText('詳解載入失敗').waitFor()
  await restore()
  await page.getByRole('button', { name: '再試一次' }).click()
  await page.getByRole('button', { name: '看詳解（AI 生成）' }).waitFor()

  restore = await block(ctx, '**/questions/105020_1.json*')
  await page.getByRole('button', { name: '題庫', exact: true }).click()
  await page.getByRole('alert').getByText('題庫載入失敗').waitFor()
  await restore()
  await page.getByRole('button', { name: '再試一次' }).click()
  await page.getByText(/共 \d+ 題/).waitFor()

  restore = await block(ctx, '**/topics.json*')
  await page.getByRole('button', { name: /常考排行/ }).click()
  await page.getByRole('alert').getByText('排行載入失敗').waitFor()
  await restore()
  await page.getByRole('button', { name: '再試一次' }).click()
  await page.getByRole('alert').waitFor({ state: 'detached' })
  await ctx.close()
})

test('詳解先下載：題目一出來就下載，按下答案時斷線也看得到', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  const downloaded = ctx.waitForEvent('requestfinished', { predicate: (r) => r.url().includes('/explanations/'), timeout: 10_000 })
  const page = await open(ctx)
  await question(page).waitFor()
  await downloaded
  await block(ctx, '**/explanations/*.json*')
  await answerExplained(page)
  await page.getByRole('button', { name: '看詳解（AI 生成）' }).waitFor({ timeout: 2000 })
  await ctx.close()
})

test('詳解下載得慢：先說「詳解載入中」，不會看起來像沒有詳解', async () => {
  const ctx = await newContext({ serviceWorkers: false })
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  await ctx.route('**/explanations/*.json*', async (r) => {
    await held
    await r.continue()
  })
  const page = await open(ctx)
  await answerExplained(page)
  await page.getByText('詳解載入中').waitFor({ timeout: 3000 })
  release()
  await page.getByRole('button', { name: '看詳解（AI 生成）' }).waitFor()
  assert.equal(await page.getByText('詳解載入中').count(), 0)
  await ctx.close()
})

test('離線：網站更新後還沒下載新的題庫檔，先用存著的舊版', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await question(page).waitFor()
  await waitForCachedQuestions(page)
  // 模擬背景更新過：存著的檔案都變成別的版本，現在這一版要的網址一個都沒有
  await page.evaluate(async () => {
    const cache = await caches.open('nmle-data')
    for (const request of await cache.keys()) {
      await cache.put(request.url.replace(/\?v=.*/, '?v=0123456789'), (await cache.match(request))!)
      await cache.delete(request)
    }
  })
  await ctx.setOffline(true)
  await page.reload()
  await question(page).waitFor({ timeout: 10_000 })
  await ctx.close()
})

// ---------- 語音 ----------
const NO_AUDIO = { skip: WEBKIT && '測試用的 WebKit 不一定有 MP3 解碼和音效裝置' }

/**
 * 開著聲音的角色模式。played：念了幾句（BGM 是循環播放的，不算）；ready：哪些語音下載好了。
 * deadDevice：模擬音效裝置沒有回應，第一個 AudioContext 說在播放，時間卻不動、也不會念完，之後新開的才正常；silent：這樣沒念出來的有幾句
 */
async function openWithVoice(seenStories: string[], { before, deadDevice = false }: { before?: (ctx: BrowserContext) => Promise<unknown>; deadDevice?: boolean } = {}) {
  const ctx = await newContext({ characterMode: true, serviceWorkers: false })
  await ctx.addInitScript(({ seen, deadDevice }: { seen: string[]; deadDevice: boolean }) => {
    localStorage.setItem('nmle.audio.v1', JSON.stringify({ enabled: true, bgm: 0, sfx: 0, voice: 0.1 }))
    localStorage.setItem('nmle.story.seen.v1', JSON.stringify(seen))
    const dead = new WeakSet<BaseAudioContext>()
    if (deadDevice) {
      const Real = window.AudioContext
      let first = true
      window.AudioContext = class extends Real {
        constructor() {
          super()
          if (first) dead.add(this)
          first = false
        }
      }
      const time = Object.getOwnPropertyDescriptor(BaseAudioContext.prototype, 'currentTime')!.get!
      Object.defineProperty(BaseAudioContext.prototype, 'currentTime', {
        get(this: BaseAudioContext) {
          return dead.has(this) ? 0 : time.call(this)
        },
      })
    }
    const start = AudioBufferSourceNode.prototype.start
    AudioBufferSourceNode.prototype.start = function (...args) {
      const { dataset } = document.documentElement
      const silent = dead.has(this.context)
      const key = silent ? 'silent' : 'voices'
      if (!this.loop) dataset[key] = String(Number(dataset[key] ?? 0) + 1)
      return silent ? start.call(this, 1e9) : start.apply(this, args)
    }
  }, { seen: seenStories, deadDevice })
  const ready: string[] = []
  ctx.on('requestfinished', (r) => {
    const id = /\/audio\/voice\/([^/]+)\.mp3/.exec(r.url())?.[1]
    if (id) ready.push(id)
  })
  await before?.(ctx)
  const page = await open(ctx)
  const played = (n: number) => page.waitForFunction((n) => Number(document.documentElement.dataset.voices ?? 0) >= n, n, { timeout: 5000 })
  const downloaded = async (what: string, n: number) => {
    for (let i = 0; ready.filter((id) => id.startsWith(what)).length < n; i++) {
      assert.ok(i < 100, `等了 5 秒，${what} 開頭的語音只下載了：${ready.join('、') || '沒有'}`)
      await page.waitForTimeout(50)
    }
  }
  const visit = () => page.getByRole('button', { name: /顏緋/ }).first().click()
  return { ctx, page, ready, played, downloaded, visit }
}

test('停在地圖時不先下載題目的語音：還不知道會不會寫，網路慢時會搶頻寬', NO_AUDIO, async () => {
  const { ctx, page, ready, played, visit } = await openWithVoice(['fei-0'])
  await map(page).waitFor()
  await page.mouse.click(5, 5) // 點過畫面，聲音才會打開
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(500)
  assert.deepEqual(ready, [])
  await visit()
  await played(1)
  await ctx.close()
})

test('語音先下載：題目一出來就下載好答對、答錯各會說的那句，按下答案時斷線也念得出來', NO_AUDIO, async () => {
  const { ctx, page, played, downloaded, visit } = await openWithVoice(['fei-0'])
  await visit()
  await question(page).waitFor()
  await played(1) // 開場的那句
  await downloaded('fei-correct', 1)
  await downloaded('fei-wrong', 1)
  await block(ctx, '**/audio/voice/**')
  await question(page).click()
  await played(2)
  await ctx.close()
})

test('語音先下載：劇情播到前面時，後面幾句已經下載好，斷線也接著念', NO_AUDIO, async () => {
  const { ctx, page, played, downloaded, visit } = await openWithVoice([])
  await visit()
  await page.getByRole('dialog').first().waitFor()
  await downloaded('fei-story-0', 3)
  await block(ctx, '**/audio/voice/**')
  for (let i = 0; i < 12 && !(await page.evaluate(() => Number(document.documentElement.dataset.voices ?? 0) >= 2)); i++) {
    await page.keyboard.press('Enter')
    await page.waitForTimeout(150)
  }
  await played(2)
  await ctx.close()
})

test('使用統計記聲音：記得要開的也算有開；配音念了一半以上才算一句，一路快按過去的不算', NO_AUDIO, async () => {
  const pings: { sound: boolean; voices: number }[] = []
  const { ctx, page, downloaded, visit } = await openWithVoice([], {
    before: (c) =>
      c.route(/\/rpc\/ping_usage/, async (r) => {
        if (r.request().method() === 'POST') pings.push(r.request().postDataJSON() as (typeof pings)[number])
        await r.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } })
      }),
  })
  const count = (key: 'started' | 'heard') =>
    page.evaluate((key) => Number(key === 'heard' ? JSON.parse(localStorage.getItem('nmle.usage.v1')!).voices : document.documentElement.dataset.voices ?? 0), key)
  await map(page).waitFor()
  assert.deepEqual([pings.at(-1)?.sound, pings.at(-1)?.voices], [true, 0])
  await visit()
  await page.getByRole('dialog').first().waitFor()
  await downloaded('fei-story-0', 2)
  // 第一句剛開始念就一路按到第二句，第二句聽完
  for (let i = 0; i < 40 && (await count('started')) < 2; i++) {
    await page.keyboard.press('Enter')
    await page.waitForTimeout(50)
  }
  assert.equal(await count('started'), 2)
  assert.equal(await count('heard'), 0, '沒念到一半就按掉的不算')
  await page.waitForFunction(() => JSON.parse(localStorage.getItem('nmle.usage.v1')!).voices === 1, undefined, { timeout: 20_000 })
  // 關掉或切走分頁時，把還沒送的送出去
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  for (let i = 0; i < 40 && pings.at(-1)?.voices !== 1; i++) await page.waitForTimeout(50)
  assert.deepEqual([pings.at(-1)?.sound, pings.at(-1)?.voices], [true, 1])
  await ctx.close()
})

test('音檔清單第一次載不到：點一下畫面就自己再試，語音照樣念', NO_AUDIO, async () => {
  let failed = 0
  const { ctx, page, played, visit } = await openWithVoice(['fei-0'], {
    before: (c) => c.route('**/audio/manifest.json*', (r) => (failed++ ? r.continue() : r.abort('internetdisconnected'))),
  })
  await map(page).waitFor()
  assert.ok(failed >= 1, '第一次有擋到')
  await visit()
  await played(1)
  await ctx.close()
})

test('音效裝置沒有回應：劇情的自動播放照樣往下；裝置換好後點幾下就有聲音，不用重新整理', NO_AUDIO, async () => {
  const { ctx, page, played, visit } = await openWithVoice([], { deadDevice: true })
  const count = (key: 'silent' | 'voices') => page.evaluate((key) => Number(document.documentElement.dataset[key] ?? 0), key)
  await page.emulateMedia({ reducedMotion: 'reduce' }) // 台詞整句出現，不用等打字
  await visit()
  await page.getByRole('button', { name: '自動' }).click()
  await page.waitForFunction(() => Number(document.documentElement.dataset.silent ?? 0) >= 2, undefined, { timeout: 15_000 })
  for (let i = 0; i < 20 && !(await count('voices')); i++) {
    await page.keyboard.press('ArrowRight') // 焦點還在「自動」上，按 Enter 會變成關掉自動播放
    await page.keyboard.press('1') // 遇到選項就選第一個
    await page.waitForTimeout(400)
  }
  await played(1)
  await ctx.close()
})

test('全程沒有 CSP 違規、未處理的例外和原生對話框', () => assert.deepEqual(problems, []))
