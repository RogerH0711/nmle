import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { STEP, stepOf, type Screens } from './usageStep.ts'

const NONE: Screens = { title: false, ready: true, mock: false, story: false, guide: false, bank: false, map: false, named: false, question: false }
const step = (open: Partial<Screens>) => stepOf({ ...NONE, ...open })

test('第一次來：底下的地圖、題目已經準備好，算的是看得到的那一層', () => {
  assert.equal(step({ title: true, ready: false }), STEP.title)
  assert.equal(step({ title: true, guide: true, map: true }), STEP.title)
  assert.equal(step({ guide: true, map: true }), STEP.guide)
  assert.equal(step({ map: true }), STEP.player)
  assert.equal(step({ map: true, named: true }), STEP.map)
  assert.equal(step({ story: true, map: true, named: true }), STEP.story)
  assert.equal(step({ named: true, question: true }), STEP.question)
})

test('直接刷題、關掉角色模式、模擬考都是看到題目；題庫另外算', () => {
  assert.equal(step({ question: true }), STEP.question)
  assert.equal(step({ guide: true, question: true }), STEP.guide)
  assert.equal(step({ mock: true }), STEP.question)
  assert.equal(step({ bank: true }), STEP.bank)
})

test('載入中、載入失敗、排行榜、結算都不算一步', () => {
  assert.equal(step({ ready: false, map: true, question: true }), 0)
  assert.equal(step({}), 0)
})

test('和資料庫是同一組數字', () => {
  const migration = readFileSync(new URL('../../supabase/migrations/20270101160000_usage_step.sql', import.meta.url), 'utf-8')
  assert.match(migration, /1 封面、2 說明、3 選稱呼、4 地圖、5 劇情、6 題庫、7 看到題目/)
  assert.deepEqual(Object.entries(STEP), [['title', 1], ['guide', 2], ['player', 3], ['map', 4], ['story', 5], ['bank', 6], ['question', 7]])
})
