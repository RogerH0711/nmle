// 搬網域的公告要不要顯示、顯示哪一段（MoveNotice.tsx）。日期和新網址在 site.ts 的 MOVE。不依賴瀏覽器環境，方便測試。
//
// 切換網域後 GitHub 會把舊網址整個轉走，但來過的人瀏覽器裡有 service worker，會直接從快取打開舊網站，
// 不會被轉走，也更新不了（12/23 實測）。所以日期過了之後，舊網站要自己告訴他們已經搬家。

export interface Move {
  date: string // 切換的日期，例 '2027-03-01'（使用者當地時間）。當天還是顯示「會搬到」，隔天起才說「已經搬到」
  from: string // 舊網址的網域。只有從那裡打開才顯示，本機開發和測試不受影響
  url: string // 新網址，結尾要有 /
}

export type MovePhase = 'before' | 'after'

/** today 是 YYYY-MM-DD，host 是現在的網域 */
export function movePhase(move: Move | null, today: string, host: string): MovePhase | null {
  if (!move || host !== move.from) return null
  return today > move.date ? 'after' : 'before'
}

/** 2027-03-01 → 3 月 1 日 */
export const moveDate = (date: string) => `${Number(date.slice(5, 7))} 月 ${Number(date.slice(8, 10))} 日`
