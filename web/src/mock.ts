import type { Letter, PaperInfo, Question } from './types'
import { pickRound, subjectQuestionIds } from './run.ts'

// 模擬考：一份考卷限時作答、交卷才看答案（規則同正式考試：100 題、2 小時）。
// 分數只用題目資料和選的答案算，和資料庫的 leaderboard_mock 同一套規則：
// 官方一律給分的題目不論有沒有作答都給分（包含沒出題的那種），其他題選到正解之一才給分。

export const MOCK_MINUTES = 120
export const PASS_SCORE = 60 // 正式考試是兩科平均 60 分及格，單科只當參考
export const MOCK_HIGH = 70 // 達到這個分數，角色說 mock_high 台詞
export const MIN_RANKED_MINUTES = 10 // 作答不到這麼久就交卷的不列入排行榜（資料庫的 prepare_mock_exam 同一個數字）
export const MIN_RANKED_ANSWERS = 50 // 寫不到這麼多題的也不列入（同上）

/** 作答中的模擬考（只存在這台裝置） */
export interface MockSession {
  id: string
  paperId: string
  startedAt: string // ISO 時間
  picks: Record<string, Letter>
  flags: string[] // 標記「等一下再看」的題目 id
  pos: number
  questions?: string[] // 只有隨機組卷：抽到的題目，順序就是出題順序
  times?: Record<string, number> // 每題在畫面上停留幾毫秒（addTime）
}

/** 交卷後的紀錄（正式考卷的會同步到 Supabase 的 mock_exams） */
export interface MockRecord {
  id: string
  paper_id: string
  started_at: string
  submitted_at: string
  picks: Record<string, Letter>
  synced: boolean
  questions?: string[] // 只有隨機組卷；這種紀錄只存在這台裝置，不同步（mockStore.ts）
  times?: Record<string, number> // 每題在畫面上停留幾毫秒；只存在這台裝置，不同步
}

export interface MockScore {
  score: number
  total: number
  answered: number
  bySubject: Map<string, { total: number; correct: number }>
}

/** 模擬考會出的題目：可作答的題目，依題號排序 */
export function mockQueue(questions: Question[]) {
  return questions.filter((q) => q.valid).sort((a, b) => a.number - b.number).map((q) => q.id)
}

export function isMockCorrect(q: Question, pick: Letter | undefined) {
  return q.free_point || (!!pick && q.answers.includes(pick))
}

export function scoreMock(questions: Question[], picks: Record<string, Letter>): MockScore {
  const bySubject = new Map<string, { total: number; correct: number }>()
  let score = 0
  let total = 0
  let answered = 0
  for (const q of questions) {
    if (!q.valid && !q.free_point) continue // 沒出題也沒給分的題目不算進滿分
    total++
    if (q.valid && picks[q.id]) answered++
    const ok = isMockCorrect(q, picks[q.id])
    if (ok) score++
    if (!q.valid) continue // 沒出題的送分題只加總分，不列進學科
    const key = q.subject ?? 'unknown'
    const row = bySubject.get(key) ?? { total: 0, correct: 0 }
    row.total++
    if (ok) row.correct++
    bySubject.set(key, row)
  }
  return { score, total, answered, bySubject }
}

export function deadline(startedAt: string) {
  return new Date(startedAt).getTime() + MOCK_MINUTES * 60_000
}

/** 交卷時間：時間到之後才交（例如關掉分頁、隔天才打開）就算在時間到的那一刻 */
export function submitTime(startedAt: string, now = Date.now()) {
  return new Date(Math.min(now, deadline(startedAt))).toISOString()
}

/** 把這題從 since 到現在停留的時間加進去。時間到之後的不算（例如電腦睡眠、隔天才打開） */
export function addTime(s: MockSession, id: string, since: number, now = Date.now()): MockSession {
  const ms = Math.min(now, deadline(s.startedAt)) - since
  return ms > 0 ? { ...s, times: { ...s.times, [id]: (s.times?.[id] ?? 0) + ms } } : s
}

const SLOWEST = 5

/** 每題花的時間：平均、各科平均、花最久的幾題。沒有紀錄（這個功能之前考的、在別台裝置考的）回傳 null */
export function timeStats(questions: Question[], times: Record<string, number> = {}) {
  const seen = questions.filter((q) => q.valid && times[q.id] > 0)
  if (!seen.length) return null
  const average = (qs: Question[]) => qs.reduce((ms, q) => ms + times[q.id], 0) / qs.length
  return {
    average: average(seen),
    bySubject: new Map([...new Set(seen.map((q) => q.subject))].map((s) => [s ?? 'unknown', average(seen.filter((q) => q.subject === s))])),
    slowest: [...seen].sort((a, b) => times[b.id] - times[a.id]).slice(0, SLOWEST),
  }
}

