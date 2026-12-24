import { useLayoutEffect, useRef } from 'react'

// 手機的返回鍵：網站是單頁應用，原本沒有任何 history 紀錄，看劇情、開商店時按返回會直接離開網站。
// 每打開一層（對話框、劇情、排行榜等畫面）就推一筆 history；按返回時關掉最上面那層。
// 用介面關掉時（按「關閉」、Esc），把那一筆退掉，之後按返回才不會多退一層。
// history 的每一筆內容都一樣，只要筆數和打開的層數對得上就好，所以不用管是哪一層的。

// close 回傳 false：這一層不能用返回鍵離開（模擬考作答中），再推一筆回去
type Close = () => boolean | void

interface Entry {
  close: Close
}

const stack: Entry[] = []
let closed = 0 // 用介面關掉、還沒從 history 退掉的筆數
let rewinding = false // 自己呼叫的 history.go() 還沒完成。完成時的 popstate 不是使用者按返回，要略過

// 一次可能關掉好幾層（交卷會同時關掉確認對話框和作答畫面）。Safari 連續呼叫 history.back() 只會退一次，
// 所以等前一次退完（收到 popstate）才退剩下的；沒退乾淨的話，使用者下一次按返回會沒有反應。
function rewind() {
  if (rewinding || closed === 0) return
  rewinding = true
  history.go(-closed)
  closed = 0
}

window.addEventListener('popstate', () => {
  if (rewinding) {
    rewinding = false
    rewind()
    return
  }
  const top = stack.pop()
  if (top && top.close() === false) {
    stack.push(top)
    history.pushState(history.state, '')
  }
})

/** 打開一層，回傳「用介面關掉時」要呼叫的函式 */
function push(close: Close): () => void {
  const entry = { close }
  stack.push(entry)
  history.pushState(history.state, '')
  return () => {
    const i = stack.indexOf(entry)
    if (i < 0) return // 已經被返回鍵關掉了
    stack.splice(i, 1)
    closed++
    rewind()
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
