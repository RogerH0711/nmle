// 重拍 README 的截圖（docs/screenshots/）和介紹頁的截圖（data/screenshots/，about.html 用）。畫面改了就重跑，先 build：
//   npm run build --prefix web && npm run screenshots --prefix web      # 本機沒裝 Chromium 就在前面加 E2E_CHANNEL=msedge
// 作答紀錄和排行榜是下面編的示範資料，Supabase 是假的（e2e/fakeSupabase.ts），不會碰到線上資料庫。
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import type { AddressInfo } from 'node:net'
import { fileURLToPath } from 'node:url'
import { chromium, type BrowserContextOptions, type Locator, type Page } from 'playwright'
import { preview } from 'vite'
import { FakeSupabase } from '../e2e/fakeSupabase.ts'
import { encodeAnswers, type StoredAnswer } from '../src/answerStorage.ts'
import type { MockRecord } from '../src/mock.ts'
import type { Outfit } from '../src/outfitRules.ts'
import type { Run } from '../src/run.ts'
import { SESSION_KEY } from '../src/session.ts'
import type { ExamFile, Index, Letter, Question } from '../src/types.ts'

const path = (p: string) => fileURLToPath(new URL(p, import.meta.url))
const read = <T>(file: string): T => JSON.parse(readFileSync(path(`../../data/${file}`), 'utf-8'))
const LETTERS: Letter[] = ['A', 'B', 'C', 'D']

// ---------- 示範資料 ----------
// 每位學姊：答對、答錯幾題，另外幾題答錯後按時複習了兩次。數字要讓五位的好感度不一樣（門檻見 src/affection.ts）
const PROGRESS = [
  { subjects: ['anatomy', 'embryology', 'histology'], right: 96, wrong: 24, reviewed: 8 }, // 沈靜澄：心動
  { subjects: ['physiology', 'biochemistry'], right: 52, wrong: 18, reviewed: 6 }, // 夏以晴：在意
  { subjects: ['microbiology', 'parasitology'], right: 38, wrong: 12, reviewed: 2 }, // 葉縈：熟識
  { subjects: ['pharmacology'], right: 45, wrong: 9, reviewed: 3 }, // 溫芷薰：熟識
  { subjects: ['pathology', 'public_health'], right: 21, wrong: 7, reviewed: 0 }, // 顏緋：初識
]
const SEEN = ['jingcheng-0', 'jingcheng-1', 'jingcheng-2', 'yiqing-0', 'yiqing-1', 'yiqing-2', 'ying-0', 'zhixun-0', 'zhixun-1', 'fei-0'] // 看過的劇情
const DAYS = 14

const index = read<Index>('index.json')
const all = index.papers.flatMap((p) => read<ExamFile>(p.file).questions.filter((q) => q.valid))
const bank = all.filter((q) => !q.free_point && q.answers.length === 1)
const wrongPick = (q: Question) => LETTERS.find((l) => l !== q.answers[0])!

function demoAnswers(): StoredAnswer[] {
  const records: (StoredAnswer & { at: number })[] = []
  const now = Date.now()
  const add = (q: Question, daysAgo: number, correct: boolean) => {
    const at = now - daysAgo * 86_400_000 - (1 + (records.length % 40)) * 60_000
    const picked = correct ? q.answers[0] : wrongPick(q)
    records.push({ id: `demo-${records.length}`, question_id: q.id, picked, correct, answered_at: new Date(at).toISOString(), synced: false, at })
  }
  for (const { subjects, right, wrong, reviewed } of PROGRESS) {
    const mine = bank.filter((q) => q.subject && subjects.includes(q.subject))
    const total = right + wrong + reviewed
    const pick = (i: number) => mine[Math.floor((i * mine.length) / total)] // 平均分散在各份考卷，不會重複
    let n = 0
    for (let i = 0; i < reviewed; i++, n++) {
      add(pick(n), 12, false)
      add(pick(n), 10, true)
      add(pick(n), 5, true)
    }
    for (let i = 0; i < right; i++, n++) add(pick(n), (i * 3) % DAYS, true)
    for (let i = 0; i < wrong; i++, n++) add(pick(n), 1 + ((i * 5) % (DAYS - 1)), false)
  }
  return records.sort((a, b) => a.at - b.at).map(({ at: _, ...r }) => r)
}

