// 考試倒數與每日目標的規則。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { clampDaily, DAILY_MAX, DAILY_MIN, daysLeft, EXAMS, goalLines, isEstimated, pace, parseGoal } from './goal.ts'

test('倒數：當天是 0，考完是負的，跨年照算，沒設定是 null', () => {
  const goal = { examDate: '2027-01-16', daily: null }
  assert.equal(daysLeft(goal, '2026-12-23'), 24)
  assert.equal(daysLeft(goal, '2027-01-16'), 0)
  assert.equal(daysLeft(goal, '2027-01-17'), -1)
  assert.equal(daysLeft({ examDate: null, daily: 30 }, '2026-12-23'), null)
})

test('每天幾題可以寫完：無條件進位；考試當天、考完、都寫過就不給數字', () => {
  assert.equal(pace(100, 24), 5)
  assert.equal(pace(0, 24), null)
  assert.equal(pace(100, 0), null)
  assert.equal(pace(100, -3), null)
})

test('畫面上的字：沒設定只講今天幾題；預估的日期加「約」；達成、考完都有說明', () => {
  assert.deepEqual(goalLines({ examDate: null, daily: null }, '2026-12-23', 12), { exam: null, daily: '今天已作答 12 題' })
  assert.deepEqual(goalLines({ examDate: '2027-07-17', daily: 30 }, '2027-07-07', 12), { exam: '距離考試 10 天', daily: '今天 12 / 30 題' })
  assert.equal(goalLines({ examDate: EXAMS[0].date, daily: 30 }, '2026-12-23', 30).daily, '今天 30 / 30 題，達成')
  assert.match(goalLines({ examDate: EXAMS[0].date, daily: null }, '2026-12-23', 0).exam!, EXAMS[0].estimated ? /考試約 \d+ 天/ : /考試 \d+ 天/)
  assert.equal(goalLines({ examDate: '2027-07-17', daily: null }, '2027-07-17', 0).exam, '今天考試，加油！')
  assert.equal(goalLines({ examDate: '2027-07-17', daily: null }, '2027-07-18', 0).exam, '考試日期已經過了')
})

test('讀設定：壞掉或不合格的欄位當成沒設定，題數限制在範圍內', () => {
  assert.deepEqual(parseGoal(null), { examDate: null, daily: null })
  assert.deepEqual(parseGoal('{壞掉'), { examDate: null, daily: null })
  assert.deepEqual(parseGoal('{"examDate":"明年","daily":"30"}'), { examDate: null, daily: null })
  assert.deepEqual(parseGoal('{"examDate":"2027-01-16","daily":30}'), { examDate: '2027-01-16', daily: 30 })
  assert.equal(clampDaily(1), DAILY_MIN)
  assert.equal(clampDaily(99999), DAILY_MAX)
  assert.equal(clampDaily(0), null)
})

test('快捷按鈕的考試日期格式正確；預估的日期認得出來', () => {
  for (const e of EXAMS) {
    assert.equal(parseGoal(JSON.stringify({ examDate: e.date })).examDate, e.date)
    assert.equal(isEstimated(e.date), !!e.estimated)
  }
  assert.equal(isEstimated(null), false)
  assert.deepEqual(EXAMS.map((e) => e.date), EXAMS.map((e) => e.date).sort()) // 近的排前面
})
