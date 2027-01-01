// 無障礙檢查：每個主要畫面跑 axe-core（WCAG 2.2 AA 和它建議的做法），不能有任何違規。執行方式和 smoke.test.ts 一樣。
// 手機版另外檢查 320 px 寬放不放得下。
// axe 只抓得到大約一半的問題：對比、按鈕名稱、標題層級、地標這類。只用鍵盤走不走得完在 flow.test.ts 測。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import type { BrowserContext, Page } from 'playwright'
import type { AxeResults, RunOptions } from 'axe-core'
import { FakeSupabase } from './fakeSupabase.ts'
import { answerExplained, browser, open } from './helpers.ts'

const AXE = readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf-8')
const OPTIONS: RunOptions = {
  runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'],
  rules: { 'target-size': { enabled: true } }, // 點擊範圍至少 24×24（WCAG 2.2），axe 預設沒開
}

const LINE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Safari Line/14.20.0'

// 手機和電腦的版面、淺色和深色的配色。電腦淺色沒有另外測：版面同電腦深色、配色同手機淺色
const VARIANTS = {
  手機淺色: { viewport: { width: 390, height: 700 }, hasTouch: true, isMobile: true, colorScheme: 'light' },
  手機深色: { viewport: { width: 390, height: 700 }, hasTouch: true, isMobile: true, colorScheme: 'dark' },
  電腦深色: { viewport: { width: 1280, height: 800 }, colorScheme: 'dark' },
} as const

