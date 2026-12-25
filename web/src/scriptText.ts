// 題目和詳解裡的上下標。Unicode 有的直接寫（CO₂、Ca²⁺），沒有的由 pipeline 寫成記號：V_max、T_H17、G_(i/o)、PrP^SC，
// AI 詳解偶爾寫成 V_{max}。畫面上照原卷顯示成真的上下標；搜尋、網頁標題略過記號，打 Vmax 才找得到。
// 不依賴瀏覽器環境，SEO 靜態頁也用。

export interface Piece {
  text: string
  script?: 'sub' | 'sup'
}

// 沒有括號的，pipeline 只會寫三個字以內（build_exam.py 的 script_text）；後面還接著英數字的不是記號
const MARKER = /([_^])(?:\(([^()]{1,12})\)|\{([^{}]{1,12})\}|([A-Za-z0-9α-ω₀-₉]{1,3}|[-−]\d{1,2})(?![A-Za-z0-9]))/g

export function splitScripts(text: string): Piece[] {
  if (!/[_^]/.test(text)) return [{ text }]
  const pieces: Piece[] = []
  const push = (piece: Piece) => piece.text && pieces.push(piece)
  let at = 0
  for (const m of text.matchAll(MARKER)) {
    let body = m[2] ?? m[3] ?? m[4]
    let end = m.index + m[0].length
    // T_H17、T_R1：原卷只有字母是下標，後面的數字是一般大小
    if (text[m.index - 1] === 'T' && /^[HR]\d/.test(body)) {
      end -= body.length - 1
      body = body[0]
    }
    push({ text: text.slice(at, m.index) })
    push({ text: body, script: m[1] === '_' ? 'sub' : 'sup' })
    at = end
  }
  push({ text: text.slice(at) })
  return pieces
}

/** 拿掉記號的純文字：V_max → Vmax */
export const plainScripts = (text: string) => splitScripts(text).map((p) => p.text).join('')
