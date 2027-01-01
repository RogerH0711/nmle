// 端對端測試：訪客能不能走到目的地。第一次打開、只用鍵盤、從分享的連結進來，以及中途按返回。
// 執行方式和 smoke.test.ts 一樣（要先 build）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import type { BrowserContext, Page } from 'playwright'
import { encodeAnswers } from '../src/answerStorage.ts'
import type { Index } from '../src/types.ts'
import { browser, downloads, newContext, open, problems, replaced, SITE, WEBKIT } from './helpers.ts'

const PHONE = { viewport: { width: 390, height: 664 }, hasTouch: true, isMobile: true }

/** 第一次來的人：沒看過封面和說明，也還沒選稱呼（newContext 會跳過這些） */
async function firstVisit(options: Parameters<typeof browser.newContext>[0] = {}): Promise<BrowserContext> {
  const ctx = await browser.newContext(options)
  await ctx.route(/supabase\.co|challenges\.cloudflare\.com/, (r) => r.abort())
  return ctx
}

const inSite = (page: Page) => assert.ok(page.url().startsWith(SITE), `離開網站了：${page.url()}`)
const question = (page: Page) => page.locator('button.option').first()
const map = (page: Page) => page.locator('.pin, .spot-main').first()

test('第一次打開：封面只有「開始」，接著是學姊們的漫畫說明，可以直接刷題', async () => {
  const ctx = await firstVisit(PHONE)
  const page = await open(ctx)
  assert.deepEqual(await page.locator('.title-screen button').allInnerTexts(), ['開始'])
  await page.getByRole('button', { name: '開始' }).click()
  const guide = page.getByRole('dialog', { name: '怎麼玩' })
  await guide.waitFor()
  assert.equal(await guide.getByRole('tab').count(), 0, '第一次只有漫畫，沒有其他分頁')
  const panels = guide.getByRole('list', { name: '漫畫' }).locator('> li')
  assert.equal(await panels.count(), 6)
  assert.match(await panels.first().innerText(), /歷屆試題[\s\S]*免費，不用登入/)
  // 人物放大後超出格子，視窗不能因此變成可以左右捲
  assert.equal(await guide.evaluate((el) => el.scrollWidth - el.clientWidth), 0)
  await guide.getByRole('button', { name: '直接刷題' }).click()
  await question(page).waitFor()
  assert.equal(await page.getByRole('dialog').count(), 0, '不應該跳出說明或選稱呼')
  await question(page).click()
  await page.locator('.feedback').waitFor()
  // 返回是校園地圖，這時才問稱呼
  await page.goBack()
  await map(page).waitFor()
  await page.getByRole('dialog', { name: '選擇稱呼' }).waitFor()
  // 只有第一次會自動跳出來
  await page.reload()
  await page.getByRole('dialog', { name: '選擇稱呼' }).waitFor()
  assert.equal(await guide.count(), 0)
  await page.mouse.click(5, 5)
  assert.equal(await page.getByRole('dialog', { name: '選擇稱呼' }).count(), 1, '第一次是必選的，點外面不會關')
  await ctx.close()
})

/** 收下使用統計，不送出去。回傳每次送的「最遠走到哪一步」（src/usageStep.ts） */
async function collectSteps(ctx: BrowserContext) {
  const steps: number[] = []
  await ctx.route(/\/rpc\/ping_usage/, async (r) => {
    if (r.request().method() === 'POST') steps.push((r.request().postDataJSON() as { step: number }).step)
    await r.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } })
  })
  return steps
}

