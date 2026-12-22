// 常考排行的計算。真正的資料由 questionBank.test.ts 核對。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Index, Question } from './types.ts'
import { buildExpansions, expandTerms, parseQuery, searchBank } from './search.ts'
import { buildTopics, conceptQuery, perExam } from './topics.ts'

const q = (id: string, stem: string, extra: Partial<Question> = {}) =>
  ({ id, number: Number(id.slice(-3)), subject: 'pharmacology', stem, options: ['a', 'b', 'c', 'd'], answers: ['A'], valid: true, ...extra }) as Question

const index = {
  subjects: { pharmacology: '藥理學' },
  papers: [
    { id: '110020_2', year: 110, session: 1, paper: '醫學(二)', file: '', count: 2 },
    { id: '115020_2', year: 115, session: 1, paper: '醫學(二)', file: '', count: 2 },
  ],
} as Index
const questions = [
  q('110020_2_001', 'carboxylase 的功能'),
  q('110020_2_002', 'losartan 的作用'),
  q('115020_2_001', 'valsartan 的副作用'),
  q('115020_2_002', 'losartan（沒出題）', { valid: false }),
]
const subtopics = {
  model: 'test',
  subjects: { pharmacology: [{ id: 'cardio', name: '心血管藥物' }, { id: 'other', name: '其他' }] },
  papers: { '110020_2': ['other', 'cardio'], '115020_2': ['cardio', 'cardio'] },
}
const concepts = [{ name: 'ARB', aliases: ['angiotensin receptor blocker', '血管張力素受體阻斷劑'], members: ['losartan', 'valsartan'] }]
const expansions = buildExpansions(concepts, [])

test('次主題：只算可出題的題目，近三年另外算，題數多的在前', () => {
  const t = buildTopics(index, questions, subtopics, concepts, expansions)
  assert.deepEqual([t.years, t.sessions, t.recentSessions], [[110, 115], 2, 1])
  assert.deepEqual(t.subtopics.map((s) => [s.id, s.total, s.recent]), [['cardio', 2, 1], ['other', 1, 0]])
})

test('縮寫的分類改用全名搜尋：ARB 不會算到 carboxylase，題數和點進題庫看到的一樣', () => {
  assert.equal(conceptQuery(concepts[0]), '血管張力素受體阻斷劑')
  const [arb] = buildTopics(index, questions, subtopics, concepts, expansions).concepts
  assert.deepEqual([arb.total, arb.recent], [2, 1])
  const hits = searchBank(questions, { scope: 'all', subject: 'all', groups: expandTerms(parseQuery(arb.query), expansions) })
  assert.equal(hits.length, arb.total)
})

test('趨勢：差 20% 以上而且差半題以上才標', () => {
  const data = { sessions: 20, recentSessions: 5 }
  assert.deepEqual(perExam({ total: 100, recent: 35 }, data), { all: 5, recent: 7, trend: 'up' })
  assert.equal(perExam({ total: 100, recent: 15 }, data).trend, 'down')
  assert.equal(perExam({ total: 100, recent: 27 }, data).trend, null)
  assert.equal(perExam({ total: 4, recent: 2 }, data).trend, null) // 0.2 → 0.4 題，題數太少
})
