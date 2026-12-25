// 端對端測試：斷線與慢網路。載入不到題目時要留在原本的畫面、說明原因、能再試一次，不能整個網站只剩一行錯誤。
// 執行方式和 smoke.test.ts 一樣（要先 build）。service worker 發的請求攔不到，除了離線那條都關掉。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { BrowserContext, Page } from 'playwright'
import { answerExplained, newContext, open, problems, waitForCachedQuestions } from './helpers.ts'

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

test('全程沒有 CSP 違規、未處理的例外和原生對話框', () => assert.deepEqual(problems, []))