test('使用統計記最遠走到哪一步：走到新的一步才送，往回走和當天再打開不算；從題庫連結進來的是題庫', async () => {
  const ctx = await firstVisit({ serviceWorkers: 'block' }) // WebKit 的網頁歸 service worker 管之後，攔不到請求
  const steps = await collectSteps(ctx)
  const page = await open(ctx)
  await page.getByRole('button', { name: '開始' }).click()
  await page.getByRole('button', { name: '去找學姊' }).click()
  const player = page.getByRole('dialog', { name: '選擇稱呼' })
  await player.getByRole('button', { name: '學妹' }).click()
  await player.getByRole('button', { name: '開始' }).click()
  await map(page).click()
  await page.locator('.story').getByRole('button', { name: '跳過' }).click()
  await question(page).waitFor()
  await page.goBack()
  await map(page).waitFor()
  await page.getByRole('button', { name: '題庫', exact: true }).click()
  await page.locator('.bank').waitFor()
  assert.deepEqual(steps, [1, 2, 3, 4, 5, 7])
  await page.reload()
  await page.locator('.bank').waitFor()
  assert.deepEqual(steps, [1, 2, 3, 4, 5, 7, 7])
  await ctx.close()

  const shared = await firstVisit({ serviceWorkers: 'block' })
  const fromLink = await collectSteps(shared)
  const bank = await open(shared, '#/bank/all?q=vancomycin')
  await bank.getByRole('button', { name: /^刷這/ }).click()
  await question(bank).waitFor()
  assert.deepEqual(fromLink, [0, 6, 7]) // 載入好之前還沒看到東西，先記「有打開」
  await shared.close()
})

test('只用鍵盤：從封面、說明、選稱呼、地圖、劇情一路走到作答', { skip: WEBKIT && 'Safari 預設要按 Option＋Tab 才會選到按鈕' }, async () => {
  const ctx = await firstVisit({ viewport: { width: 1280, height: 800 } })
  const page = await open(ctx)
  /** 按 Tab 直到選到這個按鈕，再按 Enter */
  const tabTo = async (name: RegExp) => {
    const seen: string[] = []
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press('Tab')
      const text = await page.evaluate(() => {
        const el = document.activeElement
        return el instanceof HTMLButtonElement ? el.innerText.replace(/\s+/g, ' ').trim() : ''
      })
      seen.push(text.slice(0, 12))
      if (name.test(text)) return page.keyboard.press('Enter')
    }
    assert.fail(`按 Tab 選不到 ${name}：${seen.join('、')}`)
  }
  await page.locator('.title-start').waitFor()
  await page.keyboard.press('Enter') // 還沒選任何按鈕時，Enter 就是「開始」
  await page.getByRole('dialog', { name: '怎麼玩' }).waitFor()
  await tabTo(/^去找學姊$/)
  await page.getByRole('dialog', { name: '選擇稱呼' }).waitFor()
  await tabTo(/^學弟$/)
  await tabTo(/^開始$/)
  await map(page).waitFor()
  await tabTo(/一起讀書/)
  await page.locator('.story').waitFor()
  const line = () => page.locator('.story-box .sr-only').innerText()
  const first = await line()
  await page.keyboard.press('Enter') // 還沒選按鈕：先把整句顯示完
  await page.keyboard.press('Enter') // 下一句
  assert.notEqual(await line(), first)
  await tabTo(/^跳過$/) // 選到按鈕時，Enter 是按那個按鈕，不是下一句
  await page.locator('.story').waitFor({ state: 'detached' })
  await question(page).waitFor()
  await page.keyboard.press('1')
  await page.locator('.feedback').waitFor()
  await ctx.close()
})

test('劇情用點的：點畫面是下一句，按鈕之間的空隙不算；紀錄點一下就回來；自動播放時點一下切回手動', async () => {
  const ctx = await newContext({ characterMode: true })
  const page = await open(ctx)
  await map(page).click()
  await page.locator('.story').waitFor()
  const line = () => page.locator('.story-box .sr-only').innerText()
  const tap = () => page.mouse.click(300, 250) // 人物那一帶，沒有按鈕
  const typed = () => page.locator('.story-more').waitFor() // 這句的字都打完了，再點就是下一句
  const first = await line()
  await typed()
  await tap()
  const second = await line()
  assert.notEqual(second, first)
  await typed()

  await page.getByRole('button', { name: '紀錄' }).click()
  await page.locator('.story-backlog').click()
  await page.locator('.story-backlog').waitFor({ state: 'detached' })
  assert.equal(await line(), second, '關掉紀錄，還停在同一句')
  const [auto, fast] = [page.getByRole('button', { name: '自動' }), page.getByRole('button', { name: '快轉' })]
  const [a, b] = [(await auto.boundingBox())!, (await fast.boundingBox())!]
  assert.ok(b.x - (a.x + a.width) > 2, '兩個按鈕之間要有空隙')
  await page.mouse.click((a.x + a.width + b.x) / 2, a.y + a.height / 2)
  assert.equal(await line(), second, '點到按鈕之間的空隙，不應該跳下一句')
  await auto.click()
  assert.equal(await auto.getAttribute('aria-pressed'), 'true')
  await tap()
  assert.equal(await auto.getAttribute('aria-pressed'), 'false')

  const choices = page.locator('.story-choices')
  for (let i = 0; i < 80 && !(await choices.count()); i++) await tap()
  await choices.waitFor()
  const asked = await page.locator('.story-box').innerText()
  await tap() // 要選一個才會往下
  assert.equal(await choices.count(), 1)
  await choices.getByRole('button').first().click()
  await choices.waitFor({ state: 'detached' })
  assert.notEqual(await page.locator('.story-box').innerText(), asked)
  await ctx.close()
})