/** 考過一次的模擬考。每科答對的比例不一樣，每題花的時間有長有短 */
function demoMock(): MockRecord {
  const paper = index.papers[0]
  const rate: Record<string, number> = { anatomy: 78, embryology: 60, histology: 80, physiology: 74, biochemistry: 66 }
  const picks: Record<string, Letter> = {}
  const times: Record<string, number> = {}
  for (const q of all.filter((q) => q.id.startsWith(`${paper.id}_`))) {
    picks[q.id] = (q.number * 37 + 11) % 100 < (rate[q.subject ?? ''] ?? 70) ? (q.answers[0] ?? 'A') : wrongPick(q)
    times[q.id] = 1000 * (28 + ((q.number * 53) % 61) + (q.number % 17 === 0 ? 60 + ((q.number * 7) % 50) : 0))
  }
  const spent = Object.values(times).reduce((a, b) => a + b, 0)
  const end = Date.now() - 3 * 3_600_000
  return {
    id: 'demo-mock', paper_id: paper.id, picks, times, synced: false,
    started_at: new Date(end - spent).toISOString(), submitted_at: new Date(end).toISOString(),
  }
}

const LEADERBOARD = [
  ['凌晨三點的解剖', 412, 341], ['學弟', 228, 176], ['藥理背不完', 305, 226], ['克氏循環騎士', 160, 113], ['寄生蟲圖鑑', 96, 64], ['只想睡覺', 31, 25],
].map(([display_name, answered, correct]) => ({
  display_name, answered, correct, accuracy: (100 * Number(correct)) / Number(answered), qualified: Number(answered) >= 50, is_me: display_name === '學弟',
}))

// ---------- 網站和瀏覽器 ----------
const server = await preview({ root: path('..'), preview: { port: 0 }, logLevel: 'warn' })
const SITE = `http://localhost:${(server.httpServer.address() as AddressInfo).port}/`
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL, proxy: { server: SITE, bypass: 'localhost' } }) // 除了這個網站都連不到
const converter = await browser.newPage()

/** 存成 webp */
const save = async (name: string, target: Page | Locator) => write(`docs/screenshots/${name}.webp`, await target.screenshot({ animations: 'disabled' }))

/** 介紹頁的圖：截 box 這一塊的上半部，去掉外框（頁面上另外畫框）。四張同一個比例，排在一起才整齊 */
async function saveAbout(name: string, page: Page, box: Locator) {
  await page.evaluate(() => window.scrollTo(0, 0))
  const { x, y, width } = (await box.boundingBox())!
  const clip = { x: x + 1, y: y + 1, width: width - 2, height: (width - 2) * ABOUT_RATIO }
  await write(`data/screenshots/${name}.webp`, await page.screenshot({ animations: 'disabled', clip }))
}

/** 瀏覽器只會截 PNG，所以在空白頁面用 canvas 轉 */
async function write(file: string, shot: Buffer) {
  const png = shot.toString('base64')
  const webp = await converter.evaluate(async (data) => {
    const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob())
    const canvas = new OffscreenCanvas(image.width, image.height)
    canvas.getContext('2d')!.drawImage(image, 0, 0)
    const blob = await canvas.convertToBlob({ type: 'image/webp', quality: 0.86 })
    return new Promise<string>((resolve) => {
      const reader = new FileReader()
      reader.onload = () => resolve((reader.result as string).split(',')[1])
      reader.readAsDataURL(blob)
    })
  }, png)
  const bytes = Buffer.from(webp, 'base64')
  writeFileSync(path(`../../${file}`), bytes)
  console.log(`${file}  ${(bytes.length / 1024).toFixed(0)} KB`)
}

