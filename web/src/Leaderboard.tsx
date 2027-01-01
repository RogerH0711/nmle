import { useCallback, useEffect, useState, type ReactNode } from 'react'
import type { User } from '@supabase/supabase-js'
import { fetchMock, fetchStreaks, fetchWeekly, type MockRow, type StreakRow, type WeeklyRow } from './supabase'
import type { Index } from './types'
import { paperLabel } from './bank'
import {
  MIN_BOARD, mockProgress, rankedLine, streakProgress, WEEKLY_MIN_ANSWERS, weeklyProgress, weeklyRanked, type Progress,
} from './boardRules'
import { reportError } from './errorReport'
import { LoadError } from './LoadError'
import { STREAK_MIN_DAILY } from './messages'
import { formatClock, MIN_RANKED_ANSWERS, MIN_RANKED_MINUTES } from './mock'

type Tab = 'weekly' | 'streak' | 'mock'

const TABS: { id: Tab; label: string }[] = [
  { id: 'weekly', label: '週榜正確率' },
  { id: 'streak', label: '連續作答天數' },
  { id: 'mock', label: '模擬考' },
]

export function Leaderboard(props: {
  user: User | null
  index: Index
  answeredToday: number // 這台裝置上今天作答幾題
  onLogin: () => void
  onClose: () => void
}) {
  const { user, index, answeredToday, onLogin, onClose } = props
  const [tab, setTab] = useState<Tab>('weekly')
  const [weekly, setWeekly] = useState<WeeklyRow[] | null>(null)
  const [streaks, setStreaks] = useState<StreakRow[] | null>(null)
  const [mock, setMock] = useState<MockRow[] | null>(null)
  const [mockPaper, setMockPaper] = useState<string | null>(null) // null：不分考卷
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => setAttempt((n) => n + 1), [])

  useEffect(() => {
    if (!user) return
    setError(false)
    const failed = (e: unknown) => {
      setError(true)
      reportError('load', e)
    }
    // 每次切到這個分頁都重抓，看到的是最新排名
    if (tab === 'weekly') fetchWeekly().then(setWeekly).catch(failed)
    if (tab === 'streak') fetchStreaks().then(setStreaks).catch(failed)
    if (tab === 'mock') {
      setMock(null)
      fetchMock(mockPaper).then(setMock).catch(failed)
    }
  }, [tab, user, mockPaper, attempt])

  return (
    <div className="card board">
      <div className="board-head">
        <h2>排行榜</h2>
        <button className="ghost small" onClick={onClose}>
          回到刷題
        </button>
      </div>

      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={tab === t.id ? 'tab active' : 'tab'}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {!user ? (
        <div className="board-empty">
          <p>登入後才能看排行榜，你的成績也才會列進去。</p>
          <button className="primary small" onClick={onLogin}>
            登入
          </button>
        </div>
      ) : error ? (
        <LoadError what="排行榜" onRetry={retry} />
      ) : tab === 'weekly' ? (
        <WeeklyTable rows={weekly} />
      ) : tab === 'streak' ? (
        <StreakTable rows={streaks} answeredToday={answeredToday} />
      ) : (
        <MockTable rows={mock} index={index} paper={mockPaper} onPaper={setMockPaper} />
      )}
    </div>
  )
}

/** 上榜的人還太少（boardRules.ts）：不排名次，先講自己的進度；想看別人的可以打開名單 */
function Sparse(props: { progress: Progress; ranked: number; mine: boolean; others: number; children: ReactNode }) {
  const { progress, ranked, mine, others, children } = props
  const [open, setOpen] = useState(false)
  const { text, bar } = progress
  return (
    <>
      <div className="board-sparse">
        <strong>{text}</strong>
        {bar && (
          <span className="goal-bar" aria-hidden>
            <span style={{ width: `${Math.min(100, (bar.done / bar.goal) * 100)}%` }} />
          </span>
        )}
        <p>{rankedLine(ranked, mine)}</p>
        {others > 0 && (
          <button className="ghost small" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? '收起名單' : '看目前的名單'}
          </button>
        )}
      </div>
      {open && children}
    </>
  )
}

