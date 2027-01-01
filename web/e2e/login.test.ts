// supabase-js 用到時才載入，以及登入、同步、登出、刪除帳號的端對端測試。跑法同 smoke.test.ts。
// 用假的 Supabase（fakeSupabase.ts），不碰線上資料庫，也不用真的帳號；Google 登入頁是假的，但 PKCE 照樣核對。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import type { BrowserContext, Page } from 'playwright'
import { FakeSupabase, SESSION_KEY } from './fakeSupabase.ts'
import { answerCount, downloads, newContext, open, problems, replaced, SITE, waitForCachedQuestions, waitForCount, waitUntil, WEBKIT } from './helpers.ts'

const PASSWORD = 'correct-horse'
const DIST = fileURLToPath(new URL('../dist/', import.meta.url))
const SUPABASE_JS = `/assets/${readdirSync(`${DIST}assets`).find((f) => /^supabase-.*\.js$/.test(f))}`
const timesLoaded = () => downloads.filter((d) => d === SUPABASE_JS).length // 所有測試合計，比較前後的差
const fakes: FakeSupabase[] = []

// WebKit 的網頁歸 service worker 管之後，Playwright 攔不到請求，假的 Supabase 就回應不了。所以在 WebKit 預設不用
// service worker，需要它又要連 Supabase 的測試就略過
const NEEDS_BOTH = WEBKIT && 'Playwright 在 WebKit 攔不到 service worker 接手後的請求'

async function setup(options?: Parameters<typeof newContext>[0]) {
  const ctx = await newContext({ serviceWorkers: !WEBKIT, ...options })
  const db = new FakeSupabase()
  await db.install(ctx)
  fakes.push(db)
  return { ctx, db }
}

/** 已經登入的瀏覽器（fakeSupabase.ts 的 signIn） */
async function signedIn(options?: Parameters<typeof newContext>[0], expiresIn = 3600) {
  const { ctx, db } = await setup(options)
  const user = db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  await db.signIn(ctx, user, expiresIn)
  return { ctx, db, user }
}

const account = (page: Page) => page.locator('header .account')
const nameButton = (page: Page, name: string) => account(page).getByRole('button', { name })
const loginButton = (page: Page) => account(page).getByRole('button', { name: '登入', exact: true })
const status = (page: Page, text: string) => account(page).getByText(text, { exact: true })

async function answerOne(page: Page) {
  await page.locator('button.option:not([disabled])').first().click()
}

