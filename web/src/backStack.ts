import { useLayoutEffect, useRef } from 'react'

// 手機的返回鍵：網站是單頁應用，原本沒有任何 history 紀錄，看劇情、開商店時按返回會直接離開網站。
// 每打開一層（對話框、劇情、排行榜等畫面）就多一筆 history；按返回時關掉最上面那層。
// 用介面關掉時（按「關閉」、Esc），把多出來的退掉，之後按返回才不會多退一層。
//
// 做法：每一筆 history 的 state 記著「停在這一筆時打開幾層」，和實際打開的層數（stack）對齊，少了就推、多了就退。
// 同一次畫面更新裡關掉一層又打開另一層（題庫按「刷這些題」、劇情清單按「重看」），層數沒變就不動 history。
// 不能先退再推：history.go() 是非同步的，算的是推之前的位置，會退得太前面，使用者下一次按返回就離開網站（12/24 修）。
//
// 其他地方要改網址時用 history.replaceState(history.state, …)，不要把 state 清成 null，不然會認不出是哪一筆。

// close 回傳 false：這一層不能用返回鍵離開（模擬考作答中），再推一筆回去
type Close = () => boolean | void

interface Entry {
  close: Close
}

const KEY = 'nmleDepth'
const depthOf = (state: unknown): number | undefined => {
  const n = (state as Record<string, unknown> | null)?.[KEY]
  return typeof n === 'number' ? n : undefined
}
const withDepth = (n: number) => ({ ...(history.state as object | null), [KEY]: n })

const stack: Entry[] = [] // 打開的層，最後一個在最上面
let depth = 0 // 目前這一筆 history 記的層數
let rewinding = false // 自己呼叫的 history.go() 還沒完成。完成時的 popstate 不是使用者按返回
let closing = false // 上一次換到別筆 history，是因為關掉了一層
let leaving = false // 正在重新整理，不要再動 history

history.replaceState(withDepth(0), '') // 打開（或重新整理）網站時的這一筆是起點

function grow() {
  if (rewinding || leaving) return // 退完再推（popstate 會再叫 sync）
  while (depth < stack.length) history.pushState(withDepth(++depth), '')
}

/** 讓 history 和打開的層數一致 */
function sync() {
  grow()
  if (rewinding || leaving || depth <= stack.length) return
  rewinding = true
  history.go(stack.length - depth) // 一次退完；Safari 連續呼叫 history.back() 只會退一次
}

window.addEventListener('popstate', (e) => {
  const to = depthOf(e.state)
  if (to === undefined) {
    // 使用者自己換了網址（貼上另一個題庫連結）：瀏覽器多一筆沒有標記的 history，不是按返回，不要關掉任何一層
    history.replaceState(withDepth(depth), '')
    closing = false
    return
  }
  depth = to
  if (rewinding) {
    rewinding = false
    closing = true
    sync() // 換過網址的話同一層有好幾筆，還沒退到就繼續退
    return
  }
  closing = to < stack.length
  while (stack.length > to) {
    const top = stack.pop()!
    if (top.close() === false) {
      stack.push(top)
      break
    }
  }
  if (depth > stack.length) setTimeout(sync) // 按了瀏覽器的「下一頁」：先讓 hashchange 決定要不要打開題庫，沒有就退回來
  else grow()
})

/**
 * 網址的 # 變了（hashchange）：使用者要去那個網址（貼上連結，或在兩個題庫網址之間上一頁、下一頁）是 true；
 * 只是關掉一層、退回比較早的那一筆是 false。
 */
export function wantsUrl(): boolean {
  if (depthOf(history.state) !== undefined) return !closing
  history.replaceState(withDepth(depth), '') // 換網址時沒有先送出 popstate 的瀏覽器
  return true
}

/**
 * 重新整理網頁。關掉對話框之後要重新整理的（匯入備份、刪除帳號）用這個，不要直接呼叫 location.reload()：
 * 關掉對話框的 history.go() 會排在後面，把重新整理取消掉，畫面就停在舊的紀錄。
 */
export function reload() {
  leaving = true
  window.location.reload()
}

/** 打開一層，回傳「用介面關掉時」要呼叫的函式 */
function push(close: Close): () => void {
  const entry = { close }
  stack.push(entry)
  grow()
  return () => {
    const i = stack.indexOf(entry)
    if (i < 0) return // 已經被返回鍵關掉了
    stack.splice(i, 1)
    queueMicrotask(sync) // 等同一次畫面更新的其他層都處理完，再看要不要退
  }
}

/** open 為 true 時佔一筆 history，使用者按返回就呼叫 onBack（通常就是關掉這一層；回傳 false 就留在這一層） */
export function useBack(open: boolean, onBack: Close) {
  const ref = useRef(onBack)
  ref.current = onBack
  // 用 useLayoutEffect：畫面出現的同時就推好 history。useEffect 會晚一點點，那段空檔按返回會直接離開網站
  useLayoutEffect(() => {
    if (!open) return
    return push(() => ref.current())
  }, [open])
}
