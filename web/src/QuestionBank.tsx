import { useCallback, useDeferredValue, useEffect, useMemo, useState } from 'react'
import type { Index, Letter, Question } from './types'
import { dataUrl, loadPaper, paperLabel } from './bank'
import { loadExplanationTexts } from './explanations'
import { ExplanationPanel } from './ExplanationPanel'
import { tell } from './ConfirmDialog'
import { LoadError, loadErrorReason } from './LoadError'
import { ReportButton } from './Report'
import { FavoriteButton, NoteEditor } from './MarkControls'
import { useMarks } from './marksStore'
import { subtopicName, subtopicOf, type SubtopicData } from './subtopics'
import { TopicRanking } from './TopicRanking'
import { SiteStat } from './SiteStat'
import { Script } from './RichText'
import {
  bankHash, expandTerms, expansionSteps, highlighter, inScope, inSlices, parseQuery, prepareSearch, searchable, searchBank, searchNotes,
  type BankRoute, type Expansions, type MarkedPiece, type Searchable,
} from './search'

const LETTERS: Letter[] = ['A', 'B', 'C', 'D']
const PAGE = 30 // 一次列幾題，往下按「再顯示」
const LISTED = 6 // 「也找了」先列幾個名稱

type Mark = (text: string) => MarkedPiece[]

// 同義詞與上位概念（約 60 KB），第一次開題庫時載入；載入失敗就只用原本的字搜
let expansionsPromise: Promise<Expansions | null> | null = null
function loadExpansions() {
  const json = (path: string) => fetch(dataUrl(path)).then((r) => (r.ok ? r.json() : Promise.reject(new Error(path))))
  expansionsPromise ??= Promise.all([json('search/concepts.json'), json('search/synonyms.json')])
    .then(([c, s]) => new Promise<Expansions>((resolve) => inSlices(expansionSteps(c.concepts, s.groups), resolve)))
    .catch(() => null)
  return expansionsPromise
}

/**
 * 題庫：依年度、考卷、學科瀏覽題目，或用關鍵字搜尋（題幹、選項，可以加上詳解）。
 * 正解預設收合，按了才顯示。可以把找到的題目拿去刷題。見 docs/design.md「題庫瀏覽與搜尋」。
 */