// 同一次操作裡關掉一個畫面又打開另一個，返回鍵的紀錄曾經多退一筆：下一次按返回就離開網站（backStack.ts）
test('返回鍵：從題庫開始刷題、從清單重看劇情之後，返回還在網站裡', async () => {
  const ctx = await newContext({ characterMode: true, mobile: true })
  await ctx.addInitScript(() => localStorage.setItem('nmle.story.seen.v1', '["jingcheng-0","yiqing-0","ying-0","zhixun-0","fei-0"]'))
  const page = await open(ctx)
  await map(page).waitFor()
  await page.getByRole('button', { name: '題庫', exact: true }).click()
  await page.getByRole('searchbox', { name: '搜尋題目' }).fill('vancomycin')
  await page.getByRole('button', { name: /^刷這/ }).click()
  await question(page).waitFor()
  await page.goBack()
  await map(page).waitFor()
  inSite(page)

  await page.getByRole('button', { name: '劇情' }).first().click()
  await page.getByRole('button', { name: '重看' }).first().click()
  await page.locator('.story').waitFor()
  await page.getByRole('button', { name: '跳過' }).click()
  await page.locator('.story').waitFor({ state: 'detached' })
  await page.waitForTimeout(300) // 原本是過一下才跳走
  inSite(page)
  assert.ok(await map(page).isVisible())
  await ctx.close()
})

test('返回鍵：交卷後直接打開題庫，返回還在網站裡', async () => {
  const ctx = await newContext({ characterMode: true, mobile: true })
  const page = await open(ctx)
  await map(page).waitFor()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('region', { name: '隨機組卷' }).getByRole('button', { name: '醫學(二)' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '開始' }).click()
  await page.locator('.mock-grid .cell').first().waitFor()
  await page.locator('.mock-bar').getByRole('button', { name: '交卷' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '交卷' }).click()
  await page.getByRole('button', { name: '題庫', exact: true }).click()
  await page.getByRole('searchbox', { name: '搜尋題目' }).waitFor()
  await page.goBack()
  await page.waitForTimeout(300)
  inSite(page)
  assert.equal(await page.locator('.bank').count(), 0)
  await ctx.close()
})

test('從分享的題庫連結進來：可以開始刷題，也可以離開題庫', async () => {
  const ctx = await newContext({ characterMode: true, mobile: true })
  const practice = await open(ctx, '#/bank/all?q=vancomycin')
  await practice.getByRole('button', { name: /^刷這/ }).click()
  await question(practice).waitFor()
  await practice.waitForTimeout(300) // 原本會被帶回題庫
  assert.equal(await practice.locator('.bank').count(), 0)
  await practice.goBack()
  await map(practice).waitFor()

  const leave = await open(ctx, '#/bank/115090_1/56')
  await leave.locator('.bank-item').waitFor()
  await leave.getByRole('button', { name: '題庫', exact: true }).click()
  await map(leave).waitFor()
  await leave.waitForTimeout(300)
  assert.equal(await leave.locator('.bank').count(), 0)
  assert.equal(new URL(leave.url()).hash, '')
  await ctx.close()
})

