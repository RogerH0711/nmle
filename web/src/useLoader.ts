import { useCallback, useRef, useState } from 'react'
import { tell } from './ConfirmDialog'
import { reportError } from './errorReport'
import { loadErrorReason } from './LoadError'

/**
 * 按了之後要載入題目的動作（換考卷、和學姊讀書、模擬考……）共用的流程。慢網路要等好幾秒，也可能失敗：
 * - loading：還在等，畫面顯示「題目載入中」
 * - 失敗：跳通知說明原因，留在原本的畫面
 * - 等的時候又按了別的：最後按的算數，先按的就算比較晚載入完也不會蓋掉
 * load 回傳載入的結果；失敗或不算數時是 null。
 */
export function useLoader() {
  const [loading, setLoading] = useState(false)
  const latest = useRef(0)

  const load = useCallback(async <T>(what: string, work: () => Promise<T>): Promise<T | null> => {
    const turn = ++latest.current
    setLoading(true)
    try {
      const result = await work()
      return turn === latest.current ? result : null
    } catch (e) {
      reportError('load', e) // 連不上網路的不會送
      if (turn === latest.current) void tell(`${what}載入失敗`, loadErrorReason())
      return null
    } finally {
      if (turn === latest.current) setLoading(false)
    }
  }, [])

  return { loading, load }
}
