// 模擬考的計分與計時規則（要和資料庫的 leaderboard_mock 一致）。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  addTime, bestCharacter, drawRandom, fillRandom, firstAttempts, formatClock, mockQueue, randomLabel, randomPlan, scoreMock, submitTime,
  timeStats, tooFew, tooQuick,
  type MockRecord, type MockSession,
} from './mock.ts'
import type { Letter, Question } from './types.ts'

const q = (number: number, subject: string, answers: Letter[], extra: Partial<Question> = {}): Question => ({
  id: `115090_1_${String(number).padStart(3, '0')}`,
  number,
  subject,
  subject_status: 'range',
  stem: '',
  options: ['', '', '', ''],
  answers,
  free_point: false,
  answer_note: null,
  override_reason: null,
  images: [],
  explanation: null,
  explanation_status: 'none',
  valid: true,
  issues: [],
  ...extra,
})

const paper = [
  q(1, 'anatomy', ['A']),
  q(2, 'anatomy', ['B', 'D']), // 一題多解
  q(3, 'physiology', ['A', 'B', 'C', 'D'], { free_point: true }), // 一律給分
  q(4, 'physiology', ['A', 'B', 'C', 'D'], { free_point: true, valid: false }), // 沒出題但給分
  q(5, 'physiology', ['C'], { valid: false }), // 解析有問題、沒出題也沒給分
]

test('計分：一題多解選到其中一個就對；送分題沒作答也給分', () => {
  const s = scoreMock(paper, { '115090_1_001': 'B', '115090_1_002': 'D' })
  assert.equal(s.score, 3) // 第 2、3、4 題
  assert.equal(s.total, 4) // 第 5 題不算進滿分
  assert.equal(s.answered, 2)
})

test('計分：沒出題的送分題只加總分，不列進學科', () => {
  const s = scoreMock(paper, {})
  assert.deepEqual(s.bySubject.get('physiology'), { total: 1, correct: 1 })
  assert.deepEqual(s.bySubject.get('anatomy'), { total: 2, correct: 0 })
})

test('出題順序：只出可作答的題目，依題號排列', () => {
  assert.deepEqual(mockQueue([paper[2], paper[0], paper[4], paper[1]]), ['115090_1_001', '115090_1_002', '115090_1_003'])
})

test('交卷時間：時間到之後才交，算在時間到的那一刻', () => {
  const start = '2026-10-15T01:00:00.000Z'
  assert.equal(submitTime(start, Date.parse('2026-10-15T02:30:00Z')), '2026-10-15T02:30:00.000Z')
  assert.equal(submitTime(start, Date.parse('2026-10-16T09:00:00Z')), '2026-10-15T03:00:00.000Z')
})

test('每題花的時間：累加、不改到原本的紀錄，時間到之後的不算', () => {
  const at = (iso: string) => Date.parse(iso)
  const s: MockSession = { id: 'a', paperId: '115090_1', startedAt: '2026-12-25T01:00:00.000Z', picks: {}, flags: [], pos: 0 }
  const once = addTime(s, 'q1', at('2026-12-25T01:00:00Z'), at('2026-12-25T01:01:00Z'))
  const twice = addTime(addTime(once, 'q2', at('2026-12-25T01:01:00Z'), at('2026-12-25T01:01:05Z')), 'q1', at('2026-12-25T01:01:05Z'), at('2026-12-25T01:01:35Z'))
  assert.deepEqual(twice.times, { q1: 90_000, q2: 5_000 })
  assert.equal(s.times, undefined)
  // 開著睡著，隔天才打開：只算到時間到的那一刻；時間到之後才打開的不算
  assert.equal(addTime(s, 'q1', at('2026-12-25T02:50:00Z'), at('2026-12-26T01:00:00Z')).times?.q1, 600_000)
  assert.equal(addTime(s, 'q1', at('2026-12-26T01:00:00Z'), at('2026-12-26T01:00:01Z')), s)
})

test('每題花的時間：各科平均、花最久的 5 題；沒有紀錄的模擬考不顯示', () => {
  const qs = [1, 2, 3, 4, 5, 6, 7].map((n) => q(n, n <= 3 ? 'anatomy' : 'physiology', ['A']))
  const id = (n: number) => qs[n - 1].id
  const times = { [id(1)]: 60_000, [id(2)]: 120_000, [id(4)]: 30_000, [id(5)]: 40_000, [id(6)]: 50_000, [id(7)]: 10_000 } // 第 3 題沒看過
  const t = timeStats(qs, times)
  assert.ok(t)
  assert.deepEqual([...t.bySubject], [['anatomy', 90_000], ['physiology', 32_500]])
  assert.deepEqual(t.slowest.map((x) => x.number), [2, 1, 6, 5, 4])
  assert.equal(Math.round(t.average), 51_667)
  assert.equal(timeStats(qs), null)
  assert.equal(timeStats(qs, {}), null)
})

test('倒數顯示', () => {
  assert.equal(formatClock(2 * 3600_000), '2:00:00')
  assert.equal(formatClock(3909_000), '1:05:09')
  assert.equal(formatClock(299_001), '5:00') // 不足一秒進位，倒數到 0 才是真的時間到
  assert.equal(formatClock(-5000), '0:00')
})

