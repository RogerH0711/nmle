// 排行榜剛開始、上榜的人還不多時：先不排名次，改講自己的進度（Leaderboard.tsx）。
// 剛來的人看到的是目標，不是冷清的榜單；名次要有一定的人數才有意義（1/1 Roger）。
import { STREAK_MIN_DAILY } from './messages.ts'
import { MIN_RANKED_ANSWERS, MIN_RANKED_MINUTES } from './mock.ts'
import type { MockRow, StreakRow, WeeklyRow } from './supabase'

export const WEEKLY_MIN_ANSWERS = 50 // 一週寫滿這麼多題才排名
export const MIN_BOARD = 5 // 上榜滿這麼多人才排名次

/** 自己的進度：一句話；還沒上榜、有題數可以比的時候加上進度條 */
export interface Progress {
  text: string
  bar?: { done: number; goal: number }
}

export const weeklyRanked = (rows: WeeklyRow[]) => rows.filter((r) => r.qualified).length

export function weeklyProgress(rows: WeeklyRow[]): Progress {
  const me = rows.find((r) => r.is_me)
  if (me?.qualified) return { text: `你上榜了：這週寫了 ${me.answered} 題，正確率 ${me.accuracy.toFixed(1)}%` }
  const done = me?.answered ?? 0
  return {
    text: done ? `這週寫了 ${done} 題，再寫 ${WEEKLY_MIN_ANSWERS - done} 題就上榜` : `這週寫滿 ${WEEKLY_MIN_ANSWERS} 題就上榜`,
    bar: { done, goal: WEEKLY_MIN_ANSWERS },
  }
}

/** answeredToday：這台裝置上今天的作答。資料庫要等同步後才算得到，所以寫滿了也可能還沒上榜 */
export function streakProgress(rows: StreakRow[], answeredToday: number): Progress {
  const me = rows.find((r) => r.is_me)
  const left = STREAK_MIN_DAILY - answeredToday
  const bar = { done: answeredToday, goal: STREAK_MIN_DAILY }
  if (me) return left > 0 ? { text: `你連續作答 ${me.streak} 天，今天再寫 ${left} 題就不會中斷`, bar } : { text: `你連續作答 ${me.streak} 天` }
  if (left <= 0) return { text: `今天寫滿 ${STREAK_MIN_DAILY} 題了，紀錄同步後就會上榜` }
  return { text: answeredToday ? `今天再寫 ${left} 題，就是連續第 1 天` : `今天寫滿 ${STREAK_MIN_DAILY} 題，就是連續第 1 天`, bar }
}

/** paper：選了哪一份考卷，null 是不分考卷 */
export function mockProgress(rows: MockRow[], paper: string | null, label: (id: string) => string): Progress {
  const me = rows.find((r) => r.is_me)
  const score = me && (me.total === 100 ? `${me.score} 分` : `${me.score} / ${me.total} 分`)
  if (paper) return { text: me ? `你在這份考卷拿 ${score}` : '這份考卷還沒有你的成績' }
  return {
    text: me
      ? `你最好的一份是${label(me.paper_id)}，${score}`
      : `選一份沒考過的考卷，考完模擬考就上榜（至少 ${MIN_RANKED_MINUTES} 分鐘、${MIN_RANKED_ANSWERS} 題）`,
  }
}

/** 幾個人上榜了 */
export function rankedLine(ranked: number, mine: boolean) {
  if (ranked === 0) return '還沒有人上榜，你可以是第一個。'
  return `目前${ranked === 1 && mine ? '只有你' : ` ${ranked} 人`}上榜，滿 ${MIN_BOARD} 人就會排出名次。`
}
