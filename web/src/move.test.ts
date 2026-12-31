// 搬網域的公告。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { moveDate, movePhase } from './move.ts'
import { MOVE, SITE } from './site.ts'

const move = { date: '2027-03-01', from: 'old.example', url: 'https://new.example/' }

test('切換當天還是搬家前，隔天起才說已經搬了；只在舊網址顯示', () => {
  assert.equal(movePhase(move, '2027-02-20', 'old.example'), 'before')
  assert.equal(movePhase(move, '2027-03-01', 'old.example'), 'before')
  assert.equal(movePhase(move, '2027-03-02', 'old.example'), 'after')
  for (const host of ['new.example', 'localhost:5173']) assert.equal(movePhase(move, '2027-03-02', host), null)
  assert.equal(movePhase(null, '2027-03-02', 'old.example'), null)
})

test('日期的寫法', () => {
  assert.equal(moveDate('2027-03-01'), '3 月 1 日')
  assert.equal(moveDate('2027-11-20'), '11 月 20 日')
})

test('site.ts 的 MOVE 格式正確（movePhase 用字串比日期）', () => {
  const m = MOVE as typeof move | null
  if (!m) return
  assert.match(m.date, /^\d{4}-\d{2}-\d{2}$/)
  assert.ok(m.url.startsWith('https://') && m.url.endsWith('/'))
  assert.notEqual(m.from, new URL(m.url).host)
  assert.ok(SITE.endsWith('/'))
})
