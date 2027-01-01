// 考試倒數與每日目標（docs/design.md「遊戲設計」的考試倒數與每日目標）。
// 只存在這台裝置（設定），今天寫了幾題由作答紀錄推算。前半段不依賴瀏覽器環境，方便測試。

export interface Goal {
  examDate: string | null // 考試日期 YYYY-MM-DD
  daily: number | null // 每天要寫幾題
}

export const DAILY_MIN = 5
export const DAILY_MAX = 500
export const DAILY_CHOICES = [20, 50, 100]

// 設定畫面的快捷按鈕（過了就不顯示）。電腦化測驗分梯次，每個人的日子可能不同，選了還可以改。
// 12/23 Roger：以七月的國考為主；12/31 公開到 Dcard 前加上一月這一梯，考選部公告是 1/16–18 分梯次舉行。
// 116 年第二次的日期還沒公告，先照 115 年第二次（7/17–19，週五到週日）估同一個週末；公告後改成正式日期並拿掉 estimated
export const EXAMS: { label: string; date: string; estimated?: boolean; note: string }[] = [
  { label: '116 年第一次（一月）', date: '2027-01-16', note: '1/16–18 分梯次舉行，記得改成准考證上的日期' },
  { label: '116 年第二次（七月）', date: '2027-07-16', estimated: true, note: '日期還沒公告，先照去年的週末估，公告後記得改成你的日期' },
]

/** 這個日期是預估的（倒數前面加「約」） */
export const isEstimated = (date: string | null) => EXAMS.some((e) => e.estimated && e.date === date)

const utc = (date: string) => {
  const [y, m, d] = date.split('-').map(Number)
  return Date.UTC(y, m - 1, d)
}

/** 離考試還有幾天；當天是 0，考完是負的，沒設定是 null */
export function daysLeft(goal: Goal, today: string): number | null {
  return goal.examDate ? Math.round((utc(goal.examDate) - utc(today)) / 86_400_000) : null
}

/** 考前要把還沒寫過的題目寫完，每天幾題。今天也算一天；考試當天不算 */
export function pace(unseen: number, days: number): number | null {
  return days > 0 && unseen > 0 ? Math.ceil(unseen / days) : null
}

/** 存起來的內容可能是舊版或被改過的：不合格的欄位當成沒設定 */
export function parseGoal(raw: string | null): Goal {
  try {
    const g = JSON.parse(raw ?? 'null') as Partial<Goal> | null
    const examDate = typeof g?.examDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(g.examDate) && !Number.isNaN(utc(g.examDate)) ? g.examDate : null
    return { examDate, daily: clampDaily(g?.daily) }
  } catch {
    return { examDate: null, daily: null }
  }
}

export function clampDaily(n: unknown): number | null {
  if (typeof n !== 'number' || !Number.isFinite(n) || n <= 0) return null
  return Math.min(DAILY_MAX, Math.max(DAILY_MIN, Math.round(n)))
}

/** 畫面上那一行要顯示的兩段：倒數、今天的進度。沒設定的部分不顯示倒數、只講今天寫了幾題 */
export function goalLines(goal: Goal, today: string, answeredToday: number): { exam: string | null; daily: string } {
  const days = daysLeft(goal, today)
  const exam =
    days === null ? null
    : days > 0 ? `距離考試${isEstimated(goal.examDate) ? '約' : ''} ${days} 天`
    : days === 0 ? '今天考試，加油！'
    : '考試日期已經過了'
  const daily = goal.daily === null ? `今天已作答 ${answeredToday} 題` : `今天 ${answeredToday} / ${goal.daily} 題${answeredToday >= goal.daily ? '，達成' : ''}`
  return { exam, daily }
}

// ---------- 儲存 ----------

const KEY = 'nmle.goal.v1'

export function loadGoal(): Goal {
  try {
    return parseGoal(localStorage.getItem(KEY))
  } catch {
    return parseGoal(null)
  }
}

export function saveGoal(goal: Goal) {
  try {
    localStorage.setItem(KEY, JSON.stringify(goal)) // NOSONAR 存的是自己裝置上的設定，讀的時候 parseGoal 會檢查
  } catch {
    // 存不了就只在這次瀏覽有效
  }
}
