// 開始一回合前要載入的東西。純函式（抽題、算成績）在 run.ts，這裡是會連網路的部分
import { loadPaper, loadQuestions } from './bank'
import { paperQueue, withOrders, type Order, type Run } from './run'
import type { Index, Question } from './types'

export interface ReadyRun {
  run: Run
  questions: Map<string, Question>
}

/** 載入這回合的題目：拿掉不能作答的（例如選項是圖），決定選項順序 */
export async function prepareRun(index: Index, run: Run): Promise<ReadyRun> {
  const questions = await loadQuestions(index, run.queue)
  return { questions, run: withOrders({ ...run, queue: run.queue.filter((id) => questions.get(id)?.valid) }, questions) }
}

/** 依考卷刷題的回合 */
export async function paperRun(index: Index, paperId: string, subject = 'all', order: Order = 'seq'): Promise<Run> {
  const file = await loadPaper(index, paperId)
  return { kind: 'paper', paperId, subject, order, queue: paperQueue(file.questions, subject, order), pos: 0, picks: {} }
}
