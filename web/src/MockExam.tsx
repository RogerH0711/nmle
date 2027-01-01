import { useEffect, useMemo, useRef, useState } from 'react'
import type { User } from '@supabase/supabase-js'
import type { ExamFile, Index, Letter, Question } from './types'
import { dataUrl, loadPaper, paperLabel, paperOf } from './bank'
import {
  addTime, deadline, firstAttempts, formatClock, isMockCorrect, MIN_RANKED_ANSWERS, MIN_RANKED_MINUTES, MOCK_MINUTES, PASS_SCORE, RANDOM_PAPERS, randomLabel, scoreMock,
  timeStats, tooFew, tooQuick,
  type MockRecord, type MockSession,
} from './mock'
import { CharacterStage } from './CharacterStage'
import { RichText } from './RichText'
import type { Reaction } from './characters'
import { mockCard, type ShareCard } from './shareCard'
import { ask, dismiss } from './ConfirmDialog'
import { dialogOpen } from './dialog'

const LETTERS: Letter[] = ['A', 'B', 'C', 'D']
const LOW_TIME_MS = 10 * 60_000 // 剩 10 分鐘時倒數變紅

const dateTime = (iso: string) =>
  new Date(iso).toLocaleString('zh-TW', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false })

const duration = (r: MockRecord) => formatClock(new Date(r.submitted_at).getTime() - new Date(r.started_at).getTime())