test('作答不到 10 分鐘就交卷不列入排行榜', () => {
  assert.equal(tooQuick({ started_at: '2026-10-25T00:00:00Z', submitted_at: '2026-10-25T00:09:59Z' }), true)
  assert.equal(tooQuick({ started_at: '2026-10-25T00:00:00Z', submitted_at: '2026-10-25T00:10:00Z' }), false)
})

test('寫不到 50 題不列入排行榜', () => {
  const picks = (n: number) => Object.fromEntries(Array.from({ length: n }, (_, i) => [`115090_1_${String(i + 1).padStart(3, '0')}`, 'A' as const]))
  assert.equal(tooFew({ picks: {} }), true)
  assert.equal(tooFew({ picks: picks(49) }), true)
  assert.equal(tooFew({ picks: picks(50) }), false)
})

test('每份考卷只有第一次模擬考列入排行榜', () => {
  const r = (id: string, paper_id: string, started_at: string): MockRecord => ({
    id, paper_id, started_at, submitted_at: started_at, picks: {}, synced: true,
  })
  const ids = firstAttempts([
    r('b', '115090_1', '2026-10-16T00:00:00Z'),
    r('a', '115090_1', '2026-10-15T00:00:00Z'),
    r('c', '115090_2', '2026-10-17T00:00:00Z'),
  ])
  assert.deepEqual([...ids].sort(), ['a', 'c'])
})

test('高分時由負責學科得分率最高的角色說話，不是題數最多的', () => {
  const jingcheng = { id: 'jingcheng', subjects: ['anatomy'] }
  const yiqing = { id: 'yiqing', subjects: ['physiology'] }
  const fei = { id: 'fei', subjects: ['pathology'] } // 這份考卷沒有她的學科
  const qs = [
    q(1, 'anatomy', ['A']),
    q(2, 'anatomy', ['A']),
    q(3, 'physiology', ['A']),
    q(4, 'physiology', ['A']),
    q(5, 'physiology', ['A']),
  ]
  const all = (ids: number[]) => Object.fromEntries(ids.map((n) => [`115090_1_00${n}`, 'A' as Letter]))
  // 解剖 2/2、生理 2/3：題數較少的沈靜澄得分率較高
  assert.equal(bestCharacter(qs, all([1, 2, 3, 4]), [yiqing, jingcheng, fei])?.id, 'jingcheng')
  // 都全對：得分率一樣，選題數多的
  assert.equal(bestCharacter(qs, all([1, 2, 3, 4, 5]), [jingcheng, yiqing, fei])?.id, 'yiqing')
  // 沒有任何角色負責這份考卷的學科
  assert.equal(bestCharacter(qs, {}, [fei]), undefined)
})

test('隨機組卷：照最新一份考卷的學科題數，不受舊考卷分科不同影響', () => {
  const papers = [
    { id: '105020_1', paper: '醫學(一)', subject_runs: [[1, 60, 'anatomy'], [61, 100, 'microbiology']] as [number, number, string][] },
    { id: '115090_1', paper: '醫學(一)', subject_runs: [[1, 31, 'anatomy'], [32, 98, 'physiology'], [99, 100, 'anatomy']] as [number, number, string][] },
    { id: '115090_2', paper: '醫學(二)', subject_runs: [[1, 100, 'pathology']] as [number, number, string][] },
  ]
  assert.deepEqual(randomPlan(papers, '醫學(一)'), [['anatomy', 33], ['physiology', 67]])
  assert.deepEqual(randomPlan(papers, '醫學(三)'), [])
  assert.equal(randomLabel('random_2'), '隨機組卷 醫學(二)')
})

test('隨機組卷：沒寫過的優先；不能出題的、送分題不出，用多抽的補上', () => {
  const papers = [{ id: '115090_1', subject_runs: [[1, 20, 'anatomy']] as [number, number, string][] }]
  const answered = new Set(Array.from({ length: 8 }, (_, i) => `115090_1_${String(i + 1).padStart(3, '0')}`))
  const [drawn] = drawRandom(papers, [['anatomy', 5]], answered)
  assert.equal(drawn.ids.length, 13)
  assert.ok(drawn.ids.slice(0, 12).every((id) => !answered.has(id)), '12 題沒寫過的要排在前面')
  const bad = new Set(drawn.ids.slice(0, 3))
  const all = new Map(
    drawn.ids.map((id, i) => [id, q(Number(id.slice(-3)), 'anatomy', ['A'], bad.has(id) ? (i === 0 ? { valid: false } : { free_point: true }) : {})]),
  )
  assert.deepEqual(fillRandom([drawn], all), drawn.ids.slice(3, 8))
})

test('隨機組卷不算「第一次模擬考」，不列入排行榜', () => {
  const r: MockRecord = {
    id: 'r1', paper_id: 'random_1', started_at: '2026-12-23T01:00:00.000Z', submitted_at: '2026-12-23T02:00:00.000Z', picks: {}, synced: false,
    questions: ['115090_1_001'],
  }
  assert.equal(firstAttempts([r]).size, 0)
})