test('在題庫裡貼上另一個題庫網址：切換過去，返回回到上一個', async () => {
  const ctx = await newContext({ characterMode: true })
  const page = await open(ctx, '#/bank')
  const paste = (hash: string) => page.evaluate((h) => void (location.hash = h), hash)
  const search = page.getByRole('searchbox', { name: '搜尋題目' })
  await search.waitFor()
  await paste('#/bank/topics')
  await page.locator('.topic-list').waitFor()
  await paste('#/bank/all?q=vancomycin')
  await search.waitFor()
  assert.equal(await search.inputValue(), 'vancomycin')
  await page.goBack()
  await page.locator('.topic-list').waitFor()
  await page.goBack()
  await search.waitFor()
  assert.equal(await search.inputValue(), '')
  // 換過網址之後離開題庫，也不會被帶回來
  await paste('#/bank/115090_1')
  await page.getByText('共 100 題').waitFor()
  await page.getByRole('button', { name: '題庫', exact: true }).click()
  await map(page).waitFor()
  await page.waitForTimeout(300)
  assert.equal(await page.locator('.bank').count(), 0)
  inSite(page)
  await ctx.close()
})

// service worker 以前把每個網址都接去首頁，打錯網址的人只看到封面，看不到 404 頁
test('來過的人：首頁由 service worker 打開，其他網址直接連網路（打錯網址才看得到 404 頁）', { skip: WEBKIT && 'WebKit 的測試環境看不出是不是 service worker 回應的' }, async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload() // 第一次打開時還沒接手
  await page.waitForFunction(() => !!navigator.serviceWorker.controller)
  const fromWorker = async (path: string) => (await page.goto(SITE + path))?.fromServiceWorker()
  assert.equal(await fromWorker('?a=1'), true)
  for (const path of ['no-such-page', 'q/115090_1/56.html', 'about.html', 'privacy.html']) assert.equal(await fromWorker(path), false, path)
  await page.goto(`${SITE}404.html`)
  await page.getByRole('link', { name: /首頁|開始刷題/ }).first().waitFor()
  await ctx.close()
})

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)'

test('在 LINE 裡點連結打開：建議換到平常的瀏覽器，連到同一個畫面；登入時不給 Google', async () => {
  const ctx = await firstVisit({ ...PHONE, userAgent: `${IPHONE} Mobile/15E148 Safari Line/14.20.0` })
  await ctx.addInitScript(() => {
    navigator.clipboard.writeText = (text) => Promise.resolve(void ((window as unknown as { copied: string }).copied = text))
  })
  const page = await open(ctx, '#/bank/115090_1/56') // 別人分享的一題
  const notice = page.getByRole('region', { name: '換到平常的瀏覽器' })
  await notice.getByText('現在是 LINE 內建的瀏覽器').waitFor()
  assert.equal(await notice.getByRole('link', { name: '用瀏覽器打開' }).getAttribute('href'), `${SITE}?openExternalBrowser=1#/bank/115090_1/56`)
  await notice.getByRole('button', { name: '複製網址' }).click()
  await notice.getByText('已複製').waitFor()
  assert.equal(await page.evaluate(() => (window as unknown as { copied: string }).copied), `${SITE}#/bank/115090_1/56`)

  await page.getByRole('button', { name: '登入', exact: true }).click()
  const login = page.getByRole('dialog', { name: '登入' })
  await login.getByText('這裡不能用 Google 登入').waitFor()
  assert.equal(await login.getByRole('button', { name: '用 Google 登入' }).count(), 0)
  assert.equal(await login.getByLabel('帳號名稱').count(), 1)
  await page.keyboard.press('Escape')

  await notice.getByRole('button', { name: '知道了' }).click()
  await page.reload()
  await page.locator('.bank-item').first().waitFor()
  assert.equal(await notice.count(), 0, '按過「知道了」就不再提醒')

  await page.evaluate(() => localStorage.removeItem('nmle.notice.app.v1'))
  await page.goto(`${SITE}?openExternalBrowser=1#/bank/115090_1/56`) // 點了連結卻還在 LINE 裡
  await notice.getByRole('button', { name: '複製網址' }).waitFor()
  assert.equal(await notice.getByRole('link', { name: '用瀏覽器打開' }).count(), 0)
  await ctx.close()
})

