// 成績分享圖的內容（畫圖在 ShareDialog.tsx）。不依賴瀏覽器環境，方便測試。
// 兩種：一次模擬考的成績、目前的讀書紀錄。圖上不放暱稱，傳出去不會洩漏是誰。
import type { AnswerRecord } from './answers'
import { formatClock, PASS_SCORE, type MockRecord, type MockScore } from './mock.ts'
import { localDate } from './review.ts'
import { streakDays } from './messages.ts'
import type { Ability } from './abilities.ts'

export interface ShareCard {
  title: string
  big: string // 最大的那個數字
  unit: string
  lines: string[]
  barsTitle: string
  bars: { label: string; value: number }[] // value 是百分比 0–100
  date: string // YYYY-MM-DD
}

export function mockCard(label: string, record: MockRecord, score: MockScore, subjects: Record<string, string>): ShareCard {
  const ms = new Date(record.submitted_at).getTime() - new Date(record.started_at).getTime()
  return {
    title: `模擬考 ${label}`,
    big: String(score.score),
    unit: `/ ${score.total} 分`,
    lines: [`用時 ${formatClock(ms)}`, ...(score.score >= PASS_SCORE ? [`達到 ${PASS_SCORE} 分`] : [])],
    barsTitle: '各科得分率',
    bars: [...score.bySubject].map(([s, r]) => ({ label: subjects[s] ?? '未分類', value: Math.round((r.correct / r.total) * 100) })),
    date: localDate(new Date(record.submitted_at)),
  }
}

/** 到今天為止連續幾天。今天還沒寫滿的話算到昨天，不要早上打開就變成 0 */
export function currentStreak(records: Pick<AnswerRecord, 'answered_at'>[], now = new Date()) {
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)
  return Math.max(streakDays(records, localDate(now)), streakDays(records, localDate(yesterday)))
}

/** abilities：有能力值的學科才畫；一科都沒有就回傳 null，不給分享 */
export function studyCard(
  records: AnswerRecord[],
  abilities: Ability[],
  subjects: Record<string, string>,
  exam: string | null, // 考試倒數那句（goal.ts 的 goalLines），沒設定或考完是 null
  now = new Date(),
): ShareCard | null {
  const rated = abilities.filter((a) => a.rate !== null)
  if (!rated.length) return null
  const streak = currentStreak(records, now)
  const covered = abilities.reduce((n, a) => n + a.covered, 0)
  const total = abilities.reduce((n, a) => n + a.total, 0)
  const answered = `累積作答 ${records.length.toLocaleString('en-US')} 題`
  const progress = `題庫寫過 ${covered.toLocaleString('en-US')} / ${total.toLocaleString('en-US')} 題`
  return {
    title: '我的讀書紀錄',
    ...(streak >= 2 ? { big: String(streak), unit: '天連續作答' } : { big: records.length.toLocaleString('en-US'), unit: '題作答' }),
    lines: [...(streak >= 2 ? [answered] : []), progress, ...(exam ? [exam] : [])],
    barsTitle: '各科能力值（最近的正確率）',
    bars: rated.map((a) => ({ label: subjects[a.subject] ?? a.subject, value: a.rate! })),
    date: localDate(now),
  }
}
