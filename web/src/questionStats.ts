// 全站各題正確率：每個人第一次作答的結果，資料庫用 trigger 累計（supabase/migrations/20261223000000_question_stats.sql）。
// 至少 5 個人寫過的題目才讀得到。這是附加資訊：離線、讀取失敗、資料表還沒建立時就不顯示，不影響作答。
import { paperOf } from './bank'
import { anonRequest } from './rest'

export interface QuestionStat {
  answered: number // 寫過的人數
  correct: number // 第一次就答對的人數
}

const papers = new Map<string, Promise<Map<string, QuestionStat>>>()

async function fetchStats(paperId: string) {
  // like 的 * 和 SQL 的 % 一樣（PostgREST 的寫法，網址裡不用編碼）
  const rows = await anonRequest<(QuestionStat & { question_id: string })[]>(
    `question_stats?select=question_id,answered,correct&question_id=like.${paperId}_*`,
  )
  return new Map((rows ?? []).map((r) => [r.question_id, r]))
}

/** 一次拿整份考卷的，同一份考卷在這次瀏覽只問一次（失敗的下一題再問）。沒有資料回傳 null */
export async function loadStat(questionId: string): Promise<QuestionStat | null> {
  if (!navigator.onLine) return null // 不記成失敗，連上網路後再問
  const paperId = paperOf(questionId)
  let p = papers.get(paperId)
  if (!p) {
    p = fetchStats(paperId).catch(() => {
      papers.delete(paperId)
      return new Map()
    })
    papers.set(paperId, p)
  }
  return (await p).get(questionId) ?? null
}