/** 1:05:09、4:59 */
export function formatClock(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`
}

/** 作答不到 MIN_RANKED_MINUTES 分鐘就交卷：不列入排行榜 */
export function tooQuick(r: { started_at: string; submitted_at: string }) {
  return new Date(r.submitted_at).getTime() - new Date(r.started_at).getTime() < MIN_RANKED_MINUTES * 60_000
}

/** 寫不到 MIN_RANKED_ANSWERS 題：不列入排行榜，例如點進去就離開、時間到自動交卷的 */
export function tooFew(r: Pick<MockRecord, 'picks'>) {
  return Object.keys(r.picks).length < MIN_RANKED_ANSWERS
}

/** 每份考卷第一次模擬考的紀錄 id（排行榜只採計這些） */
export function firstAttempts(records: MockRecord[]) {
  const first = new Map<string, MockRecord>()
  for (const r of records) {
    if (r.questions) continue // 隨機組卷不列入排行榜
    const cur = first.get(r.paper_id)
    if (!cur || r.started_at < cur.started_at || (r.started_at === cur.started_at && r.id < cur.id)) {
      first.set(r.paper_id, r)
    }
  }
  return new Set([...first.values()].map((r) => r.id))
}

/**
 * 高分交卷後由哪位角色來說話：這份考卷裡，她負責的學科得分率最高的那位。
 * 得分率一樣時，選題數多的。考卷裡沒有她負責的學科就不算。
 */
export function bestCharacter<C extends { subjects: string[] }>(
  questions: Question[],
  picks: Record<string, Letter>,
  characters: C[],
): C | undefined {
  let best: { c: C; rate: number; total: number } | undefined
  for (const c of characters) {
    const mine = questions.filter((q) => q.valid && q.subject && c.subjects.includes(q.subject))
    if (!mine.length) continue
    const rate = mine.filter((q) => isMockCorrect(q, picks[q.id])).length / mine.length
    if (!best || rate > best.rate || (rate === best.rate && mine.length > best.total)) {
      best = { c, rate, total: mine.length }
    }
  }
  return best?.c
}

// ---------- 隨機組卷 ----------
// 從歷年題庫照正式考卷的學科比例抽 100 題。不列入排行榜，也不算好感度的模擬考條件（每次題目不同，不能比較）。

/** 隨機組卷的 paperId；資料庫只收正式考卷的代號，所以這種紀錄不會上傳 */
export const RANDOM_PAPERS = [
  { id: 'random_1', paper: '醫學(一)' },
  { id: 'random_2', paper: '醫學(二)' },
]

export const randomLabel = (paperId: string) => `隨機組卷 ${RANDOM_PAPERS.find((r) => r.id === paperId)?.paper ?? ''}`.trim()

/** 各科出幾題：照最新一份考卷的學科順序和題數（105 年的分科和現在不同，不能取平均） */
export function randomPlan(papers: Pick<PaperInfo, 'id' | 'paper' | 'subject_runs'>[], paper: string): [subject: string, count: number][] {
  const latest = papers.filter((p) => p.paper === paper).reduce<(typeof papers)[number] | undefined>((max, p) => (!max || p.id > max.id ? p : max), undefined)
  const counts = new Map<string, number>()
  for (const [lo, hi, s] of latest?.subject_runs ?? []) counts.set(s, (counts.get(s) ?? 0) + hi - lo + 1)
  return [...counts]
}

const SPARE = 8 // 每科多抽幾題，扣掉不能出題的和送分題

/** 抽題號，沒寫過的優先；每科多抽幾題，載入考卷後再用 fillRandom 決定 */
export function drawRandom(papers: Pick<PaperInfo, 'id' | 'subject_runs'>[], plan: [string, number][], answered: Set<string>) {
  return plan.map(([subject, count]) => ({ count, ids: pickRound(subjectQuestionIds(papers, [subject]), answered, count + SPARE) }))
}

/** 去掉不能出題的、送分題和四個選項都對的，每科取到規定的題數 */
export function fillRandom(drawn: { count: number; ids: string[] }[], questions: Map<string, Question>): string[] {
  return drawn.flatMap(({ count, ids }) =>
    ids.filter((id) => {
      const q = questions.get(id)
      return !!q && q.valid && !q.free_point && q.answers.length < 4
    }).slice(0, count),
  )
}
