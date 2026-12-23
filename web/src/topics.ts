// 常考排行：哪些次主題、哪些藥物與病原分類最常考（docs/design.md「題庫瀏覽與搜尋」的常考排行）。
// 結果由 scripts/topics.ts 算好存成 data/topics.json（在瀏覽器裡現算要掃全部題目，手機上會卡好幾秒），
// questionBank.test.ts 會重算一次核對，題庫或分類改了忘記重跑，測試就會失敗。
// 題數和題庫畫面用同一套篩選，點進去看到的題數會一致。這個檔案不依賴瀏覽器環境。
import type { Index, Question } from './types.ts'
import { expandTerms, fold, isShortTerm, parseQuery, searchBank, type Concept, type Expansions } from './search.ts'
import { subtopicOf, type SubtopicData } from './subtopics.ts'

export const RECENT_YEARS = 3

export interface TopicCount {
  total: number // 全部年度共幾題
  recent: number // 近 RECENT_YEARS 年共幾題
}

export interface TopicsData {
  years: [number, number] // 最早、最近的年度
  sessions: number // 全部年度共幾次考試
  recentSessions: number
  subtopics: ({ subject: string; id: string; name: string } & TopicCount)[] // 題數多的在前
  concepts: ({ name: string; query: string } & TopicCount)[] // query：帶到題庫搜尋框的字
}

const paperOf = (questionId: string) => questionId.slice(0, questionId.lastIndexOf('_'))

/** 搜尋這個概念要打的字。縮寫（ARB）不好認，改用比較長的別名 */
export function conceptQuery(c: Concept) {
  const names = [c.name, ...(c.aliases ?? [])].filter((n) => !/\s/.test(n)) // 有空格的會被拆成好幾個關鍵字
  if (!isShortTerm(fold(c.name))) return c.name
  return names.find((n) => /\p{Script=Han}/u.test(n)) ?? names.find((n) => !isShortTerm(fold(n))) ?? c.name
}

export function buildTopics(index: Index, questions: Question[], subtopics: SubtopicData, concepts: Concept[], expansions: Expansions): TopicsData {
  const years = index.papers.map((p) => p.year)
  const last = Math.max(...years)
  const recentPapers = new Set(index.papers.filter((p) => p.year > last - RECENT_YEARS).map((p) => p.id))
  const sessionsOf = (papers: { id: string }[]) => new Set(papers.map((p) => p.id.split('_')[0])).size
  const count = (qs: Question[]): TopicCount => ({ total: qs.length, recent: qs.filter((q) => recentPapers.has(paperOf(q.id))).length })
  const most = (a: TopicCount, b: TopicCount) => b.total - a.total || b.recent - a.recent

  const bySubtopic = new Map<string, Question[]>()
  for (const q of questions) {
    const key = `${q.subject}/${subtopicOf(subtopics, q.id)}`
    if (q.valid) bySubtopic.set(key, [...(bySubtopic.get(key) ?? []), q])
  }
  return {
    years: [Math.min(...years), last],
    sessions: sessionsOf(index.papers),
    recentSessions: sessionsOf(index.papers.filter((p) => recentPapers.has(p.id))),
    subtopics: Object.entries(subtopics.subjects)
      .flatMap(([subject, list]) => list.map((s) => ({ subject, id: s.id, name: s.name, ...count(bySubtopic.get(`${subject}/${s.id}`) ?? []) })))
      .sort(most),
    concepts: concepts
      .map((c) => {
        const query = conceptQuery(c)
        const groups = expandTerms(parseQuery(query), expansions)
        return { name: c.name, query, ...count(searchBank(questions, { scope: 'all', subject: 'all', groups, abbreviations: expansions.abbreviations }).map((h) => h.q)) }
      })
      .sort(most),
  }
}

/** 平均每次考試幾題；近三年和全部年度差 20% 以上（而且差半題以上）才標趨勢，題數少的上下跳不算 */
export function perExam(t: TopicCount, data: Pick<TopicsData, 'sessions' | 'recentSessions'>) {
  const all = t.total / data.sessions
  const recent = t.recent / data.recentSessions
  const trend: 'up' | 'down' | null = Math.abs(recent - all) < 0.5 || Math.abs(recent - all) < all * 0.2 ? null : recent > all ? 'up' : 'down'
  return { all, recent, trend }
}
