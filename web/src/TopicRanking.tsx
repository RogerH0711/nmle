import { useCallback, useEffect, useState } from 'react'
import type { Index } from './types'
import { dataUrl } from './bank'
import { LoadError } from './LoadError'
import type { BankRoute } from './search'
import { perExam, RECENT_YEARS, type TopicCount, type TopicsData } from './topics'

const TOP = 20 // 先列幾名，其他按「全部列出」

let loading: Promise<TopicsData> | null = null
function loadTopics() {
  loading ??= fetch(dataUrl('topics.json')).then((r) => (r.ok ? (r.json() as Promise<TopicsData>) : Promise.reject(new Error(`topics.json ${r.status}`))))
  loading.catch(() => (loading = null)) // 失敗的下次重抓
  return loading
}

type Row = TopicCount & { key: string; name: string; tag: string | null; to: Partial<BankRoute> }

/** 常考排行（topics.ts）：次主題、藥物與病原分類平均每次考幾題。點一列就看那些題目 */
export function TopicRanking({ index, onPick }: { index: Index; onPick: (to: Partial<BankRoute>) => void }) {
  const [data, setData] = useState<TopicsData | null>(null)
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => setAttempt((n) => n + 1), [])
  const [kind, setKind] = useState<'subtopics' | 'concepts'>('subtopics')
  const [subject, setSubject] = useState('all')
  const [byRecent, setByRecent] = useState(false)
  const [all, setAll] = useState(false)

  useEffect(() => {
    let alive = true
    setError(false)
    loadTopics()
      .then((d) => alive && setData(d))
      .catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [attempt])

  if (error) return <LoadError what="排行" onRetry={retry} />
  if (!data) return <p className="center-note">載入中…</p>

  const list: Row[] =
    kind === 'subtopics'
      ? data.subtopics
          .filter((t) => subject === 'all' || t.subject === subject)
          .map((t) => ({ ...t, key: `${t.subject}/${t.id}`, tag: subject === 'all' ? (index.subjects[t.subject] ?? t.subject) : null, to: { subject: t.subject, topic: t.id } }))
      : data.concepts.map((t) => ({ ...t, key: t.name, tag: null, to: { query: t.query } }))
  const value = (t: TopicCount) => perExam(t, data)[byRecent ? 'recent' : 'all']
  const rows = list.filter((t) => t.total > 0).sort((a, b) => value(b) - value(a))
  const max = rows.length ? value(rows[0]) : 1
  const shown = all ? rows : rows.slice(0, TOP)

  return (
    <div className="topics">
      <div className="controls">
        <select aria-label="排行的種類" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
          <option value="subtopics">次主題</option>
          <option value="concepts">藥物與病原</option>
        </select>
        {kind === 'subtopics' && (
          <select aria-label="排行的學科" value={subject} onChange={(e) => setSubject(e.target.value)}>
            <option value="all">全部學科</option>
            {Object.entries(index.subjects).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        )}
        <select aria-label="排行的年度" value={byRecent ? 'recent' : 'all'} onChange={(e) => setByRecent(e.target.value === 'recent')}>
          <option value="all">
            {data.years[0]}–{data.years[1]} 年
          </option>
          <option value="recent">近 {RECENT_YEARS} 年</option>
        </select>
      </div>
      <p className="hint">
        平均每次考試（兩份考卷共 200 題）出幾題，{byRecent ? `近 ${RECENT_YEARS} 年 ${data.recentSessions}` : `共 ${data.sessions}`} 次考試。
        ▲▼ 是近 {RECENT_YEARS} 年比全部年度明顯變多、變少。點一列看題目。
      </p>

      <ol className="topic-list">
        {shown.map((t, i) => {
          const { trend } = perExam(t, data)
          return (
            <li key={t.key}>
              <button onClick={() => onPick(t.to)}>
                <span className="topic-rank">{i + 1}</span>
                <span className="topic-name">
                  {t.name}
                  {t.tag && <span className="tag">{t.tag}</span>}
                </span>
                <span className="topic-bar" aria-hidden>
                  <span style={{ width: `${(value(t) / max) * 100}%` }} />
                </span>
                <span className="topic-value">
                  {value(t).toFixed(1)}
                  {trend && (
                    <span className={trend} role="img" aria-label={trend === 'up' ? '近年變多' : '近年變少'}>
                      {trend === 'up' ? '▲' : '▼'}
                    </span>
                  )}
                </span>
                <span className="topic-total">{byRecent ? t.recent : t.total} 題</span>
              </button>
            </li>
          )
        })}
      </ol>
      {rows.length > shown.length && (
        <button className="ghost bank-more" onClick={() => setAll(true)}>
          全部列出（{rows.length} 項）
        </button>
      )}
      <p className="hint">
        {kind === 'subtopics'
          ? '次主題由 AI 依題目內容分類，可能有少數分錯。'
          : '題幹或選項裡出現這一類的名稱就算一題，不一定是考點；大類包含小類（抗生素包含青黴素類），所以會重複計算。'}
      </p>
    </div>
  )
}
