// 漫畫版「怎麼玩」：示範題要和考卷一致、地圖位置要和 map.json 一致、字型裡不能漏字
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { COMIC, PINS, SAMPLE } from './comicText.ts'
import { SHORT_SUBJECTS } from './subjectNames.ts'
import { STAGE_NAMES } from './affection.ts'
import type { ExamFile, Index } from './types.ts'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf-8')
const json = <T>(path: string) => JSON.parse(read(`../../data/${path}`)) as T
const characters = json<{ characters: { name: string; subjects: string[]; location: string }[] }>('characters.json').characters

test('示範題是真的考古題：題目、選項、正解、出處都和題庫一樣', () => {
  const paper = SAMPLE.id.slice(0, -4)
  const question = json<ExamFile>(`questions/${paper}.json`).questions.find((q) => q.id === SAMPLE.id)
  assert.ok(question, '題庫裡沒有這一題')
  assert.equal(question.stem, SAMPLE.stem)
  assert.deepEqual(question.options, SAMPLE.options)
  assert.deepEqual(question.answers, ['ABCD'[SAMPLE.answer]])
  assert.notEqual(SAMPLE.picked, SAMPLE.answer)
  const info = json<Index>('index.json').papers.find((p) => p.id === paper)!
  assert.equal(SAMPLE.source, `${info.year} 年第${'一二'[info.session! - 1]}次 ${info.paper} 第 ${question.number} 題`)
})

test('學姊標在地圖上的位置和 map.json 的直式地圖一樣', () => {
  const { spots } = json<{ tall: { spots: Record<string, number[]> } }>('map.json').tall
  for (const c of characters) assert.deepEqual(PINS[c.location], spots[c.location], c.name)
})

test('漫畫用的圖都在（art/comic_art.py 產生）', () => {
  // open 是第一格的五個人；其他是第二到第五格說話的人
  for (const name of ['open', 'open-wide', 'jingcheng', 'fei', 'ying', 'zhixun'])
    assert.ok(existsSync(new URL(`../../data/comic/${name}.webp`, import.meta.url)), `少了 ${name}.webp`)
})

test('漫畫字型有每一個用到的字（漏了就重跑 art/comic_font.py）', () => {
  const chars = new Set(read('./fonts/comic-chars.txt'))
  const text = [
    COMIC.open.note(105, 115, 4200),
    COMIC.open.say,
    COMIC.map.note(20),
    COMIC.map.say,
    COMIC.answer.note,
    COMIC.answer.say,
    COMIC.review.note,
    COMIC.review.say,
    COMIC.review.days(14),
    COMIC.close.note,
    COMIC.close.say,
    COMIC.end.say,
    COMIC.end.aside,
    ...STAGE_NAMES,
    ...Object.values(SHORT_SUBJECTS),
    ...characters.map((c) => c.name),
  ].join('')
  assert.deepEqual([...new Set(text)].filter((c) => !chars.has(c)), [])
  for (const c of characters) for (const s of c.subjects) assert.ok(SHORT_SUBJECTS[s], `${s} 沒有簡稱`)
})