/** 載入這些考卷（模擬考紀錄算分數用） */
function usePapers(index: Index, paperIds: string[]) {
  const [files, setFiles] = useState<Map<string, ExamFile>>(new Map())
  const key = [...new Set(paperIds)].sort((a, b) => a.localeCompare(b)).join(',')
  useEffect(() => {
    if (!key) return
    let alive = true
    Promise.all(key.split(',').map((id) => loadPaper(index, id).then((f) => [id, f] as const)))
      .then((entries) => alive && setFiles(new Map(entries)))
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [index, key])
  return files
}

// ---------- 選考卷、歷次成績 ----------

export function MockHome(props: {
  index: Index
  records: MockRecord[]
  user: User | null
  syncError: string | null
  onStart: (paperId: string) => void
  onStartRandom: (randomId: string) => void
  onOpen: (recordId: string) => void
}) {
  const { index, records, user, syncError, onStart, onStartRandom, onOpen } = props
  const files = usePapers(index, records.flatMap((r) => (r.questions ? r.questions.map(paperOf) : [r.paper_id])))
  const firsts = useMemo(() => firstAttempts(records), [records])
  const score = (r: MockRecord) => {
    if (r.questions) {
      const wanted = new Set(r.questions)
      const qs = [...new Set(r.questions.map(paperOf))].flatMap((id) => files.get(id)?.questions ?? []).filter((q) => wanted.has(q.id))
      return qs.length === wanted.size ? scoreMock(qs, r.picks) : null // 還有考卷沒載完
    }
    const f = files.get(r.paper_id)
    return f ? scoreMock(f.questions, r.picks) : null
  }
  const byPaper = new Map<string, MockRecord[]>()
  for (const r of records) byPaper.set(r.paper_id, [...(byPaper.get(r.paper_id) ?? []), r])

  return (
    <div className="card mock-home">
      <h2>模擬考</h2>
      <p className="mock-rules">
        一份考卷 100 題、限時 {MOCK_MINUTES / 60} 小時，和正式考試一樣。作答中不顯示對錯，可以改答案、標記題目，交卷後才看分數。
        開始後計時不會暫停，關掉分頁也會繼續倒數；時間到自動交卷。
      </p>
      <p className="board-note">
        每份考卷只有第一次模擬考列入排行榜，建議選還沒刷過的考卷。{!user && '登入後成績才會列入排行榜。'}
        {syncError && <span className="sync error">　成績同步失敗，之後會自動重試。</span>}
      </p>

      <section className="mock-random" aria-label="隨機組卷">
        <div>
          <strong>隨機組卷</strong>
          <span>從歷年題庫照最近一次考試的學科比例抽 100 題，沒寫過的優先。規則一樣，不列入排行榜。</span>
        </div>
        <span className="review-actions">
          {RANDOM_PAPERS.map((r) => (
            <button key={r.id} className="ghost small" onClick={() => onStartRandom(r.id)}>
              {r.paper}
            </button>
          ))}
        </span>
      </section>

      <table className="mock-papers">
        <tbody>
          {index.papers.map((p) => {
            const done = byPaper.get(p.id) ?? []
            const first = done.find((r) => firsts.has(r.id))
            const s = first && score(first)
            return (
              <tr key={p.id}>
                <td>{paperLabel(p)}</td>
                <td className="mock-status">
                  {first ? (
                    <button className="link" onClick={() => onOpen(first.id)}>
                      {s ? `${s.score} 分` : '…'}
                      {done.length > 1 && `（考過 ${done.length} 次）`}
                    </button>
                  ) : (
                    <span className="muted">還沒考</span>
                  )}
                </td>
                <td>
                  <button className={first ? 'ghost small' : 'primary small'} onClick={() => onStart(p.id)}>
                    {first ? '再考一次' : '開始'}
                  </button>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>

      {records.length > 0 && (
        <>
          <h3>歷次成績</h3>
          <table className="board-table mock-history">
            <thead>
              <tr>
                <th>時間</th>
                <th>考卷</th>
                <th>分數</th>
                <th>用時</th>
              </tr>
            </thead>
            <tbody>
              {[...records].reverse().map((r) => {
                const p = index.papers.find((x) => x.id === r.paper_id)
                const s = score(r)
                return (
                  <tr key={r.id} className="clickable" onClick={() => onOpen(r.id)}>
                    <td>{dateTime(r.started_at)}</td>
                    <td>
                      {p ? paperLabel(p) : r.questions ? randomLabel(r.paper_id) : r.paper_id}
                      {!firsts.has(r.id) && <span className="pending">{r.questions ? '不列入排行榜' : '重考，不列入排行榜'}</span>}
                    </td>
                    <td>{s ? s.score : '…'}</td>
                    <td>{duration(r)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}

// ---------- 作答中 ----------

export function MockRunner(props: {
  session: MockSession
  label: string
  questions: Question[] // 排好順序的可作答題目
  onChange: (s: MockSession) => void
  onSubmit: (s: MockSession) => void
}) {
  const { session, label, questions, onChange, onSubmit } = props
  const [now, setNow] = useState(() => Date.now())
  const submitted = useRef(false)
  const since = useRef<number | null>(null) // 目前這題從什麼時候開始看；分頁沒開著時是 null，不計時

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => {
      clearInterval(t)
      dismiss() // 時間到自動交卷時，「確定要交卷嗎」不要留在成績畫面上
    }
  }, [])

  const pos = Math.min(session.pos, questions.length - 1)
  const q = questions[pos]

  // 改答案、換題、離開畫面、交卷時，順便把目前這題停留的時間記進去
  const update = (patch: Partial<MockSession> = {}) => {
    const from = since.current
    since.current = document.hidden ? null : Date.now()
    const timed = q && from !== null ? addTime(session, q.id, from) : session
    return { ...timed, ...patch }
  }

  const left = deadline(session.startedAt) - now
  const submit = () => {
    if (submitted.current) return
    submitted.current = true
    onSubmit(update())
  }

  // 時間到自動交卷（包含關掉分頁、時間過了才打開的情況）
  useEffect(() => {
    if (left <= 0) submit()
  })

  // 隨機組卷的題目來自不同考卷，題號改成第幾題；出處交卷後檢討時才看得到
  const numberOf = (i: number) => (session.questions ? i + 1 : questions[i].number)
  const picked = q ? session.picks[q.id] : undefined
  const flagged = q ? session.flags.includes(q.id) : false
  const answered = questions.filter((x) => session.picks[x.id]).length

  const pick = (letter: Letter) => {
    if (!q) return
    const picks = { ...session.picks }
    if (picks[q.id] === letter) delete picks[q.id] // 再按一次同一個選項就取消
    else picks[q.id] = letter
    onChange(update({ picks }))
  }
  const go = (i: number) => onChange(update({ pos: Math.max(0, Math.min(questions.length - 1, i)) }))
  const toggleFlag = () => {
    if (!q) return
    onChange(update({ flags: flagged ? session.flags.filter((id) => id !== q.id) : [...session.flags, q.id] }))
  }

  const confirmSubmit = () => {
    const blank = questions.length - answered
    const flags = session.flags.length
    const notes = [blank && `還有 ${blank} 題沒作答`, flags && `${flags} 題有標記`].filter(Boolean).join('、')
    void ask({ title: '交卷', message: `${notes ? notes + '。\n' : ''}確定要交卷嗎？交卷後就不能再改。`, confirm: '交卷' }).then((ok) => {
      if (ok) submit()
    })
  }

  // 鍵盤：1–4 或 A–D 選答案（再按一次取消），←／→ 換題，Enter 下一題，F 標記
  const leave = () => onChange(update())
  const keyRef = useRef({ pick, go, toggleFlag, leave, pos })
  keyRef.current = { pick, go, toggleFlag, leave, pos }
  // 切到別的分頁、關掉網頁：先把時間存起來，回來再從頭算
  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) keyRef.current.leave()
      else since.current = Date.now()
    }
    if (!document.hidden) since.current = Date.now()
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (dialogOpen() || e.ctrlKey || e.metaKey || e.altKey) return // 「確定要交卷嗎」開著時不要動到題目
      if (e.target instanceof Element && e.target.closest('select, input, textarea')) return
      const k = e.key.toUpperCase()
      const n = '1234'.indexOf(k)
      const { pick, go, toggleFlag, pos } = keyRef.current
      if (n >= 0) pick(LETTERS[n])
      else if (LETTERS.includes(k as Letter)) pick(k as Letter)
      else if (k === 'ARROWRIGHT' || k === 'ENTER') go(pos + 1)
      else if (k === 'ARROWLEFT') go(pos - 1)
      else if (k === 'F') toggleFlag()
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  if (!q) return <div className="center">這份考卷沒有可作答的題目</div>

  return (
    <>
      <div className="mock-bar">
        <span className="mock-title">{label}</span>
        <span className={left < LOW_TIME_MS ? 'clock low' : 'clock'} role="timer" aria-label="剩餘時間">
          {formatClock(left)}
        </span>
        <span className="mock-count">
          已答 {answered} / {questions.length}
        </span>
        <button className="primary small" onClick={confirmSubmit}>
          交卷
        </button>
      </div>

      <div className="card">
        <div className="qhead">
          <h2 className="qnum">第 {numberOf(pos)} 題</h2>
          {flagged && <span className="tag warn">已標記</span>}
        </div>
        <p className="stem">
          <RichText text={q.stem} />
        </p>
        {q.images.map((src) => (
          <img key={src} className="figure" src={dataUrl(src)} alt={`第 ${numberOf(pos)} 題附圖`} />
        ))}
        <ol className="options">
          {q.options.map((text, i) => (
            <li key={LETTERS[i]}>
              <button
                className={picked === LETTERS[i] ? 'option is-picked' : 'option'}
                aria-pressed={picked === LETTERS[i]}
                onClick={() => pick(LETTERS[i])}
              >
                <span className="key">{LETTERS[i]}</span>
                <span className="text">
                  <RichText text={text} />
                </span>
              </button>
            </li>
          ))}
        </ol>
        <nav className="nav">
          <button className="ghost" onClick={() => go(pos - 1)} disabled={pos === 0}>
            ← 上一題
          </button>
          <button className={flagged ? 'ghost flag on' : 'ghost flag'} onClick={toggleFlag} aria-pressed={flagged}>
            {flagged ? '取消標記' : '標記'}
          </button>
          <button className="primary" onClick={() => go(pos + 1)} disabled={pos === questions.length - 1}>
            下一題 →
          </button>
        </nav>
        <p className="hint">鍵盤：1–4 選答案（再按一次取消），←／→ 換題，F 標記</p>
      </div>

      <section className="mock-grid" aria-label="題目總覽">
        {questions.map((x, i) => {
          const cls = ['cell', session.picks[x.id] && 'answered', session.flags.includes(x.id) && 'flagged', i === pos && 'current']
          return (
            <button key={x.id} className={cls.filter(Boolean).join(' ')} onClick={() => go(i)} aria-current={i === pos || undefined}>
              <span className="sr-only">第 </span>
              {numberOf(i)}
              <span className="sr-only">
                {' '}
                題{session.picks[x.id] && '，已作答'}
                {session.flags.includes(x.id) && '，已標記'}
              </span>
            </button>
          )
        })}
      </section>
      <p className="mock-legend">
        <span className="cell answered" /> 已作答　<span className="cell flagged" /> 已標記　<span className="cell" /> 未作答
      </p>
    </>
  )
}

// ---------- 交卷後 ----------

export function MockResult(props: {
  record: MockRecord
  label: string
  questions: Question[] // 這份考卷的全部題目（隨機組卷是抽到的那些）
  subjects: Record<string, string>
  counted: boolean // 是否列入排行榜（每份考卷的第一次）
  user: User | null
  stage: Reaction | null
  onReview: (which: 'all' | 'wrong' | string[], startAt?: string) => void
  onShare: (card: ShareCard) => void
  onBack: () => void
}) {
  const { record, label, questions, subjects, counted, user, stage, onReview, onShare, onBack } = props
  const s = scoreMock(questions, record.picks)
  const wrong = questions.filter((q) => q.valid && !isMockCorrect(q, record.picks[q.id])).length
  const time = timeStats(questions, record.times)
  const numberOf = (q: Question) => (record.questions ? record.questions.indexOf(q.id) + 1 : q.number)

  return (
    <div className={stage ? 'play has-stage' : 'play'}>
      {stage && <CharacterStage reaction={stage} answered={false} />}
      <div className="card summary mock-result">
        <h2>{label}・模擬考成績</h2>
        <p className="score">
          <strong>{s.score}</strong> / {s.total}
        </p>
        <p className="score-meta">
          用時 {duration(record)}・作答 {s.answered} 題・
          {s.score >= PASS_SCORE ? `達到 ${PASS_SCORE} 分` : `離 ${PASS_SCORE} 分還差 ${PASS_SCORE - s.score} 分`}
          <span className="muted">（正式考試是兩科平均 {PASS_SCORE} 分及格）</span>
        </p>
        <p className="board-note">
          {record.questions
            ? '隨機組卷不列入排行榜，成績只存在這台裝置；每題的作答照常進錯題複習。'
            : !counted
            ? '這份考卷之前考過，這次不列入排行榜。'
            : tooQuick(record)
              ? `作答不到 ${MIN_RANKED_MINUTES} 分鐘就交卷，這份考卷不列入排行榜。`
              : tooFew(record)
              ? `寫不到 ${MIN_RANKED_ANSWERS} 題，這份考卷不列入排行榜。`
              : user
                ? `${dateTime(record.started_at)} 開始，成績列入排行榜。`
                : '登入後這次成績會列入排行榜。'}
        </p>
        <table>
          <thead>
            <tr>
              <th>學科</th>
              <th>得分</th>
              <th>正確率</th>
              {time && <th>平均每題</th>}
            </tr>
          </thead>
          <tbody>
            {[...s.bySubject].map(([key, r]) => (
              <tr key={key}>
                <td>{subjects[key] ?? '未分類'}</td>
                <td>
                  {r.correct} / {r.total}
                </td>
                <td>{Math.round((r.correct / r.total) * 100)}%</td>
                {time && <td>{time.bySubject.has(key) ? formatClock(time.bySubject.get(key)!) : '—'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {time && (
          <>
            <h3>花最久的題目</h3>
            <p className="score-meta">
              平均每題 {formatClock(time.average)}，正式考試每題有 {formatClock((MOCK_MINUTES * 60_000) / 100)}
            </p>
            <table>
              <thead>
                <tr>
                  <th>題目</th>
                  <th>用時</th>
                  <th>結果</th>
                </tr>
              </thead>
              <tbody>
                {time.slowest.map((q) => (
                  <tr key={q.id}>
                    <td>
                      <button className="link" onClick={() => onReview(time.slowest.map((x) => x.id), q.id)}>
                        第 {numberOf(q)} 題
                      </button>
                      {subjects[q.subject ?? ''] ?? '未分類'}
                    </td>
                    <td>{formatClock(record.times![q.id])}</td>
                    <td>{!record.picks[q.id] ? '沒作答' : isMockCorrect(q, record.picks[q.id]) ? '答對' : '答錯'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
        <nav className="nav">
          <button className="ghost" onClick={onBack}>
            回到模擬考
          </button>
          <span className="nav-group">
            <button className="ghost" onClick={() => onShare(mockCard(label, record, s, subjects))}>
              分享成績
            </button>
            <button className="ghost" onClick={() => onReview('all')}>
              檢討全部
            </button>
            <button className="primary" onClick={() => onReview('wrong')} disabled={wrong === 0}>
              檢討錯題（{wrong}）
            </button>
          </span>
        </nav>
      </div>
    </div>
  )
}