/** 有示範紀錄的瀏覽器。questions：一打開就是這幾題（一般模式）。signedIn：登入的人（排行榜要登入才看得到），他沒有這台裝置上的紀錄 */
async function visit(options: BrowserContextOptions, { signedIn = false, stories = SEEN, mocks = [] as MockRecord[], characterMode = true, questions = [] as string[] } = {}): Promise<Page> {
  const ctx = await browser.newContext({ colorScheme: 'dark', ...options })
  const db = new FakeSupabase()
  await db.install(ctx)
  await ctx.route(/rpc\/leaderboard_weekly/, (r) => r.fulfill({ json: LEADERBOARD, headers: { 'access-control-allow-origin': '*' } }))
  const user = db.addUser('demo@users.invalid', 'demo-password', '學弟')
  await ctx.addInitScript(
    ([answers, session, stories, mocks, characterMode, run]) => {
      if (localStorage.getItem('nmle.player.v1')) return
      let seed = 20 // 抽到的題目、台詞每次都一樣
      Math.random = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646
      sessionStorage.setItem('nmle.title.seen.v1', '1')
      localStorage.setItem('nmle.guide.seen.v1', '1')
      localStorage.setItem('nmle.player.v1', '學弟')
      localStorage.setItem('nmle.shuffleOptions', '0')
      localStorage.setItem('nmle.characterMode', characterMode)
      if (run) localStorage.setItem('nmle.run.v2', run)
      localStorage.setItem('nmle.story.seen.v1', stories)
      localStorage.setItem('nmle.answers.v2.anon', answers)
      localStorage.setItem('nmle.mocks.v1.anon', mocks)
      if (session) localStorage.setItem(session[0], session[1])
    },
    [
      signedIn ? '' : encodeAnswers(demoAnswers()),
      signedIn ? [SESSION_KEY, JSON.stringify(db.session(user))] : null,
      JSON.stringify(stories),
      JSON.stringify(mocks),
      characterMode ? '1' : '0',
      questions.length ? JSON.stringify({ kind: 'list', paperId: null, subject: 'all', order: 'seq', queue: questions, pos: 0, picks: {} } satisfies Run) : '',
    ] as const,
  )
  const page = await ctx.newPage()
  await page.goto(SITE)
  return page
}

const settle = (page: Page) => page.waitForLoadState('networkidle').then(() => page.waitForTimeout(400)) // 立繪淡入、進度條動完
const pin = (page: Page, name: string) => page.locator('.pin, .spot-main').filter({ hasText: name }).first()

/** 在試衣間換上一套，等簾子拉開 */
async function tryOn(page: Page, who: string, outfit: string) {
  await page.locator('.fit-who').getByRole('tab', { name: who }).click()
  await page.locator('.fit-items button').filter({ hasText: outfit }).click()
  await page.locator('.fitting:not(.closed)').waitFor()
  await page.waitForTimeout(400)
  await settle(page)
}

/** 這題的詳解是「已比對」 */
const checked = (q: Question) =>
  read<{ questions: Record<string, { level: string }> }>(`explanations/${q.id.slice(0, q.id.lastIndexOf('_'))}.json`).questions[q.number]?.level === 'checked'

/** 作答到一題適合當範例的：題目短、沒有圖、詳解比對過。回傳那一題 */
async function answerNice(page: Page) {
  for (let i = 0; i < 20; i++) {
    await page.locator('button.option:not([disabled])').first().waitFor()
    const id = await page.evaluate(() => {
      const run = JSON.parse(localStorage.getItem('nmle.run.v2')!) as { queue: string[]; index?: number; pos?: number }
      return run.queue[run.index ?? run.pos ?? 0]
    })
    const q = all.find((b) => b.id === id)!
    const nice = !q.images.length && q.stem.length < 60 && q.options.every((o) => o.length < 45) && checked(q)
    await page.locator('button.option').nth(LETTERS.indexOf(q.answers[0] ?? 'A')).click()
    if (nice) return q
    await page.getByRole('button', { name: '下一題 →' }).click()
  }
  throw new Error('這一回合沒有適合當範例的題目，換一個 seed')
}

