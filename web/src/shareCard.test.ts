// 成績分享圖的內容。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { AnswerRecord } from './answers.ts'
import type { Ability } from './abilities.ts'
import { currentStreak, mockCard, studyCard } from './shareCard.ts'

const now = new Date(2026, 11, 23, 9, 0)
/** 往前 days 天寫了 n 題 */
const wrote = (days: number, n: number) =>
  Array.from({ length: n }, (_, i) => ({
    id: `${days}-${i}`, question_id: '115090_1_001', picked: 'A', correct: true, synced: true,
    answered_at: new Date(2026, 11, 23 - days, 8, i).toISOString(),
  })) as AnswerRecord[]
const ability = (subject: string, rate: number | null): Ability => ({ subject, answered: 20, covered: 15, total: 100, rate, change: null })

test('模擬考：分數、用時、各科得分率', () => {
  const record = { id: 'm', paper_id: '115090_1', started_at: '2026-12-23T01:00:00.000Z', submitted_at: '2026-12-23T02:30:00.000Z', picks: {}, synced: true }
  const card = mockCard('115 年第 2 次 醫學(一)', record, { score: 72, total: 100, answered: 98, bySubject: new Map([['anatomy', { total: 31, correct: 20 }]]) }, { anatomy: '解剖學' })
  assert.deepEqual([card.big, card.unit], ['72', '/ 100 分'])
  assert.deepEqual(card.lines, ['用時 1:30:00', '達到 60 分'])
  assert.deepEqual(card.bars, [{ label: '解剖學', value: 65 }])
})

test('連續天數：今天還沒寫滿就算到昨天，昨天也沒有才是 0', () => {
  assert.equal(currentStreak([...wrote(0, 3), ...wrote(1, 10), ...wrote(2, 10)], now), 2)
  assert.equal(currentStreak([...wrote(0, 10), ...wrote(1, 10)], now), 2)
  assert.equal(currentStreak(wrote(2, 10), now), 0)
})

test('讀書紀錄：連續兩天以上顯示連續天數，否則顯示累積題數；沒有能力值就不能分享', () => {
  const list = [ability('anatomy', 70), ability('histology', null)]
  const names = { anatomy: '解剖學', histology: '組織學' }
  const card = studyCard([...wrote(0, 10), ...wrote(1, 10)], list, names, '距離考試約 205 天', now)!
  assert.deepEqual([card.big, card.unit], ['2', '天連續作答'])
  assert.deepEqual(card.lines, ['累積作答 20 題', '題庫寫過 30 / 200 題', '距離考試約 205 天'])
  assert.deepEqual(card.bars, [{ label: '解剖學', value: 70 }], '沒有能力值的學科不畫')
  assert.deepEqual(studyCard(wrote(0, 5), list, names, null, now)!.big, '5')
  assert.equal(studyCard(wrote(0, 5), [ability('anatomy', null)], names, null, now), null)
})