/** 等到條件成立，30 秒等不到就失敗（和 Playwright 的等待一樣） */
async function until(condition: () => boolean) {
  const deadline = Date.now() + 30_000
  while (!condition()) {
    if (Date.now() > deadline) throw new Error(`等不到：${condition}`)
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
}

async function fillLogin(page: Page, name: string, password: string) {
  const dialog = page.getByRole('dialog', { name: '登入' })
  await dialog.getByLabel('帳號名稱').fill(name)
  await dialog.getByLabel('密碼', { exact: true }).fill(password)
  return dialog
}

/** 讓 service worker 裝好並接手（第一次造訪的頁面還不歸它管，重新整理後才是），等到題庫也進了快取，離線才打得開 */
async function withServiceWorker(page: Page) {
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await page.locator('button.option').first().waitFor()
  await waitForCachedQuestions(page)
}

/** 連著網路卻載入不了 supabase-js：要回報給 Roger。確認後清掉，最後的總檢查不算這一筆 */
async function expectLoadError(db: FakeSupabase) {
  const errors = () => db.to('/rest/v1/rpc/report_error').map((c) => (c.body as { kind: string }).kind)
  await until(() => errors().length > 0)
  assert.deepEqual(errors(), ['load'])
  db.calls.length = 0
}

async function goOffline(ctx: BrowserContext, db: FakeSupabase, offline: boolean) {
  db.offline = offline
  await ctx.setOffline(offline)
}

/**
 * 之後打開的頁面都以為自己離線：navigator.onLine 是 false、連不到 Supabase，但網頁照樣從測試伺服器來。
 * 不用 service worker，所以 WebKit 也測得到離線打開、再連上網路的完整流程（NEEDS_BOTH）
 */
async function pretendOffline(ctx: BrowserContext, db: FakeSupabase) {
  db.offline = true
  await ctx.addInitScript(() => {
    if (location.protocol === 'about:') return
    Object.defineProperty(navigator, 'onLine', { get: () => sessionStorage.getItem('e2e.online') === '1' })
  })
}

async function backOnline(page: Page, db: FakeSupabase) {
  db.offline = false
  await page.evaluate(() => {
    sessionStorage.setItem('e2e.online', '1')
    window.dispatchEvent(new Event('online'))
  })
}

/** 把存著的登入權杖改成過期：權杖只有一小時，隔天再打開都是過期的 */
const expireToken = (page: Page) =>
  page.evaluate((key) => {
    const session = JSON.parse(localStorage.getItem(key)!) as object
    localStorage.setItem(key, JSON.stringify({ ...session, expires_at: Math.floor(Date.now() / 1000) - 60 }))
  }, SESSION_KEY)

test('沒登入不會下載 supabase-js，打開登入對話框才下載；使用統計照樣送，不帶登入身分', async () => {
  const before = timesLoaded()
  const { ctx, db } = await setup({ serviceWorkers: true })
  const page = await open(ctx)
  await answerOne(page)
  await waitForCount(page, 1)
  await page.evaluate(() => navigator.serviceWorker.ready) // 背景預先快取的檔案也都下載好了
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { value: 'hidden' }) // 切走分頁：馬上送出作答題數
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await until(() => db.to('/rest/v1/rpc/ping_usage').some((c) => (c.body as { answered: number }).answered === 1))
  assert.ok(db.to('/rest/v1/rpc/ping_usage').every((c) => (c.body as { signed_in: boolean }).signed_in === false))
  assert.ok(downloads.includes('/sw.js'))
  assert.equal(timesLoaded(), before)

  await loginButton(page).click()
  await until(() => timesLoaded() === before + 1)
  await ctx.close()
})

test('來過的人登入：supabase-js 會存進快取，之後離線打開也是登入的', { skip: NEEDS_BOTH }, async () => {
  const { ctx, db } = await setup()
  const user = db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  const page = await open(ctx)
  await withServiceWorker(page)
  await loginButton(page).click()
  const dialog = await fillLogin(page, 'roger_test', PASSWORD)
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await status(page, '已同步').waitFor()

  await goOffline(ctx, db, true)
  await page.reload()
  await status(page, '離線，連線後自動同步').waitFor()
  assert.equal(await answerCount(page, user.id), 1)
  await ctx.close()
})

test('登入的人打開時 supabase-js 沒載入成功：照樣看得到自己的紀錄，連上網路自動補同步', async () => {
  const { ctx, db, user } = await signedIn({ serviceWorkers: false })
  replaced.set(SUPABASE_JS, null)
  const page = await open(ctx)
  await status(page, '同步失敗').waitFor()
  assert.equal(await loginButton(page).count(), 0)
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await expectLoadError(db) // 四種紀錄都要同步，只回報一次

  replaced.delete(SUPABASE_JS)
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await nameButton(page, '小明').waitFor()
  await status(page, '已同步').waitFor()
  assert.deepEqual(db.tables.answers.map((r) => r.user_id), [user.id])
  assert.equal(await answerCount(page), 0) // 沒有記到「沒登入」那邊
  await ctx.close()
})

