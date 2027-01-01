// 使用統計記的「今天最遠走到哪一步」（usage.ts）：沒寫題目就走的人停在哪裡，知道了才決定開頭要不要改（1/1 Roger）。
// 只有一個數字，不記按了什麼、看了哪一題。
// 資料庫是同一組數字（migration 20270101160000_usage_step.sql、supabase/README.md 的查詢），改的時候一起改。
export const STEP = { title: 1, guide: 2, player: 3, map: 4, story: 5, bank: 6, question: 7 } as const

/** 現在打開了哪些畫面。會疊在一起，例如第一次來時，說明和選稱呼底下都已經是地圖 */
export interface Screens {
  title: boolean // 封面
  ready: boolean // 題庫載入好了；在這之前只有「載入中」或載入失敗
  mock: boolean // 模擬考作答中
  story: boolean
  guide: boolean
  bank: boolean
  map: boolean
  named: boolean // 選過稱呼了；還沒選的話，地圖上會蓋著「選擇稱呼」
  question: boolean // 刷題的畫面，而且有題目
}

/** 看得到的是最上面那一層。0 是不算一步的畫面：載入中、排行榜、結算 */
export function stepOf(s: Screens): number {
  if (s.title) return STEP.title
  if (!s.ready) return 0
  if (s.mock) return STEP.question
  if (s.story) return STEP.story
  if (s.guide) return STEP.guide
  if (s.bank) return STEP.bank
  if (s.map) return s.named ? STEP.map : STEP.player
  return s.question ? STEP.question : 0
}
