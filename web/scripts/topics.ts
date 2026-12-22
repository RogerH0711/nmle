// 產生常考排行 data/topics.json（src/topics.ts）。題庫、次主題（data/subtopics.json）或搜尋的分類（data/search/）改了就重跑。
// 執行：npm --prefix web run topics
import { readFileSync, writeFileSync } from 'node:fs'
import type { ExamFile, Index } from '../src/types.ts'
import { buildExpansions, type Concept } from '../src/search.ts'
import { buildTopics } from '../src/topics.ts'
import type { SubtopicData } from '../src/subtopics.ts'

const data = new URL('../../data/', import.meta.url)
const read = <T>(path: string): T => JSON.parse(readFileSync(new URL(path, data), 'utf-8'))

/** 從 data/ 現在的內容重算（questionBank.test.ts 也用這個核對） */
export function topicsFromData() {
  const index = read<Index>('index.json')
  const { concepts } = read<{ concepts: Concept[] }>('search/concepts.json')
  const { groups } = read<{ groups: string[][] }>('search/synonyms.json')
  const questions = index.papers.flatMap((p) => read<ExamFile>(p.file).questions)
  return buildTopics(index, questions, read<SubtopicData>('subtopics.json'), concepts, buildExpansions(concepts, groups))
}

if (import.meta.main) {
  const t = topicsFromData()
  writeFileSync(new URL('topics.json', data), JSON.stringify(t, null, 1) + '\n')
  console.log(`data/topics.json：${t.subtopics.length} 個次主題、${t.concepts.length} 個分類，${t.sessions} 次考試`)
}