test('Safari 沒登入寫了 20 題：換題時才提醒紀錄可能不見，可以直接登入', async () => {
  const ctx = await newContext()
  const safari = await browser.newContext({ ...PHONE, userAgent: `${IPHONE} Version/18.2 Mobile/15E148 Safari/604.1`, storageState: await ctx.storageState() })
  await ctx.close()
  await safari.route(/supabase\.co|challenges\.cloudflare\.com/, (r) => r.abort())
  const answers = encodeAnswers(
    Array.from({ length: 19 }, (_, i) => ({
      id: `aaaaaaaa-0000-4000-8000-${String(i).padStart(12, '0')}`, question_id: `105020_1_${String(i + 1).padStart(3, '0')}`,
      picked: 'A' as const, correct: true, answered_at: new Date(Date.now() - i * 60_000).toISOString(), synced: false,
    })),
  )
  await safari.addInitScript((data) => {
    sessionStorage.setItem('nmle.title.seen.v1', '1')
    localStorage.setItem('nmle.guide.seen.v1', '1')
    localStorage.setItem('nmle.characterMode', '0')
    if (!localStorage.getItem('nmle.answers.v2.anon')) localStorage.setItem('nmle.answers.v2.anon', data)
  }, answers)
  const page = await open(safari)
  const notice = page.getByRole('region', { name: '紀錄可能會不見' })
  await question(page).click() // 第 20 題
  await page.locator('.feedback').waitFor()
  assert.equal(await notice.count(), 0, '看詳解時不能突然把畫面往下推')
  await page.getByRole('button', { name: '下一題 →' }).click()
  await notice.getByText('你寫的 20 題').waitFor()
  await notice.getByRole('button', { name: '登入', exact: true }).click()
  await page.getByRole('dialog', { name: '登入' }).getByRole('button', { name: '用 Google 登入' }).waitFor()
  await safari.close()
})

// 以前新的 service worker 要等網站的分頁全部關掉才接手，一直開著分頁的人重新整理也還是舊版
test('網站更新後：打開過一次，下次重新整理就是新版，不用先關掉分頁', async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  await page.evaluate(() => navigator.serviceWorker.ready)
  const checks = () => downloads.filter((path) => path === '/sw.js').length // 瀏覽器問過幾次有沒有新版
  const before = checks()
  await page.reload()
  await page.waitForFunction(() => !!navigator.serviceWorker.controller)
  const version = () =>
    page.evaluate(
      () =>
        new Promise<string>((resolve) => {
          const { port1, port2 } = new MessageChannel()
          port1.onmessage = (e) => resolve(e.data as string)
          navigator.serviceWorker.controller?.postMessage('version', [port2])
          setTimeout(() => resolve('舊版'), 300) // 舊版不會回答
        }),
    )
  assert.equal(await version(), '舊版')
  // 瀏覽器在重新整理後約 2 秒才檢查有沒有新版，等它檢查完再部署新版。不等的話，檢查可能剛好撞上下面的重新整理：
  // 那一頁會一直是舊版，下一次打開才換（直接操作瀏覽器試過，使用者不會卡住），這裡就等不到了（1/1 在 GitHub 上失敗過）
  for (let i = 0; i < 100 && checks() === before; i++) await page.waitForTimeout(100)
  const sw = readFileSync(new URL('../dist/sw.js', import.meta.url), 'utf-8')
  replaced.set('/sw.js', `${sw}\nself.addEventListener('message', (e) => e.data === 'version' && e.ports[0].postMessage('新版'))`)
  try {
    await page.reload()
    for (let i = 0; i < 25 && (await version()) === '舊版'; i++) await page.waitForTimeout(100)
    assert.equal(await version(), '新版')
  } finally {
    replaced.delete('/sw.js')
  }
  await ctx.close()
})