export function QuestionBank(props: {
  index: Index
  initial: BankRoute
  subtopics: SubtopicData | null // 次主題（subtopics.ts）；還沒分類時是 null，不顯示
  onPractice: (ids: string[], label: string) => void
}) {
  const { index, subtopics, onPractice } = props
  const [route, setRoute] = useState(props.initial)
  const [questions, setQuestions] = useState<Question[] | null>(null)
  const [withExplanations, setWithExplanations] = useState(false)
  const [explanations, setExplanations] = useState<Map<string, Searchable> | null>(null)
  const [shown, setShown] = useState(PAGE)
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => setAttempt((n) => n + 1), [])
  const [expansions, setExpansions] = useState<Expansions | null>(null)
  const [onlyFavorites, setOnlyFavorites] = useState(false) // 只看收藏的題目（marks.ts）
  const { marks } = useMarks()
  const query = useDeferredValue(route.query) // 打字時先更新輸入框，結果晚一點跟上

  const years = [...new Set(index.papers.map((p) => p.year))].sort((a, b) => b - a)
  const paperIds = useMemo(
    () => index.papers.filter((p) => inScope(p.id, route.scope)).map((p) => p.id),
    [index, route.scope],
  )

  // 網址跟著篩選條件走，可以分享或加書籤
  useEffect(() => {
    window.history.replaceState(window.history.state, '', bankHash(route))
  }, [route])

  useEffect(() => {
    let alive = true
    void loadExpansions().then((e) => alive && setExpansions(e))
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    let alive = true
    let cancel: (() => void) | undefined
    setQuestions(null)
    setError(false)
    // 先讓畫面出現再下載：一次發出 42 份考卷的請求，慢手機要 0.1 秒
    const timer = setTimeout(() => {
      Promise.all(paperIds.map((id) => loadPaper(index, id)))
        .then((files) => {
          if (!alive) return
          const list = files.flatMap((f) => f.questions)
          setQuestions(list)
          cancel = inSlices(prepareSearch(list))
        })
        .catch(() => alive && setError(true))
    })
    return () => {
      alive = false
      clearTimeout(timer)
      cancel?.()
    }
  }, [index, paperIds, attempt])

  useEffect(() => {
    let alive = true
    setExplanations(null)
    if (!withExplanations) return
    Promise.all(paperIds.map(loadExplanationTexts))
      .then((maps) => {
        if (!alive) return
        setExplanations(new Map(maps.flatMap((m) => [...m].map(([id, text]) => [id, searchable(text)] as const))))
      })
      .catch(() => {
        if (!alive) return
        setWithExplanations(false)
        void tell('詳解載入失敗', loadErrorReason())
      })
    return () => {
      alive = false
    }
  }, [paperIds, withExplanations])

  const groups = useMemo(() => expandTerms(parseQuery(query), expansions ?? undefined), [query, expansions])
  const abbreviations = expansions?.abbreviations
  const mark = useMemo(() => highlighter(groups.flat(), abbreviations), [groups, abbreviations]) // 原本的字和展開的寫法都標
  const hits = useMemo(() => {
    if (!questions) return []
    const all = searchBank(questions, { scope: route.scope, subject: route.subject, groups, abbreviations }, explanations ?? undefined)
    const topic = route.subject !== 'all' && subtopics ? route.topic : undefined
    const shown = all.filter((h) => (!onlyFavorites || marks[h.q.id]?.favorite) && (!topic || subtopicOf(subtopics!, h.q.id) === topic))
    return route.number === null ? shown : shown.filter((h) => h.q.number === route.number)
  }, [questions, route.scope, route.subject, route.number, route.topic, groups, abbreviations, explanations, onlyFavorites, marks, subtopics])
  // 「抗生素」也找了 gentamicin、vancomycin…：讓人知道為什麼會出現沒有這個字的題目
  const notes = useMemo(() => searchNotes(query, expansions ?? undefined), [query, expansions])

  const update = (patch: Partial<BankRoute>) => {
    setRoute((r) => ({ ...r, number: null, ranking: false, ...patch }))
    setShown(PAGE)
  }

  const scopeLabel =
    route.scope === 'all' ? '全部考卷'
    : route.scope.startsWith('y') ? `${route.scope.slice(1)} 年全部考卷`
    : (() => {
        const p = index.papers.find((x) => x.id === route.scope)
        return p ? paperLabel(p) : route.scope
      })()
  const topicName = subtopics && route.subject !== 'all' ? subtopicName(subtopics, route.subject, route.topic ?? null) : null
  const practiceLabel = [scopeLabel, route.subject !== 'all' && index.subjects[route.subject], topicName, query.trim() && `「${query.trim()}」`, onlyFavorites && '收藏']
    .filter(Boolean)
    .join(' ')

  return (
    <section className="bank">
      <div className="bank-tabs" role="group" aria-label="題庫的檢視">
        <button className="ghost small" aria-pressed={!route.ranking} onClick={() => update({})}>
          找題目
        </button>
        <button className="ghost small" aria-pressed={!!route.ranking} onClick={() => update({ ranking: true })}>
          常考排行
        </button>
      </div>
      {route.ranking ? (
        <TopicRanking index={index} onPick={(to) => update({ scope: 'all', query: '', subject: 'all', topic: undefined, ...to })} />
      ) : (
        <>
      <div className="bank-filters">
        <input
          type="search"
          className="bank-search"
          aria-label="搜尋題目"
          placeholder="搜尋題目，例如 vancomycin、內側延腦、抗生素"
          title="搜題幹和選項，不分大小寫；空白分開的幾個字要同時出現。藥物類別、菌種分類、中英名詞會一起找"
          value={route.query}
          onChange={(e) => update({ query: e.target.value })}
        />
        <div className="controls">
          <select aria-label="範圍" value={route.scope} onChange={(e) => update({ scope: e.target.value })}>
            <option value="all">全部考卷</option>
            {years.map((y) => (
              <optgroup key={y} label={`${y} 年`}>
                <option value={`y${y}`}>{y} 年全部</option>
                {index.papers
                  .filter((p) => p.year === y)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {paperLabel(p)}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
          <select aria-label="學科" value={route.subject} onChange={(e) => update({ subject: e.target.value, topic: undefined })}>
            <option value="all">全部學科</option>
            {Object.entries(index.subjects).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          {subtopics && route.subject !== 'all' && (
            <select aria-label="次主題" value={route.topic ?? 'all'} onChange={(e) => update({ topic: e.target.value === 'all' ? undefined : e.target.value })}>
              <option value="all">全部次主題</option>
              {(subtopics.subjects[route.subject] ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          )}
          <label className="toggle">
            <input type="checkbox" checked={withExplanations} onChange={(e) => setWithExplanations(e.target.checked)} />
            也搜詳解
          </label>
          <label className="toggle">
            <input
              type="checkbox"
              checked={onlyFavorites}
              onChange={(e) => {
                setOnlyFavorites(e.target.checked)
                setShown(PAGE)
              }}
            />
            只看收藏
          </label>
        </div>
      </div>

      <div className="bank-meta">
        {error ? (
          <LoadError what="題庫" onRetry={retry} />
        ) : !questions || (withExplanations && !explanations) ? (
          <span>載入中…</span>
        ) : route.number !== null ? (
          <button className="link" onClick={() => update({})}>
            ← 看整份 {scopeLabel}
          </button>
        ) : (
          <>
            <span>
              {scopeLabel}・{route.subject !== 'all' ? `${index.subjects[route.subject]}・` : ''}共 {hits.length} 題
            </span>
            {hits.length > 0 && (
              <button className="primary small" onClick={() => onPractice(hits.map((h) => h.q.id), practiceLabel)}>
                刷這 {hits.length} 題
              </button>
            )}
          </>
        )}
      </div>
      {route.number === null &&
        notes.map(({ term, names }) => (
          <p className="hint" key={term} title={names.join('、')}>
            「{term}」也找了 {names.slice(0, LISTED).join('、')}
            {names.length > LISTED && ` 等 ${names.length} 個名稱`}
          </p>
        ))}
      {route.subject !== 'all' && route.number === null && (
        <p className="hint">
          學科依考卷的題號區段劃分{subtopics && `，次主題由 AI 依題目內容分類（${subtopics.model}）`}，可能有少數題目分錯。
        </p>
      )}

      <ol className="bank-list">
        {hits.slice(0, shown).map((h) => (
          <BankItem
            key={h.q.id}
            q={h.q}
            index={index}
            topic={subtopics ? subtopicName(subtopics, h.q.subject, subtopicOf(subtopics, h.q.id)) : null}
            mark={mark}
            inExplanation={h.inExplanation}
            open={route.number !== null}
            onPermalink={() => update({ scope: h.q.id.slice(0, h.q.id.lastIndexOf('_')), number: h.q.number, query: '', subject: 'all' })}
          />
        ))}
      </ol>
      {hits.length > shown && (
        <button className="ghost bank-more" onClick={() => setShown(shown + PAGE)}>
          再顯示 {Math.min(PAGE, hits.length - shown)} 題（還有 {hits.length - shown} 題）
        </button>
      )}
      {questions && hits.length === 0 && !error && (
        <p className="center-note">
          {onlyFavorites && !groups.length
            ? '還沒有收藏的題目。按題目右上角的 ☆ 收藏，之後可以在這裡或圖書館一起刷。'
            : <>找不到符合的題目。{!withExplanations && groups.length > 0 && '可以勾「也搜詳解」，或換成英文、中文的另一種寫法再試試。'}</>}
        </p>
      )}
        </>
      )}
    </section>
  )
}

/** 題目的文字：符合關鍵字的標起來，上下標照原卷顯示 */
function Marked({ text, mark }: { text: string; mark: Mark }) {
  const pieces = useMemo(() => mark(text), [text, mark])
  return (
    <>
      {pieces.map((p, i) => (p.mark ? <mark key={i}><Script piece={p} /></mark> : <Script key={i} piece={p} />))}
    </>
  )
}

function BankItem(props: {
  q: Question
  index: Index
  topic: string | null // 次主題名稱
  mark: Mark
  inExplanation: boolean
  open: boolean // 單題網址：直接展開正解
  onPermalink: () => void
}) {
  const { q, index, topic, mark, inExplanation, onPermalink } = props
  const [revealed, setRevealed] = useState(props.open)
  const paper = index.papers.find((p) => q.id.startsWith(p.id + '_'))

  return (
    <li className="card bank-item">
      <div className="qhead">
        <h2 className="qnum">
          <button className="link" title="這一題的網址" onClick={onPermalink}>
            {paper && `${paper.year}-${paper.session ?? ''} ${paper.paper} `}第 {q.number} 題
          </button>
        </h2>
        {q.subject && (
          <span className="tag" title={q.subject_status === 'range' ? '依題號區段粗分，尚未逐題確認' : undefined}>
            {index.subjects[q.subject] ?? q.subject}
            {topic && `・${topic}`}
          </span>
        )}
        {q.free_point && <span className="tag warn">本題一律給分</span>}
        {!q.free_point && q.answers.length > 1 && <span className="tag warn">一題多解</span>}
        {inExplanation && <span className="tag">詳解提到</span>}
        <FavoriteButton questionId={q.id} />
      </div>

      <p className="stem">
        <Marked text={q.stem} mark={mark} />
      </p>
      {q.images.map((src) => (
        <img key={src} className="figure" src={dataUrl(src)} alt={`第 ${q.number} 題附圖`} loading="lazy" />
      ))}

      <ol className="bank-options">
        {q.options.map((text, i) => (
          <li key={i} className={revealed && !q.free_point && q.answers.includes(LETTERS[i]) ? 'is-answer' : undefined}>
            <span className="key">{LETTERS[i]}</span>
            <span>
              <Marked text={text} mark={mark} />
            </span>
          </li>
        ))}
      </ol>

      {revealed ? (
        <div className="bank-answer">
          <p className="answer">
            {q.free_point ? '本題官方一律給分。' : `正解：${q.answers.join('、')}`}
            {q.answer_note && !q.free_point && <span className="note">（{q.answer_note}）</span>}
          </p>
          {!q.free_point && <SiteStat questionId={q.id} />}
          <div className="mark-row">
            <NoteEditor questionId={q.id} />
          </div>
          <ExplanationPanel questionId={q.id} number={q.number} />
          <div className="card-foot">
            <ReportButton questionId={q.id} picked={undefined} />
          </div>
        </div>
      ) : (
        <button className="ghost small" onClick={() => setRevealed(true)}>
          顯示正解
        </button>
      )}
    </li>
  )
}
