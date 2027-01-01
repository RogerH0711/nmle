import { test } from 'node:test'
import assert from 'node:assert/strict'
import { MIN_BOARD, mockProgress, rankedLine, streakProgress, weeklyProgress, weeklyRanked } from './boardRules.ts'

const week = (answered: number, is_me = false) => ({ display_name: 'x', answered, correct: answered, accuracy: 72, qualified: answered >= 50, is_me })

test('週榜的進度：沒寫、寫到一半、上榜了', () => {
  assert.deepEqual(weeklyProgress([week(80)]), { text: '這週寫滿 50 題就上榜', bar: { done: 0, goal: 50 } })
  assert.deepEqual(weeklyProgress([week(80), week(12, true)]), { text: '這週寫了 12 題，再寫 38 題就上榜', bar: { done: 12, goal: 50 } })
  assert.deepEqual(weeklyProgress([week(60, true)]), { text: '你上榜了：這週寫了 60 題，正確率 72.0%' })
})

test('週榜：還差幾題的人不算上榜', () => {
  assert.equal(weeklyRanked([week(80), week(50, true), week(49)]), 2)
})

test('連續天數的進度：今天寫滿 10 題才算一天', () => {
  const me = [{ display_name: 'x', streak: 3, is_me: true }]
  assert.deepEqual(streakProgress([], 0), { text: '今天寫滿 10 題，就是連續第 1 天', bar: { done: 0, goal: 10 } })
  assert.deepEqual(streakProgress([], 4), { text: '今天再寫 6 題，就是連續第 1 天', bar: { done: 4, goal: 10 } })
  assert.deepEqual(streakProgress([], 10), { text: '今天寫滿 10 題了，紀錄同步後就會上榜' })
  assert.deepEqual(streakProgress(me, 4), { text: '你連續作答 3 天，今天再寫 6 題就不會中斷', bar: { done: 4, goal: 10 } })
  assert.deepEqual(streakProgress(me, 12), { text: '你連續作答 3 天' })
})

test('模擬考的進度：不分考卷、選了一份考卷', () => {
  const label = (id: string) => `<${id}>`
  const me = { display_name: 'x', paper_id: '115090_1', score: 73, total: 100, seconds: 5000, papers: 1, is_me: true }
  assert.match(mockProgress([], null, label).text, /^選一份沒考過的考卷，考完模擬考就上榜（至少 10 分鐘、50 題）$/)
  assert.equal(mockProgress([me], null, label).text, '你最好的一份是<115090_1>，73 分')
  assert.equal(mockProgress([me], '115090_1', label).text, '你在這份考卷拿 73 分')
  assert.equal(mockProgress([{ ...me, total: 98 }], '115090_1', label).text, '你在這份考卷拿 73 / 98 分')
  assert.equal(mockProgress([{ ...me, is_me: false }], '115090_1', label).text, '這份考卷還沒有你的成績')
})

test('幾個人上榜那一行', () => {
  assert.equal(rankedLine(0, false), '還沒有人上榜，你可以是第一個。')
  assert.equal(rankedLine(1, true), `目前只有你上榜，滿 ${MIN_BOARD} 人就會排出名次。`)
  assert.equal(rankedLine(1, false), `目前 1 人上榜，滿 ${MIN_BOARD} 人就會排出名次。`)
  assert.equal(rankedLine(3, true), `目前 3 人上榜，滿 ${MIN_BOARD} 人就會排出名次。`)
})