const DESKTOP = { viewport: { width: 1080, height: 980 } }
const WIDE = { viewport: { width: 1080, height: 900 } }
const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }
const ABOUT = { ...PHONE, viewport: { width: 390, height: 1600 }, colorScheme: 'light' as const } // 介紹頁：畫面拉長，要截的範圍一次看得到
const ABOUT_RATIO = 908 / 712 // 和 src/staticPages.ts 的 width、height 一樣；剛好截到「正解」那一行、排行的第 7 列，不會切到一半

const shots: Record<string, () => Promise<void>> = {
  async story() {
    const page = await visit({ viewport: { width: 1440, height: 900 } })
    await pin(page, '沈靜澄').click()
    const scene = page.locator('.story')
    await scene.waitFor()
    for (let i = 0; i < 40 && !(await scene.innerText()).includes('不要一直看'); i++) await page.keyboard.press('ArrowRight')
    await page.locator('.story-more').waitFor() // 字打完才會出現
    await settle(page)
    await save('story', page)
  },

  async mapAndFitting() {
    const page = await visit(DESKTOP)
    await settle(page)
    await page.getByRole('button', { name: '關閉通知' }).click() // 會蓋住下面的按鈕；手機那張留著，看得到學姊會傳訊息
    await save('map', page)

    await page.locator('.pin-fitting').click()
    await tryOn(page, '溫芷薰', '草帽與長裙')
    await save('fitting', page.locator('.fitting'))
  },

  /** 全部的造型排成兩排，每一段是一位學姊，背景是試衣間裡她的簾子。服裝或立繪有變就重拍 */
  async outfits() {
    const { characters } = read<{ characters: { id: string; name: string; color: string }[] }>('characters.json')
    const { outfits } = read<{ outfits: Outfit[] }>('outfits.json')
    const of = (id: string) => outfits.filter((o) => o.character === id)
    const row = (list: typeof characters) =>
      `<div class="row">${list
        .map((c) => {
          const figures = of(c.id).map((o) => `<li><img src="${SITE}characters/${c.id}/${o.folder ? `${o.folder}/` : ''}normal.webp"></li>`)
          return `<section style="--char: ${c.color}; flex: ${figures.length}"><ul>${figures.join('')}</ul><h2>${c.name}</h2></section>`
        })
        .join('')}</div>`
    const sorted = [...characters].sort((a, b) => of(b.id).length - of(a.id).length) // 套數多的兩位排上面，兩排的人數差不多
    const page = await (await browser.newContext({ viewport: { width: 1600, height: 1000 } })).newPage()
    await page.setContent(`<style>
      body, ul, h2 { margin: 0; padding: 0; list-style: none; }
      .row { display: flex; height: 500px; }
      section { position: relative; --dark: color-mix(in oklab, var(--char) 38%, #150b1d); --mid: color-mix(in oklab, var(--char) 72%, #1d1028);
        background: linear-gradient(rgb(0 0 0 / 0.4), transparent 16%, transparent 74%, rgb(0 0 0 / 0.6)),
          repeating-linear-gradient(90deg, var(--dark) 0, var(--mid) 14px, color-mix(in oklab, var(--char) 82%, #fff) 24px, var(--mid) 34px, var(--dark) 50px); }
      ul { position: absolute; inset: 12px 26px 46px; display: flex; } /* 兩側留空間，扇子和長髮才不會被切掉 */
      li { position: relative; flex: 1; }
      img { position: absolute; left: 50%; height: 100%; transform: translateX(-50%); }
      h2 { position: absolute; inset: auto 0 8px; color: #fff; font: 700 24px system-ui, 'Microsoft JhengHei', sans-serif; letter-spacing: 2px; text-align: center; text-shadow: 0 1px 4px #000; }
    </style>${row(sorted.slice(0, 2))}${row(sorted.slice(2))}`)
    await settle(page)
    await save('outfits', page)
  },

  async quiz() {
    const page = await visit(DESKTOP, { stories: [...SEEN, 'jingcheng-3'] })
    await pin(page, '沈靜澄').click()
    console.log(`刷題的範例題目：${(await answerNice(page)).id}`)
    await page.getByRole('button', { name: '看詳解（AI 生成）' }).click()
    await settle(page)
    await page.evaluate(() => window.scrollTo(0, 0))
    await save('quiz', page)
  },

  async mock() {
    const page = await visit(WIDE, { mocks: [demoMock()] })
    await page.getByRole('button', { name: '模擬考', exact: true }).click()
    await page.locator('.mock-status .link').first().click()
    await page.locator('.mock-result').waitFor()
    await settle(page)
    await save('mock', page)
  },

  async topics() {
    const page = await visit(WIDE)
    await page.getByRole('button', { name: '題庫', exact: true }).click()
    await page.getByRole('button', { name: '常考排行' }).click()
    await page.locator('.topics').waitFor()
    await settle(page)
    await save('topics', page)
  },

  async leaderboard() {
    const page = await visit({ viewport: { width: 1080, height: 560 } }, { signedIn: true })
    await page.getByRole('button', { name: '排行榜' }).click()
    await page.locator('.board-table').waitFor()
    await settle(page)
    await save('leaderboard', page)
  },

  async phoneMapAndGuide() {
    const page = await visit(PHONE)
    await settle(page)
    await save('mobile_map', page)
    await page.getByRole('button', { name: '說明' }).click()
    await page.getByRole('dialog', { name: '怎麼玩' }).waitFor()
    await settle(page)
    await save('mobile_guide', page)
  },

  async phoneFitting() {
    const page = await visit(PHONE)
    await page.locator('.pin-fitting').click()
    await tryOn(page, '夏以晴', '假日帽T')
    await save('mobile_fitting', page)
  },

  async phoneQuiz() {
    const page = await visit(PHONE, { stories: [...SEEN, 'jingcheng-3'] })
    await pin(page, '沈靜澄').click()
    await answerNice(page)
    await settle(page)
    await save('mobile_quiz', page)
  },

  /** 介紹頁的四張（src/staticPages.ts 的 SHOTS） */
  async about() {
    mkdirSync(path('../../data/screenshots'), { recursive: true })
    await Promise.all([
      (async () => {
        const q = all.find((q) => q.id === '115020_1_053')! // 題目和選項都短，詳解比對過，放得進一張圖
        const page = await visit(ABOUT, { characterMode: false, questions: [q.id] })
        await page.locator('button.option').nth(LETTERS.indexOf(q.answers[0])).click()
        await page.getByRole('button', { name: '看詳解（AI 生成）' }).click()
        await settle(page)
        await saveAbout('quiz', page, page.locator('.card').first())
      })(),
      (async () => {
        const page = await visit(ABOUT, { characterMode: false, mocks: [demoMock()] })
        await page.getByRole('button', { name: '模擬考', exact: true }).click()
        await page.locator('.mock-status .link').first().click()
        await page.locator('.mock-result').waitFor()
        await settle(page)
        await saveAbout('mock', page, page.locator('.mock-result'))
      })(),
      (async () => {
        const page = await visit(ABOUT, { characterMode: false })
        await page.getByRole('button', { name: '題庫', exact: true }).click()
        await page.getByRole('button', { name: '常考排行' }).click()
        await settle(page)
        await saveAbout('topics', page, page.locator('.topics'))
      })(),
      (async () => {
        const page = await visit(ABOUT)
        await settle(page)
        await page.getByRole('button', { name: '關閉通知' }).click()
        await saveAbout('map', page, page.locator('.campus-map-img'))
      })(),
    ])
  },
}

try {
  // 各自一個瀏覽器視窗，同時拍。後面加名稱就只拍那幾個，例如 npm run screenshots --prefix web -- outfits
  const only = process.argv.slice(2)
  await Promise.all(Object.entries(shots).flatMap(([name, shoot]) => (!only.length || only.includes(name) ? [shoot()] : [])))
} finally {
  await browser.close()
  await new Promise<void>((resolve) => server.httpServer.close(() => resolve()))
}
