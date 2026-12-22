import type { AnswerRecord } from './answers'

// 錯題複習（Leitner box），完全由作答紀錄推算：
// - 答錯：放回第 1 格，隔 INTERVALS[0] 天後到期。
// - 到期當天（或之後）答對：往後移一格，間隔拉長；最後一格再答對就「攻略完成」。
// - 還沒到期就答對不算數；任何時候答錯都回到第 1 格（攻略完成的也一樣）。
export const INTERVALS = [1, 3, 7, 14] // 天

export interface ReviewState {
  box: number // 0 起算
  due: string // YYYY-MM-DD（本地日期）
  done: boolean
}

export function localDate(d: Date = new Date()) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

type Timed = Pick<AnswerRecord, 'answered_at'>

// 每次作答都會從全部紀錄重算好感度、錯題複習、書籤，解析日期是其中最慢的部分。
// 紀錄只增不改，所以每筆的時間和本地日期只算一次，跟著紀錄物件記住（物件不用了，記住的也會一起釋放）。
const whenCache = new WeakMap<Timed, { time: number; day: string }>()

function when(r: Timed) {
  let w = whenCache.get(r)
  if (!w) {
    const d = new Date(r.answered_at)
    w = { time: d.getTime(), day: localDate(d) }
    whenCache.set(r, w)
  }
  return w
}

/** 作答時間（毫秒） */
export const timeOf = (r: Timed) => when(r).time
/** 作答那天的本地日期 YYYY-MM-DD */
export const dayOf = (r: Timed) => when(r).day

/** 依作答時間由舊到新。紀錄平常就是照時間存的，已經排好就直接回傳原本的陣列，呼叫的人不要改它 */
export function byTime<T extends Timed>(records: T[]): T[] {
  for (let i = 1; i < records.length; i++) {
    if (timeOf(records[i - 1]) > timeOf(records[i])) return [...records].sort((a, b) => timeOf(a) - timeOf(b))
  }
  return records
}

function addDays(date: string, days: number) {
  const [y, m, d] = date.split('-').map(Number)
  return localDate(new Date(y, m - 1, d + days))
}

// onPass：到期後按時答對（往後移一格或攻略完成）時呼叫，好感度用來算複習完成次數
function walk(records: AnswerRecord[], onPass?: (r: AnswerRecord) => void): Map<string, ReviewState> {
  const states = new Map<string, ReviewState>()
  for (const r of byTime(records)) {
    const day = dayOf(r)
    const s = states.get(r.question_id)
    if (!r.correct) {
      states.set(r.question_id, { box: 0, due: addDays(day, INTERVALS[0]), done: false })
    } else if (s && !s.done && day >= s.due) {
      if (s.box === INTERVALS.length - 1) states.set(r.question_id, { ...s, done: true })
      else states.set(r.question_id, { box: s.box + 1, due: addDays(day, INTERVALS[s.box + 1]), done: false })
      onPass?.(r)
    }
  }
  return states
}

export function reviewStates(records: AnswerRecord[]): Map<string, ReviewState> {
  return walk(records)
}

/** 依時間順序列出每一次「到期後按時答對」的作答紀錄 */
export function reviewPasses(records: AnswerRecord[]): AnswerRecord[] {
  const passes: AnswerRecord[] = []
  walk(records, (r) => passes.push(r))
  return passes
}

export function reviewSummary(states: Map<string, ReviewState>, today = localDate()) {
  const due: string[] = []
  let waiting = 0
  let done = 0
  for (const [id, s] of states) {
    if (s.done) done++
    else if (s.due <= today) due.push(id)
    else waiting++
  }
  // 拖最久的先複習
  due.sort((a, b) => states.get(a)!.due.localeCompare(states.get(b)!.due))
  return { due, waiting, done }
}