for (const visitor of ['來過的人', '第一次造訪的人']) test(`網站更新過，舊版登入要的檔案不見了（${visitor}）：說明原因，按一下就換成新版`, async () => {
  const ctx = await newContext()
  const page = await open(ctx)
  if (visitor === '來過的人') await withServiceWorker(page)
  else await page.evaluate(() => navigator.serviceWorker.ready) // 舊版的 service worker 裝好了，但還沒接手這一頁
  const version = () =>
    page.evaluate(() => new Promise<string>((resolve) => {
      const { port1, port2 } = new MessageChannel()
      port1.onmessage = (e) => resolve(e.data as string)
      setTimeout(() => resolve('舊版'), 500) // 舊版不會回應
      navigator.serviceWorker.controller!.postMessage('哪一版', [port2])
    }))
  if (visitor === '來過的人') assert.equal(await version(), '舊版')

  // 部署新版：sw.js 換了，舊版的檔案從伺服器上消失
  replaced.set('/sw.js', `${readFileSync(`${DIST}sw.js`, 'utf8')}\nself.addEventListener('message', (e) => e.data === '哪一版' && e.ports[0].postMessage('新版'))`)
  replaced.set(SUPABASE_JS, null)
  await loginButton(page).click()
  const dialog = page.getByRole('dialog', { name: '登入' })
  await dialog.getByText('登入功能載入失敗').waitFor()
  replaced.delete(SUPABASE_JS) // 新版要的檔案在
  const reloaded = page.waitForEvent('load')
  await dialog.getByRole('button', { name: '重新整理網頁' }).click()
  await reloaded
  replaced.clear()
  assert.equal(await version(), '新版')
  const before = timesLoaded()
  await loginButton(page).click()
  await until(() => timesLoaded() > before)
  assert.equal(await dialog.getByText('登入功能載入失敗').count(), 0)
  await ctx.close()
})

test('登入要的檔案暫時下載不到：登入對話框開著時按「重新整理網頁」，之後就能登入', async () => {
  const { ctx, db } = await setup({ serviceWorkers: false })
  const page = await open(ctx)
  replaced.set(SUPABASE_JS, null)
  await loginButton(page).click()
  const dialog = page.getByRole('dialog', { name: '登入' })
  await dialog.getByText('登入功能載入失敗').waitFor()
  await expectLoadError(db)
  replaced.delete(SUPABASE_JS)
  const reloaded = page.waitForEvent('load')
  await dialog.getByRole('button', { name: '重新整理網頁' }).click()
  await reloaded
  await dialog.waitFor({ state: 'detached' })
  const before = timesLoaded()
  await loginButton(page).click()
  await until(() => timesLoaded() > before)
  assert.equal(await dialog.getByRole('alert').count(), 0)
  await ctx.close()
})

test('離線打開登入對話框：說明要連線；連上網路後直接登入，不用重新整理', async () => {
  const { ctx, db } = await setup({ serviceWorkers: false })
  db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  const page = await open(ctx)
  await page.locator('button.option').first().waitFor()
  await ctx.setOffline(true)
  await loginButton(page).click()
  const dialog = page.getByRole('dialog', { name: '登入' })
  await dialog.getByText('連不上網路，登入要連線才能用').waitFor()
  await ctx.setOffline(false)
  await fillLogin(page, 'roger_test', PASSWORD)
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await nameButton(page, '小明').waitFor()
  await ctx.close()
})

test('帳號密碼登入：登入前的作答併進帳號並上傳；重新整理後還是登入的；登出後這台裝置不留紀錄', async () => {
  const { ctx, db } = await setup()
  const user = db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  const page = await open(ctx)
  await answerOne(page)
  await waitForCount(page, 1)

  await loginButton(page).click()
  const dialog = await fillLogin(page, 'Roger_Test ', 'wrong-password')
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await dialog.getByText('帳號名稱或密碼不對').waitFor()
  await fillLogin(page, 'Roger_Test ', PASSWORD)
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await dialog.waitFor({ state: 'detached' })

  await nameButton(page, '小明').waitFor()
  await account(page).getByText('已把這台裝置上沒登入時寫的 1 題併進帳號').waitFor()
  await status(page, '已同步').waitFor()
  assert.equal(await answerCount(page), 0)
  assert.equal(await answerCount(page, user.id), 1)
  assert.deepEqual(db.tables.answers.map((r) => r.user_id), [user.id])

  await page.reload()
  await nameButton(page, '小明').waitFor()
  await page.getByRole('button', { name: '下一題 →' }).click()
  await answerOne(page)
  await waitForCount(page, 2, user.id)
  await status(page, '已同步').waitFor()
  await page.waitForFunction((o) => !localStorage.getItem(`nmle.answers.v2.${o}`)?.includes(',0\n') && !localStorage.getItem(`nmle.answers.v2.${o}`)?.endsWith(',0'), user.id)
  assert.equal(db.tables.answers.length, 2)

  await account(page).getByRole('button', { name: '登出' }).click()
  await loginButton(page).waitFor()
  await page.waitForFunction((o) => localStorage.getItem(`nmle.answers.v2.${o}`) === null, user.id)
  assert.equal(await page.evaluate((k) => localStorage.getItem(k), SESSION_KEY), null)
  assert.equal(db.to('/auth/v1/logout').length, 1)
  await page.reload()
  await loginButton(page).waitFor()
  await ctx.close()
})

