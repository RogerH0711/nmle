import { useEffect, useState } from 'react'
import { loadStat, type QuestionStat } from './questionStats'

/** 看到正解之後才顯示的一行：「全站 12 人寫過，43% 第一次就答對」。沒有資料就什麼都不顯示 */
export function SiteStat({ questionId }: { questionId: string }) {
  const [found, setFound] = useState<{ id: string; stat: QuestionStat | null } | null>(null)
  useEffect(() => {
    let alive = true
    void loadStat(questionId).then((stat) => alive && setFound({ id: questionId, stat }))
    return () => {
      alive = false
    }
  }, [questionId])
  const stat = found?.id === questionId ? found.stat : null
  if (!stat) return null
  return (
    <p className="site-stat">
      全站 {stat.answered} 人寫過，{Math.round((stat.correct / stat.answered) * 100)}% 第一次就答對
    </p>
  )
}