test('試衣間：沒解鎖的也能試穿但不會真的換上；送給她就換上、扣書籤，地圖上也換了', async () => {
  // 答對 310 題藥理（書籤 310 加上每天的 5）：溫芷薰是「熟識」，300 書籤的買得起，600 的要「在意」
  const { papers } = JSON.parse(readFileSync(new URL('../../data/index.json', import.meta.url), 'utf-8')) as Index
  const ids = papers.flatMap((p) =>
    (p.subject_runs ?? [])
      .filter(([, , subject]) => subject === 'pharmacology')
      .flatMap(([from, to]) => Array.from({ length: to - from + 1 }, (_, i) => `${p.id}_${String(from + i).padStart(3, '0')}`)),
  )
  const at = new Date(Date.now() - 3_600_000).toISOString()
  const answers = encodeAnswers(ids.slice(0, 310).map((question_id, i) => ({ id: `t${i}`, question_id, picked: 'A', correct: true, answered_at: at, synced: false })))
  const ctx = await newContext({ characterMode: true, mobile: true })
  await ctx.addInitScript((a) => {
    if (location.protocol === 'about:' || localStorage.getItem('nmle.answers.v2.anon')) return
    localStorage.setItem('nmle.answers.v2.anon', a)
    localStorage.setItem('nmle.story.seen.v1', JSON.stringify(['zhixun-0', 'zhixun-1']))
  }, answers)
  const page = await open(ctx)
  const room = page.getByRole('dialog', { name: '試衣間' })
  const items = room.locator('.fit-items button')
  const figure = room.locator('.fit-figure img')
  const shows = (folder: string) => page.waitForFunction((f) => !document.querySelector('.fitting.closed') && document.querySelector('.fit-figure img')?.getAttribute('src')?.includes(`/zhixun/${f}`), folder)
  const wearing = () => page.evaluate(() => JSON.parse(localStorage.getItem('nmle.outfits.v1.anon') ?? '{}') as Record<string, string>)

  await page.locator('.pin-fitting').click()
  await room.getByRole('tab', { name: '溫芷薰' }).click()
  await shows('normal')
  await items.filter({ hasText: '冬日大衣' }).click()
  await shows('winter/')
  await room.getByText('好感度到「在意」就能送').waitFor()
  // 看得到全身：整張立繪都在台子裡面，沒有被切掉
  const [img, stage] = [await figure.boundingBox(), await room.locator('.fit-stage').boundingBox()]
  assert.ok(img && stage && img.y >= stage.y && img.y + img.height <= stage.y + stage.height, '立繪超出台子')
  await page.goBack()
  await room.waitFor({ state: 'detached' })
  inSite(page)
  assert.deepEqual(await wearing(), {}, '只是試穿，不應該換上')

  // 從商店也能進來，而且停在同一位學姊
  await page.getByRole('button', { name: /^商店/ }).click()
  const shop = page.getByRole('dialog', { name: '商店' })
  await shop.getByRole('tab', { name: '溫芷薰' }).click()
  await shop.getByRole('button', { name: '幫溫芷薰換衣服' }).click()
  await items.filter({ hasText: '草帽與長裙' }).click()
  await shows('summer/')
  const balance = async () => Number((await room.locator('.shop-balance').innerText()).match(/\d+/)![0])
  const before = await balance()
  await room.getByRole('button', { name: /^送給她/ }).click()
  await room.getByRole('button', { name: '送出' }).click()
  await room.locator('.fit-speech').waitFor()
  assert.equal(await balance(), before - 300)
  assert.deepEqual(await wearing(), { zhixun: 'zhixun_summer' })
  assert.ok(await room.getByRole('button', { name: '穿著中', exact: true }).isDisabled())

  // 穿搭分享圖：關掉只回到試衣間
  await room.getByRole('button', { name: '分享這身穿搭' }).click()
  await page.getByRole('img', { name: '溫芷薰穿著「草帽與長裙」的全身圖' }).waitFor()
  await page.goBack()
  await page.getByRole('dialog', { name: '分享圖' }).waitFor({ state: 'detached' })
  await room.getByRole('button', { name: '分享這身穿搭' }).click()
  await page.getByRole('dialog', { name: '分享圖' }).waitFor()
  await page.mouse.click(5, 5) // 點外面也一樣
  await page.getByRole('dialog', { name: '分享圖' }).waitFor({ state: 'detached' })
  assert.equal(await room.count(), 1)
  await page.goBack()
  await room.waitFor({ state: 'detached' })
  assert.match((await page.locator('.pin').filter({ hasText: '溫芷薰' }).locator('img').getAttribute('src'))!, /\/zhixun\/summer\//)
  await ctx.close()
})

test('以上過程沒有 CSP 違規、未處理的例外和原生對話框', () => assert.deepEqual(problems, []))