test('註冊新帳號：直接登入', async () => {
  const { ctx, db } = await setup()
  const page = await open(ctx)
  await loginButton(page).click()
  const dialog = page.getByRole('dialog', { name: '登入' })
  await dialog.getByRole('tab', { name: '註冊新帳號' }).click()
  await fillLogin(page, 'new_user', PASSWORD)
  await dialog.getByLabel('再輸入一次密碼').fill(PASSWORD)
  await dialog.getByRole('button', { name: '註冊並登入' }).click()
  await nameButton(page, '同學test').waitFor()
  assert.deepEqual(db.users.map((u) => u.email), ['new_user@users.invalid'])
  await ctx.close()
})

test('Google 登入：從 Google 轉回來就登入，網址不留 code；登入前的作答併進帳號', async () => {
  const { ctx, db } = await setup()
  const user = db.addUser('ming@example.com', null, '阿明')
  const page = await open(ctx)
  await answerOne(page)
  await waitForCount(page, 1)
  await loginButton(page).click()
  await page.getByRole('button', { name: '用 Google 登入' }).click()
  await nameButton(page, '阿明').waitFor()
  assert.equal(page.url().replace(/#.*/, ''), SITE)
  await status(page, '已同步').waitFor()
  assert.deepEqual(db.tables.answers.map((r) => r.user_id), [user.id])
  assert.equal(db.to('/auth/v1/token').length, 1)
  await ctx.close()
})

// 從 Google 轉回來卻沒登入成功。Supabase 把錯誤同時放在 ? 和 # 後面。verifier：按登入時存在瀏覽器裡的驗證碼還在
const FAILED_LOGINS = [
  { how: '在 Google 按了取消：不打擾', url: '?error=access_denied&error_description=x#error=access_denied&error_description=x&sb=' },
  {
    how: '伺服器拒絕：附上錯誤代碼', url: '?error=server_error&error_code=unexpected_failure#error=server_error&error_code=unexpected_failure&sb=',
    text: /帳號密碼.*unexpected_failure/, reported: 'unexpected_failure',
  },
  { how: '在別的瀏覽器按的登入：請他用同一個瀏覽器', url: '?code=3f0c1a5e', text: /同一個瀏覽器/, reported: 'other_browser' },
  { how: 'code 過期：附上錯誤代碼', url: '?code=3f0c1a5e', verifier: true, text: /帳號密碼.*flow_state_not_found/, reported: 'flow_state_not_found' },
  { how: '連不上伺服器：不用回報', url: '?code=3f0c1a5e', verifier: true, offline: true, text: /連不上伺服器/ },
]
for (const { how, url, text, reported, verifier, offline } of FAILED_LOGINS) test(`從 Google 轉回來沒登入成功，${how}；網址清乾淨，照樣能刷題`, async () => {
  const { ctx, db } = await setup({ serviceWorkers: false })
  db.offline = !!offline
  if (verifier) await ctx.addInitScript((key) => {
    if (location.protocol !== 'about:') localStorage.setItem(key, JSON.stringify('v'.repeat(56)))
  }, `${SESSION_KEY}-code-verifier`)
  const page = await open(ctx, url)
  await page.waitForFunction((site) => location.href === site, SITE)
  const dialog = page.getByRole('alertdialog', { name: '登入沒有成功' })
  if (text) {
    await dialog.waitFor()
    assert.match(await dialog.innerText(), text)
    await dialog.getByRole('button', { name: '知道了' }).click()
  } else await page.waitForTimeout(300)
  assert.equal(await dialog.count(), 0)
  await loginButton(page).waitFor()
  await answerOne(page)
  await waitForCount(page, 1)

  const reports = () => db.to('/rest/v1/rpc/report_error').map((c) => (c.body as { message: string }).message)
  if (reported) await until(() => reports().length > 0)
  assert.deepEqual(reports(), reported ? [`Google 登入失敗：${reported}`] : [])
  db.calls.length = 0 // 故意弄壞的，最後的總檢查不算
  await ctx.close()
})

test('離線打開：還是登入的，看得到自己的紀錄', async () => {
  // 和下一個測試有重疊，但 service worker 接手後不用連 Supabase，WebKit 也測得到
  const { ctx, db, user } = await signedIn({ serviceWorkers: true })
  const page = await open(ctx)
  await nameButton(page, '小明').waitFor()
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await withServiceWorker(page)
  await waitUntil(page, async () => (await (await caches.open('nmle-supabase')).keys()).length === 1)

  await goOffline(ctx, db, true)
  await page.reload()
  await status(page, '離線，連線後自動同步').waitFor()
  assert.equal(await answerCount(page, user.id), 1)
  await ctx.close()
})

test('離線打開：登入的人看得到自己的紀錄，離線的作答連上網路後補傳', { skip: NEEDS_BOTH }, async () => {
  const { ctx, db, user } = await signedIn()
  const page = await open(ctx)
  await nameButton(page, '小明').waitFor()
  await withServiceWorker(page)
  await nameButton(page, '小明').waitFor()
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await status(page, '已同步').waitFor()

  await goOffline(ctx, db, true)
  await page.reload()
  await status(page, '離線，連線後自動同步').waitFor()
  assert.equal(await answerCount(page, user.id), 1)
  await page.getByRole('button', { name: '下一題 →' }).click()
  await answerOne(page)
  await waitForCount(page, 2, user.id)
  assert.equal(await answerCount(page), 0) // 沒有記到「沒登入」那邊

  await goOffline(ctx, db, false)
  await status(page, '已同步').waitFor()
  await page.waitForFunction((o) => !localStorage.getItem(`nmle.answers.v2.${o}`)?.endsWith(',0'), user.id)
  assert.equal(db.tables.answers.length, 2)
  await ctx.close()
})

test('離線打開、登入權杖過期：還是看得到自己的紀錄，連上網路後換新權杖、補傳離線時的作答', async () => {
  const { ctx, db, user } = await signedIn({ serviceWorkers: false })
  const page = await open(ctx)
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await status(page, '已同步').waitFor()

  await expireToken(page)
  await pretendOffline(ctx, db)
  await page.reload()
  await status(page, '離線，連線後自動同步').waitFor()
  assert.equal(await loginButton(page).count(), 0)
  await page.getByRole('button', { name: '下一題 →' }).click()
  await answerOne(page)
  await waitForCount(page, 2, user.id)
  assert.equal(await answerCount(page), 0) // 沒有記到「沒登入」那邊

  await backOnline(page, db)
  await nameButton(page, '小明').waitFor()
  await status(page, '已同步').waitFor()
  assert.deepEqual(db.tables.answers.map((r) => r.user_id), [user.id, user.id])
  assert.equal(db.to('/auth/v1/token').length, 1)
  await ctx.close()
})

test('連得上網路卻換不到新的登入權杖（訊號差）：不會用沒登入的身分同步，通了之後自動補', async () => {
  const { ctx, db, user } = await signedIn({ serviceWorkers: false }, -60)
  db.offline = true
  await ctx.clock.install() // supabase-js 會連續試 30 秒，失敗後一分鐘內不再試，用假的時鐘快轉
  const page = await open(ctx)
  const forward = async (seconds: number) => {
    for (let s = 0; s < seconds; s += 5) {
      await page.clock.runFor(5000)
      await page.waitForTimeout(20) // 讓請求有時間回來
    }
  }
  await status(page, '同步中…').waitFor()
  assert.equal(await loginButton(page).count(), 0)
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await forward(60)
  await status(page, '離線，連線後自動同步').waitFor()
  assert.equal(await loginButton(page).count(), 0)

  db.offline = false
  await forward(120)
  await status(page, '已同步').waitFor()
  await nameButton(page, '小明').waitFor()
  assert.deepEqual(db.tables.answers.map((r) => r.user_id), [user.id])
  assert.ok(db.to('/rest/v1/answers').every((c) => c.userId === user.id))
  await ctx.close()
})

test('離線又權杖過期時登出：這台裝置馬上登出，別的分頁跟著變，連上網路後還是登出的', async () => {
  const { ctx, db, user } = await signedIn({ serviceWorkers: false }, -60)
  await pretendOffline(ctx, db)
  const a = await open(ctx)
  const b = await open(ctx)
  await status(b, '離線，連線後自動同步').waitFor()
  await answerOne(a)
  await waitForCount(a, 1, user.id)
  await account(a).getByRole('button', { name: '登出' }).click()
  await loginButton(a).waitFor()
  await loginButton(b).waitFor()
  assert.equal(await answerCount(a, user.id), 1) // 還沒上傳的留著，下次登入再傳

  await backOnline(a, db)
  await a.waitForTimeout(500)
  assert.equal(await a.evaluate((key) => localStorage.getItem(key), SESSION_KEY), null)
  assert.equal(await loginButton(a).count(), 1)
  assert.equal(db.to('/auth/v1/token').length, 0)
  await ctx.close()
})

test('登入權杖過期：打開網站時自動更新；登入被撤銷就變回沒登入', async () => {
  const { ctx, db } = await signedIn({}, -60)
  const page = await open(ctx)
  await nameButton(page, '小明').waitFor()
  await status(page, '已同步').waitFor()
  assert.deepEqual(db.to('/auth/v1/token').map((c) => c.query.grant_type), ['refresh_token'])
  await ctx.close()

  const other = await signedIn({}, -60)
  other.db.revokeAll()
  const page2 = await open(other.ctx)
  await page2.waitForFunction((k) => localStorage.getItem(k) === null, SESSION_KEY)
  await loginButton(page2).waitFor()
  await other.ctx.close()
})

test('兩台裝置登入同一個帳號：一台登出，另一台還是登入的', async () => {
  const { ctx, db, user } = await signedIn()
  const other = await newContext({ serviceWorkers: !WEBKIT })
  await db.install(other)
  await other.addInitScript(
    ([key, session]) => {
      if (location.protocol === 'about:' || sessionStorage.getItem('e2e.seeded')) return
      sessionStorage.setItem('e2e.seeded', '1')
      localStorage.setItem(key, session)
    },
    [SESSION_KEY, JSON.stringify(db.session(user, -60))] as const, // 權杖過期：打開時要向伺服器換新的，被登出就換不到
  )
  const a = await open(ctx)
  await status(a, '已同步').waitFor()
  await account(a).getByRole('button', { name: '登出' }).click()
  await loginButton(a).waitFor()
  assert.deepEqual(db.to('/auth/v1/logout').map((c) => c.query.scope), ['local'])
  await a.reload()
  await loginButton(a).waitFor() // 這台真的登出了

  const b = await open(other)
  await nameButton(b, '小明').waitFor()
  await status(b, '已同步').waitFor()
  assert.deepEqual(db.to('/auth/v1/token').map((c) => c.query.grant_type), ['refresh_token'])
  await answerOne(b)
  await until(() => db.tables.answers.length === 1) // 還能用這個帳號上傳
  await ctx.close()
  await other.close()
})

test('開著兩個分頁：一個登入或登出，另一個跟著變', async () => {
  const { ctx, db } = await setup()
  db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  const a = await open(ctx)
  const b = await open(ctx)
  await loginButton(b).waitFor()
  await loginButton(a).click()
  const dialog = await fillLogin(a, 'roger_test', PASSWORD)
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await nameButton(a, '小明').waitFor()
  await nameButton(b, '小明').waitFor()
  await account(b).getByRole('button', { name: '登出' }).click()
  await loginButton(b).waitFor()
  await loginButton(a).waitFor()
  await ctx.close()
})

test('模擬考、收藏在登入時一起併進帳號；排行榜、改暱稱', async () => {
  const { ctx, db } = await setup()
  const user = db.addUser('roger_test@users.invalid', PASSWORD, '小明')
  const page = await open(ctx)
  await page.getByRole('button', { name: '收藏這題' }).click()
  await page.getByRole('button', { name: '模擬考', exact: true }).click()
  await page.getByRole('row').getByRole('button', { name: '開始' }).first().click()
  await page.getByRole('alertdialog').getByRole('button', { name: '開始' }).click()
  await page.locator('.mock-bar').waitFor()
  await page.waitForTimeout(100) // 第一題停留的時間要大於 0
  await page.locator('.mock-bar').getByRole('button', { name: '交卷' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: '交卷' }).click()
  await page.locator('.mock-result').waitFor()
  await page.reload()

  await page.getByRole('button', { name: '排行榜' }).click()
  await page.getByText('登入後才能看排行榜').waitFor()
  await page.locator('.board').getByRole('button', { name: '登入' }).click()
  const dialog = await fillLogin(page, 'roger_test', PASSWORD)
  await dialog.getByRole('button', { name: '登入', exact: true }).click()
  await page.locator('.board').getByText('你上榜了：這週寫了 60 題，正確率 75.0%').waitFor() // 登入後排行榜直接出現，不用重開
  await page.locator('.board').getByText('目前只有你上榜').waitFor()

  await page.waitForFunction((o) => localStorage.getItem(`nmle.mocks.v1.${o}`)?.includes('"synced":true'), user.id)
  await page.waitForFunction((o) => localStorage.getItem(`nmle.marks.v1.${o}`)?.includes('"synced":true'), user.id)
  assert.equal(db.tables.mock_exams.length, 1)
  // 每題花的時間不上傳（資料庫沒有這個欄位），同步後這台裝置上的還在
  assert.equal('times' in db.tables.mock_exams[0], false)
  assert.match((await page.evaluate((o) => localStorage.getItem(`nmle.mocks.v1.${o}`), user.id)) ?? '', /"times":\{"\d{6}_[12]_001":\d+\}/)
  assert.deepEqual(db.tables.question_marks.map((m) => [m.user_id, m.favorite]), [[user.id, true]])

  await nameButton(page, '小明').click()
  await account(page).getByLabel('暱稱').fill('夜讀中')
  await account(page).getByRole('button', { name: '儲存' }).click()
  await nameButton(page, '夜讀中').waitFor()
  assert.equal(user.displayName, '夜讀中')
  await ctx.close()
})

test('排行榜：上榜不到 5 人先講自己的進度，滿 5 人才排名次', async () => {
  const { ctx, db } = await signedIn()
  const other = (i: number) => ({ display_name: `同學${i}`, answered: 80, correct: 40, accuracy: 50, qualified: true, is_me: false })
  db.board.weekly.push(other(1), other(2), other(3))
  const page = await open(ctx)
  const board = page.locator('.board')
  const names = board.locator('.board-table tbody tr')
  await page.getByRole('button', { name: '排行榜', exact: true }).click()
  await board.getByText('目前 4 人上榜，滿 5 人就會排出名次').waitFor()
  assert.equal(await names.count(), 0, '名單要自己打開')
  await board.getByRole('button', { name: '看目前的名單' }).click()
  assert.equal(await names.count(), 4)
  assert.deepEqual(await board.locator('.board-table th').allTextContents(), ['暱稱', '正確率', '題數'])

  await board.getByRole('tab', { name: '連續作答天數' }).click()
  await board.getByText('今天寫滿 10 題，就是連續第 1 天').waitFor()
  await board.getByText('還沒有人上榜，你可以是第一個').waitFor()
  assert.equal(await board.getByRole('button', { name: '看目前的名單' }).count(), 0)
  await board.getByRole('tab', { name: '模擬考' }).click()
  await board.getByText('選一份沒考過的考卷，考完模擬考就上榜').waitFor()

  db.board.weekly.push(other(4)) // 第 5 個人
  await board.getByRole('tab', { name: '週榜正確率' }).click()
  await names.nth(4).waitFor()
  assert.deepEqual(await board.locator('.board-table tbody td:first-child').allTextContents(), ['1', '2', '3', '4', '5'])
  assert.equal(await board.locator('.board-sparse').count(), 0)
  await ctx.close()
})

test('刪除帳號：雲端和這台裝置的紀錄都清掉', async () => {
  const { ctx, db, user } = await signedIn()
  const page = await open(ctx)
  await nameButton(page, '小明').waitFor()
  await answerOne(page)
  await waitForCount(page, 1, user.id)
  await nameButton(page, '小明').click()
  await account(page).getByRole('button', { name: '刪除帳號' }).click()
  const confirm = page.getByRole('alertdialog')
  await confirm.getByRole('textbox').fill('刪除')
  await confirm.getByRole('button', { name: '永久刪除' }).click()
  await page.getByText('帳號已刪除').waitFor()
  const reloaded = page.waitForEvent('load')
  await page.getByRole('button', { name: '知道了' }).click()
  await reloaded
  await loginButton(page).waitFor()
  assert.deepEqual(db.users, [])
  const left = await page.evaluate(() => Object.keys(localStorage))
  assert.deepEqual(left.filter((k) => k.includes(user.id) || k.startsWith('sb-')), [])
  await ctx.close()
})

test('回報疑義：沒登入匿名送出，登入時算在帳號上；離線時先留著', async () => {
  const report = async (page: Page) => {
    await page.getByRole('button', { name: '回報疑義' }).click()
    await page.getByRole('button', { name: '送出回報' }).click()
    await page.getByText('已回報這題').waitFor()
  }
  const before = timesLoaded()
  const { ctx, db } = await setup()
  const page = await open(ctx)
  await report(page)
  assert.deepEqual(db.tables.reports.map((r) => r.user_id), [null])
  assert.equal(timesLoaded(), before)
  await goOffline(ctx, db, true)
  await answerOne(page)
  await page.getByRole('button', { name: '下一題 →' }).click()
  await report(page)
  await page.getByText('還沒送出，之後會自動重送').waitFor()
  await goOffline(ctx, db, false)
  await page.getByText('還沒送出，之後會自動重送').waitFor({ state: 'detached' })
  assert.deepEqual(db.tables.reports.map((r) => r.user_id), [null, null])
  await ctx.close()

  const me = await signedIn()
  const page2 = await open(me.ctx)
  await nameButton(page2, '小明').waitFor()
  await report(page2)
  assert.deepEqual(me.db.tables.reports.map((r) => r.user_id), [me.user.id])
  await me.ctx.close()
})

test('全站正確率：沒登入也看得到', async () => {
  const { ctx, db } = await setup()
  const page = await open(ctx)
  const saved = await page.waitForFunction(() => (JSON.parse(localStorage.getItem('nmle.run.v2') ?? '{}') as { queue?: string[] }).queue?.[0])
  const id = await saved.jsonValue()
  db.tables.question_stats.push({ question_id: id, answered: 12, correct: 9 })
  await answerOne(page)
  await page.getByText('全站 12 人寫過，75% 第一次就答對').waitFor()
  await ctx.close()
})

test('登入流程沒有意外的請求、同步錯誤、CSP 違規或沒處理的例外；使用統計不帶登入身分', () => {
  assert.deepEqual(fakes.flatMap((f) => f.unexpected), [])
  assert.deepEqual(fakes.flatMap((f) => f.to('/rest/v1/rpc/ping_usage').filter((c) => c.headers.authorization)), [])
  assert.deepEqual(fakes.flatMap((f) => f.to('/rest/v1/rpc/report_error').map((c) => c.body)), [])
  assert.deepEqual(problems, [])
})
