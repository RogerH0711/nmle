// 手機版捲動
// 手機畫面短，題目上方又有標題、錯題複習、角色卡，作答後的回饋和「下一題」常常在畫面外。
// 作答後把它們捲進畫面；換題時捲回題目開頭；開始新的一回合時捲到題目。
import { useCallback, useEffect, useRef } from 'react'
import type { Run } from './run'

export function useRunScroll(run: Run | null) {
  const playRef = useRef<HTMLDivElement>(null)
  const navRef = useRef<HTMLElement>(null)
  const revealRef = useRef(false) // 剛作答，等回饋畫出來再捲動
  const queue = run?.queue
  const pos = run?.pos
  const seenQueue = useRef<string[] | undefined>(undefined)

  useEffect(() => {
    if (!revealRef.current) return
    revealRef.current = false
    navRef.current?.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  })

  useEffect(() => {
    const el = playRef.current
    if (!el || !queue) return
    const first = seenQueue.current === undefined // 剛打開網頁、恢復上次的回合：不要自己捲動
    const fresh = seenQueue.current !== queue // 開始了新的一回合
    seenQueue.current = queue
    if (first) return
    const top = el.getBoundingClientRect().top
    // 換題時題目開頭在畫面上方看不到，或新回合的題目在畫面下半部，才捲動
    if (top < 0 || (fresh && top > window.innerHeight * 0.4)) {
      window.scrollTo({ top: window.scrollY + top - 8 })
    }
  }, [queue, pos])

  /** 剛作答：回饋畫出來後把「下一題」捲進畫面 */
  const revealNext = useCallback(() => {
    revealRef.current = true
  }, [])
  return { playRef, navRef, revealNext }
}
