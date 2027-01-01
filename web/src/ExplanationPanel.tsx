import { useCallback, useEffect, useState } from 'react'
import { parseExplanation } from './explanationText'
import { LEVELS, loadExplanation, type Explanation } from './explanations'
import { LoadError } from './LoadError'
import { relabelExplanation, type Order } from './options'
import { RichText } from './RichText'

/** 通常一下就載入好：先留位子，0.4 秒後還沒好才顯示文字 */
function Loading() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 400)
    return () => clearTimeout(t)
  }, [])
  return (
    <div className="explanation">
      <span className="explanation-loading">{slow && '詳解載入中…'}</span>
    </div>
  )
}

/**
 * 作答後的「看詳解」：AI 生成，預設收合，按了才展開。
 * 依比對結果標示分級；這份考卷或這題沒有詳解時不顯示任何東西。還在下載時說明一下，不然看起來像沒有詳解。
 */
// order：選項打亂時畫面上的順序，詳解的字母跟著換（options.ts）
export function ExplanationPanel({ questionId, number, order }: { questionId: string; number: number; order?: Order }) {
  const [data, setData] = useState<{ model: string; item: Explanation } | null>() // undefined：還在下載；null：沒有詳解
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => setAttempt((n) => n + 1), [])

  useEffect(() => {
    let alive = true
    setFailed(false)
    loadExplanation(questionId, number)
      .then((d) => alive && setData(d))
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [questionId, number, attempt])

  if (failed) return <LoadError what="詳解" onRetry={retry} />
  if (data === undefined) return <Loading />
  if (!data) return null
  const { item, model } = data
  const level = LEVELS[item.level]

  return (
    <div className={`explanation level-${item.level}`}>
      <button className="ghost small" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '收起詳解' : '看詳解（AI 生成）'}
      </button>
      {!open && <span className="explanation-badge">{level.label}</span>}
      {open && (
        <div className="explanation-body">
          <p className="explanation-level">
            <span className="explanation-badge">{level.label}</span>
            {level.note}
          </p>
          {item.terms && (
            <ul className="explanation-terms">
              {item.terms.map((t) => (
                <li key={t.en}>
                  {t.correct ? `${t.en} 的中文應為「${t.correct}」` : `${t.en} 的中文譯名有誤，以英文為準`}
                </li>
              ))}
            </ul>
          )}
          {parseExplanation(order ? relabelExplanation(item.text, order) : item.text).map((b, i) => {
            const parts = b.parts.map((p, j) => (p.bold ? <strong key={j}><RichText text={p.text} /></strong> : <RichText key={j} text={p.text} />))
            if (b.kind === 'heading') return <h3 key={i}>{parts}</h3>
            return b.kind === 'item' ? (
              <p key={i} className="explanation-item">
                {parts}
              </p>
            ) : (
              <p key={i}>{parts}</p>
            )
          })}
          <p className="explanation-foot">
            由 {model} 生成，沒有經過人工審核，和課本或官方答案不同時以課本與考選部為準。發現錯誤請用下方「回報疑義」選「詳解有誤」。
            名詞對照參考國家教育研究院「學術名詞」（政府資料開放授權條款第 1 版）。
          </p>
        </div>
      )}
    </div>
  )
}