function WeeklyTable({ rows }: { rows: WeeklyRow[] | null }) {
  if (!rows) return <p className="board-empty">載入中…</p>
  const ranked = weeklyRanked(rows)
  const sparse = ranked < MIN_BOARD
  let rank = 0
  const table = (
    <table className={sparse ? 'board-table unranked' : 'board-table'}>
      <thead>
        <tr>
          {!sparse && <th>名次</th>}
          <th>暱稱</th>
          <th>正確率</th>
          <th>題數</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className={r.is_me ? 'me' : undefined}>
            {!sparse && <td>{r.qualified ? ++rank : '—'}</td>}
            <td>
              {r.display_name}
              {r.is_me && <span className="you">你</span>}
            </td>
            <td>{r.accuracy.toFixed(1)}%</td>
            <td>
              {r.answered}
              {!r.qualified && <span className="pending">差 {WEEKLY_MIN_ANSWERS - r.answered}</span>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
  return (
    <>
      <p className="board-note">
        本週（週一 00:00 起）的作答。同一題只算本週第一次作答，送分題不算，至少 {WEEKLY_MIN_ANSWERS} 題才排名。
      </p>
      {sparse ? (
        <Sparse progress={weeklyProgress(rows)} ranked={ranked} mine={rows.some((r) => r.is_me && r.qualified)} others={rows.filter((r) => !r.is_me).length}>
          {table}
        </Sparse>
      ) : (
        table
      )}
    </>
  )
}

function StreakTable({ rows, answeredToday }: { rows: StreakRow[] | null; answeredToday: number }) {
  if (!rows) return <p className="board-empty">載入中…</p>
  const sparse = rows.length < MIN_BOARD
  const table = (
    <table className={sparse ? 'board-table unranked' : 'board-table'}>
      <thead>
        <tr>
          {!sparse && <th>名次</th>}
          <th>暱稱</th>
          <th>連續天數</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className={r.is_me ? 'me' : undefined}>
            {!sparse && <td>{i + 1}</td>}
            <td>
              {r.display_name}
              {r.is_me && <span className="you">你</span>}
            </td>
            <td>{r.streak} 天</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
  return (
    <>
      <p className="board-note">一天至少作答 {STREAK_MIN_DAILY} 題才算一天；今天或昨天有作答才算還在連續中。離線作答超過 3 天才同步的不算。</p>
      {sparse ? (
        <Sparse progress={streakProgress(rows, answeredToday)} ranked={rows.length} mine={rows.some((r) => r.is_me)} others={rows.filter((r) => !r.is_me).length}>
          {table}
        </Sparse>
      ) : (
        table
      )}
    </>
  )
}

function MockTable(props: { rows: MockRow[] | null; index: Index; paper: string | null; onPaper: (p: string | null) => void }) {
  const { rows, index, paper, onPaper } = props
  const label = (id: string) => {
    const p = index.papers.find((x) => x.id === id)
    return p ? paperLabel(p) : id
  }
  const sparse = !!rows && rows.length < MIN_BOARD
  const table = rows && (
    <table className={sparse ? 'board-table unranked' : 'board-table'}>
      <thead>
        <tr>
          {!sparse && <th>名次</th>}
          <th>暱稱</th>
          <th>分數</th>
          <th>用時</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} className={r.is_me ? 'me' : undefined}>
            {!sparse && <td>{i + 1}</td>}
            <td>
              {r.display_name}
              {r.is_me && <span className="you">你</span>}
              {!paper && (
                <span className="pending">
                  {label(r.paper_id)}
                  {r.papers > 1 && `・考過 ${r.papers} 份`}
                </span>
              )}
            </td>
            <td>
              {r.score}
              {r.total !== 100 && <span className="pending">/ {r.total}</span>}
            </td>
            <td>{formatClock(r.seconds * 1000)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
  return (
    <>
      <div className="board-filter">
        <select aria-label="考卷" value={paper ?? ''} onChange={(e) => onPaper(e.target.value || null)}>
          <option value="">所有考卷（各人最好的一份）</option>
          {index.papers.map((p) => (
            <option key={p.id} value={p.id}>
              {paperLabel(p)}
            </option>
          ))}
        </select>
      </div>
      <p className="board-note">每份考卷只採計第一次模擬考，作答不到 {MIN_RANKED_MINUTES} 分鐘就交卷、寫不到 {MIN_RANKED_ANSWERS} 題的不算；同分時用時短的排前面。</p>
      {!rows ? (
        <p className="board-empty">載入中…</p>
      ) : sparse ? (
        <Sparse
          key={paper}
          progress={mockProgress(rows, paper, label)}
          ranked={rows.length}
          mine={rows.some((r) => r.is_me)}
          others={rows.filter((r) => !r.is_me).length}
        >
          {table}
        </Sparse>
      ) : (
        table
      )}
    </>
  )
}