for (const [variant, options] of Object.entries(VARIANTS)) {
  const found: string[] = []

  const context = async ({ characterMode = true, skipIntro = true, serviceWorkers = true, userAgent = undefined as string | undefined } = {}): Promise<BrowserContext> => {
    const ctx = await browser.newContext({
      ...options,
      userAgent,
      reducedMotion: 'reduce', // 動畫播到一半的顏色不算
      serviceWorkers: serviceWorkers ? 'allow' : 'block', // 要攔截資料檔的測試關掉（helpers.ts）
    })
    await ctx.route(/supabase\.co|challenges\.cloudflare\.com/, (r) => r.abort())
    await ctx.addInitScript(
      ([mode, skip]) => {
        if (location.protocol === 'about:') return
        localStorage.setItem('nmle.characterMode', mode ? '1' : '0')
        if (!skip) return
        sessionStorage.setItem('nmle.title.seen.v1', '1')
        localStorage.setItem('nmle.guide.seen.v1', '1')
        localStorage.setItem('nmle.player.v1', '學弟')
      },
      [characterMode, skipIntro],
    )
    return ctx
  }

  const check = async (page: Page, screen: string) => {
    // 題庫清單看不到的卡片先用估的高度（content-visibility: auto）：還沒排好的卡片，按鈕會算在下一張卡片的標題上，
    // 夠快的機器（GitHub 的）會量到。全部排好再檢查
    await page.evaluate(async () => {
      const cards = document.querySelectorAll<HTMLElement>('.bank-item')
      if (!cards.length) return
      cards.forEach((e) => (e.style.contentVisibility = 'visible'))
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    })
    await page.evaluate(AXE)
    const { violations } = await page.evaluate(
      (o) => (window as unknown as { axe: { run: (d: Document, o: RunOptions) => Promise<AxeResults> } }).axe.run(document, o),
      OPTIONS,
    )
    for (const v of violations) {
      for (const n of v.nodes.slice(0, 3)) found.push(`${screen}｜${v.id}：${v.help}｜${n.html.slice(0, 120)}｜${n.failureSummary?.split('\n')[1]?.trim() ?? ''}`)
    }
    // 320 px 寬（WCAG 1.4.10，等於 1280 px 的螢幕放大到 400%）：整頁不能要左右捲
    if (options.viewport.width > 500) return
    await page.setViewportSize({ width: 320, height: options.viewport.height })
    await page.waitForTimeout(100) // 等版面重排
    const width = await page.evaluate(() => document.documentElement.scrollWidth)
    if (width > 320) found.push(`${screen}｜320 px 寬時要左右捲：內容寬 ${width} px`)
    await page.setViewportSize(options.viewport)
  }

  test(`無障礙：${variant}的每個主要畫面`, async () => {
    await Promise.all([
      (async () => {
        const ctx = await context({ skipIntro: false })
        const page = await open(ctx)
        await page.locator('.title-start').waitFor()
        await check(page, '封面')
        await page.locator('.title-start').click()
        const guide = page.getByRole('dialog', { name: '怎麼玩' })
        await guide.waitFor()
        await check(page, '第一次的漫畫說明')
        await guide.getByRole('button', { name: '去找學姊' }).click()
        const player = page.getByRole('dialog', { name: '選擇稱呼' })
        await player.waitFor()
        await check(page, '選稱呼')
        await player.getByRole('button', { name: '學弟' }).click()
        await player.getByRole('button', { name: '開始' }).click()
        await player.waitFor({ state: 'detached' })
        await page.getByRole('button', { name: '說明' }).click()
        for (const tab of await guide.getByRole('tab').all()) {
          await tab.click()
          await check(page, `說明：${await tab.innerText()}`)
        }
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context()
        const page = await open(ctx)
        await page.locator('.pin, .spot-main').first().waitFor()
        await check(page, '校園地圖')
        for (const [name, button] of [
          ['商店', page.getByRole('button', { name: /^商店/ })],
          ['試衣間', page.locator('.pin-fitting, .spot-fitting .spot-main').first()],
          ['訊息', page.getByRole('button', { name: /^訊息/ })],
          ['能力值', page.getByRole('button', { name: '能力值' })],
          ['圖書館', page.locator('.pin-review, .spot-review .spot-main').first()],
        ] as const) {
          await button.click()
          const dialog = page.getByRole('dialog', { name })
          await dialog.waitFor()
          await check(page, name)
          await page.keyboard.press('Escape')
          await dialog.waitFor({ state: 'detached' })
        }
        await page.locator('.pin, .spot-main').first().click()
        await page.locator('.story').waitFor()
        await check(page, '劇情')
        await page.getByRole('button', { name: '紀錄' }).click()
        await check(page, '劇情的紀錄')
        await page.keyboard.press('Escape')
        await page.keyboard.press('Escape')
        await page.locator('button.option').first().waitFor()
        await check(page, '題目（角色模式）')
        await answerExplained(page)
        await page.getByRole('button', { name: /看詳解/ }).click()
        await page.getByRole('button', { name: '寫筆記' }).click()
        await page.getByRole('button', { name: '回報疑義' }).click()
        await check(page, '作答後：詳解、筆記、回報')
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context({ characterMode: false })
        const page = await open(ctx)
        await page.locator('button.option').first().waitFor()
        await check(page, '題目（一般模式）')
        await page.locator('.goal-status').click()
        await check(page, '考試倒數')
        await page.keyboard.press('Escape')
        await page.getByRole('button', { name: /^聲音/ }).click()
        await check(page, '聲音')
        await page.getByRole('button', { name: /^聲音/ }).click()
        await page.getByRole('button', { name: '排行榜' }).click()
        await check(page, '排行榜（沒登入）')
        await page.locator('.board').getByRole('button', { name: '登入' }).click()
        await check(page, '登入')
        await page.getByRole('tab', { name: '註冊新帳號' }).click()
        await check(page, '註冊')
        await page.keyboard.press('Escape')
        await page.getByRole('button', { name: '模擬考', exact: true }).click()
        await check(page, '模擬考')
        await page.getByRole('region', { name: '隨機組卷' }).getByRole('button', { name: '醫學(二)' }).click()
        const confirm = page.getByRole('alertdialog')
        await confirm.waitFor()
        await check(page, '確認對話框')
        await confirm.getByRole('button', { name: '開始' }).click()
        await page.locator('.mock-grid .cell').first().waitFor()
        await page.locator('button.option').first().click()
        await page.getByRole('button', { name: '標記', exact: true }).click()
        await check(page, '模擬考作答')
        await page.locator('.mock-bar').getByRole('button', { name: '交卷' }).click()
        await confirm.getByRole('button', { name: '交卷' }).click()
        await page.locator('.mock-result').waitFor()
        await check(page, '模擬考成績')
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context({ characterMode: false, serviceWorkers: false })
        const db = new FakeSupabase()
        await db.install(ctx)
        await db.signIn(ctx, db.addUser('roger_test@users.invalid', 'correct-horse', '小明'))
        const other = { display_name: '同學A1B2', answered: 12, correct: 6, accuracy: 50, qualified: false, is_me: false }
        db.board.weekly.push(other)
        const page = await open(ctx)
        await page.getByRole('button', { name: '排行榜', exact: true }).click()
        await page.getByRole('button', { name: '看目前的名單' }).click()
        await check(page, '排行榜（上榜不到 5 人）')
        await page.getByRole('tab', { name: '連續作答天數' }).click()
        await page.getByText('就是連續第 1 天').waitFor()
        await check(page, '排行榜：連續作答天數（還沒有人上榜）')
        db.board.weekly.push(...Array.from({ length: 4 }, () => ({ ...other, answered: 70, qualified: true })))
        await page.getByRole('tab', { name: '週榜正確率' }).click()
        await page.getByRole('columnheader', { name: '名次' }).waitFor()
        await check(page, '排行榜（排名次）')
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context({ characterMode: false, userAgent: LINE })
        const page = await open(ctx)
        await page.getByText('現在是 LINE 內建的瀏覽器').waitFor()
        await check(page, '內建瀏覽器的提醒')
        await page.getByRole('button', { name: '登入', exact: true }).click()
        await page.getByText('這裡不能用 Google 登入').waitFor()
        await check(page, '在內建瀏覽器登入')
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context({ characterMode: false, serviceWorkers: false })
        let fail = () => {}
        const slow = new Promise<void>((resolve) => (fail = resolve))
        await ctx.route('**/explanations/*.json*', async (r) => {
          await slow
          await r.abort()
        })
        const page = await open(ctx)
        await page.locator('button.option').first().click()
        await page.getByText('詳解載入中').waitFor()
        await check(page, '作答後：詳解載入中')
        fail()
        await page.getByText('詳解載入失敗').waitFor()
        await check(page, '作答後：詳解載入失敗')
        await ctx.route('**/questions/*.json*', (r) => r.abort())
        await page.getByLabel('考卷').selectOption('108030_2')
        await page.getByRole('alertdialog').waitFor()
        await check(page, '考卷載入失敗的通知')
        await page.getByRole('button', { name: '知道了' }).click()
        await page.reload()
        await page.getByText('題庫載入失敗').waitFor()
        await check(page, '一打開就載入失敗')
        await ctx.close()
      })(),
      (async () => {
        const ctx = await context({ characterMode: false })
        const bank = await open(ctx, '#/bank/all?q=vancomycin')
        await bank.locator('mark').first().waitFor()
        await bank.getByRole('button', { name: '顯示正解' }).first().click()
        await bank.getByRole('button', { name: /看詳解/ }).first().waitFor() // 載入後會把下面的題目往下推
        await check(bank, '題庫搜尋')
        const topics = await open(ctx, '#/bank/topics')
        await topics.locator('.topic-list').waitFor()
        await check(topics, '常考排行')
        const page = await open(ctx, 'privacy.html')
        await check(page, '隱私權政策')
        for (const path of ['about.html', 'q/index.html', 'q/topics.html', 'q/115090_1.html', 'q/115090_1/56.html', '404.html']) {
          await page.goto(new URL(path, page.url()).href)
          await page.locator('details').evaluateAll((ds) => ds.forEach((d) => ((d as HTMLDetailsElement).open = true)))
          await check(page, path)
        }
        await ctx.close()
      })(),
    ])
    assert.deepEqual(found, [])
  })
}
