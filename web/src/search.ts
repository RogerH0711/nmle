// 題庫瀏覽與搜尋的比對（不依賴瀏覽器環境，方便測試）。做法見 docs/design.md「題庫瀏覽與搜尋」。
import type { Question } from './types'

// 一個字的比對形式：全形轉半形（NFKC）、英文不分大小寫、空白略過。
// 考卷有的在中文和英數字之間留空格、有的沒有（「第 2 天」「第2天」），略過空白才找得到兩種寫法。
function foldChar(c: string) {
  return /\s/.test(c) ? '' : c.normalize('NFKC').toLowerCase()
}

// 整段文字的比對形式，結果和逐字 foldChar 一樣。英數字和漢字轉換後不變（頂多變小寫），只有全形、希臘字母這類要逐字轉，
// 比全部逐字快四倍（題庫有 60 萬字）
const SPECIAL = /[^!-~\u4e00-\u9fff]/gu

export function fold(text: string) {
  return text.replace(/\s+/g, '').replace(SPECIAL, (c) => c.normalize('NFKC').toLowerCase()).toLowerCase()
}

/** 搜尋框的字：空白分開的每一段都要出現（AND） */
export function parseQuery(query: string): string[] {
  return query.split(/\s+/).map(fold).filter(Boolean)
}

// ---------- 同義詞與上位概念 ----------
// data/search/concepts.json（手整理的上位概念：抗生素 → gentamicin…）和 synonyms.json（pipeline/search_synonyms.py
// 產生的中英對照：腎上腺素 ↔ epinephrine）。搜尋框的字和概念名稱、別名或同義詞相同時，也找整組的名稱。

export interface Concept {
  name: string
  aliases?: string[]
  includes?: string[] // 其他概念的 name：抗生素 includes 胺基醣苷
  members?: string[]
}

export interface Expansions {
  table: Map<string, string[]> // 比對形式（fold 過的字）→ 也要找的其他寫法（fold 過）
  abbreviations: Set<string> // 對照表裡的英文縮寫（arb、ppi）：打這些字時只找獨立的字，見 abbreviationAt
  labels: Map<string, string> // fold 過的寫法 → 原本的寫法，畫面上列「也找了哪些」用
}

// 概念名稱比對時略過結尾的「類」「藥」「藥物」：抗生素類、抗瘧藥都對得到
const keyForm = (folded: string) => folded.replace(/(藥物|藥|類)+$/u, '') || folded

// 五個字以內的英數字（PPI、TCA、5-FU）當成別的字展開出來的寫法時，只拿來觸發，不拿去比對內文：子字串比對又略過空白，
// 「ppi」會中 happiness、「tca」會中 TCA cycle
export const isShortTerm = (folded: string) => /^[\x21-\x7e]{1,4}$/.test(folded)

export function buildExpansions(concepts: Concept[], synonyms: string[][]): Expansions {
  const byName = new Map(concepts.map((c) => [c.name, c]))
  const names = (c: Concept, seen = new Set<string>()): string[] => {
    if (seen.has(c.name)) return []
    seen.add(c.name)
    const sub = (c.includes ?? []).flatMap((n) => {
      const child = byName.get(n)
      return child ? names(child, seen) : []
    })
    return [c.name, ...(c.aliases ?? []), ...(c.members ?? []), ...sub]
  }
  const table = new Map<string, Set<string>>()
  const labels = new Map<string, string>()
  const add = (keys: string[], alternatives: string[]) => {
    alternatives.forEach((a) => labels.has(fold(a)) || labels.set(fold(a), a))
    const alts = alternatives.map(fold).filter((a) => !isShortTerm(a))
    for (const k of keys) {
      const key = keyForm(fold(k))
      const set = table.get(key) ?? new Set<string>()
      alts.forEach((a) => set.add(a))
      table.set(key, set)
    }
  }
  for (const c of concepts) add([c.name, ...(c.aliases ?? [])], names(c))
  for (const group of synonyms) add(group, group)
  const abbreviations = new Set([...table.keys()].filter((k) => isShortTerm(k) && /[a-z]/.test(k)))
  return { table: new Map([...table].map(([k, v]) => [k, [...v]])), abbreviations, labels }
}

// 縮寫的邊界：不是英數字就算；大小寫交界也算，才找得到 ARBs、mRNA 這種寫法
const upper = (c: string) => /[A-Z]/.test(c)
const lower = (c: string) => /[a-z]/.test(c)
const letter = (c: string) => upper(c) || lower(c)
const digits = (a: string, b: string) => /\d/.test(a) && /\d/.test(b)

/**
 * 縮寫在文字裡出現的位置，只算獨立的字：打 ARB 不要中 carboxylase，打 PPI 不要中 capping。
 * raw 要保留大小寫和空白（全形先轉半形）。
 */
export function abbreviationAt(raw: string, term: string): number[] {
  const found: number[] = []
  const text = raw.toLowerCase()
  for (let i = text.indexOf(term); i >= 0; i = text.indexOf(term, i + 1)) {
    const [before, first, last, after] = [raw[i - 1] ?? '', raw[i], raw[i + term.length - 1], raw[i + term.length] ?? '']
    const starts = !digits(before, first) && (!letter(before) || !letter(first) || (lower(before) && upper(first)))
    const ends = !digits(last, after) && (!letter(after) || !letter(last) || (upper(last) && lower(after)))
    if (starts && ends) found.push(i)
  }
  return found
}

/**
 * 每個關鍵字展開成一組可以互相取代的寫法（第一個是原本打的字）；沒有對照表就只有自己。
 * 組和組之間還是 AND，組內是 OR。已經包含原字的寫法不用另外找（找原字就找得到）。
 */
export function expandTerms(terms: string[], expansions?: Expansions): string[][] {
  return terms.map((t) => {
    const alts = expansions?.table.get(keyForm(t)) ?? []
    return [t, ...alts.filter((a) => a !== t && !a.includes(t))]
  })
}

export interface BankFilter {
  scope: string // 'all'、'y113'（某年全部考卷）或考卷 id
  subject: string // 'all' 或學科 id
  groups: string[][] // expandTerms 的結果：每組至少要有一個出現
  abbreviations?: ReadonlySet<string> // Expansions 的 abbreviations：這些字只找獨立的
}

/** 考卷 id 是否在範圍內：115090_1 的年度是前三碼 */
export function inScope(paperId: string, scope: string) {
  if (scope === 'all') return true
  if (scope.startsWith('y')) return paperId.slice(0, 3) === scope.slice(1)
  return paperId === scope
}

export interface Hit {
  q: Question
  inExplanation: boolean // 題目沒有、只有詳解提到
}

/** 拿來比對的文字：folded 給一般的字，raw 給縮寫（要看大小寫和空白才知道是不是獨立的字） */
export interface Searchable {
  folded: string
  raw: string
}

export const searchable = (text: string): Searchable => ({ folded: fold(text), raw: text.normalize('NFKC') })

// 題幹加選項，每題只算一次（搜尋框每打一個字都會重新篩）
const cache = new WeakMap<Question, Searchable>()
function searchableQuestion(q: Question) {
  let s = cache.get(q)
  if (s === undefined) cache.set(q, (s = searchable([q.stem, ...q.options].join('\n'))))
  return s
}

/**
 * 題庫載好後先把比對用的文字整理好，每次只做幾毫秒：等第一次打字才整理 4,200 題的話，慢的手機會卡住快半秒。
 * 回傳取消用的函式。
 */
export function prepareSearch(questions: Question[]): () => void {
  let next = 0
  const step = () => {
    const until = performance.now() + 5
    while (next < questions.length && performance.now() < until) searchableQuestion(questions[next++])
    if (next < questions.length) timer = setTimeout(step)
  }
  let timer = setTimeout(step)
  return () => clearTimeout(timer)
}

/**
 * 一組寫法有沒有任何一個出現。寫法多的時候（「抗生素」會展開成 155 個藥名）合成一個正規表示式，比一個一個找快十倍；
 * 縮寫先用 folded 篩（快），再確認是不是獨立的字。
 */
function matcher(group: string[], abbreviations?: ReadonlySet<string>): (s: Searchable) => boolean {
  const words = group.filter((t) => !abbreviations?.has(t))
  const short = group.filter((t) => abbreviations?.has(t))
  const any = words.length ? new RegExp(words.map((t) => t.replace(/[\\^$.*+?()[\]{}|]/g, '\\$&')).join('|')) : null
  return (s) => !!any?.test(s.folded) || short.some((t) => s.folded.includes(t) && abbreviationAt(s.raw, t).length > 0)
}

/**
 * 依範圍、學科、關鍵字篩出題目。explanations：題目 id → 詳解全文，有給才搜詳解。
 * 只列可出題的題目（valid），順序照傳進來的（考卷、題號）。
 */
export function searchBank(questions: Question[], filter: BankFilter, explanations?: Map<string, Searchable>): Hit[] {
  const hits: Hit[] = []
  const groups = filter.groups.map((g) => matcher(g, filter.abbreviations))
  for (const q of questions) {
    if (!q.valid) continue
    if (filter.subject !== 'all' && q.subject !== filter.subject) continue
    if (!inScope(q.id.slice(0, q.id.lastIndexOf('_')), filter.scope)) continue
    if (!groups.length) {
      hits.push({ q, inExplanation: false })
      continue
    }
    const own = searchableQuestion(q)
    if (groups.every((has) => has(own))) {
      hits.push({ q, inExplanation: false })
      continue
    }
    const exp = explanations?.get(q.id)
    if (exp && groups.every((has) => has(own) || has(exp))) hits.push({ q, inExplanation: true })
  }
  return hits
}

/** 把原文切成一般文字和符合關鍵字的片段，畫面上標示用。比對規則和 searchBank 一樣（略過空白、不分全半形大小寫）。 */
export function highlight(text: string, terms: string[], abbreviations?: ReadonlySet<string>): { text: string; mark: boolean }[] {
  if (!terms.length) return [{ text, mark: false }]
  const chars = [...text]
  // 比對字串的每個字對應到原文第幾個字
  let folded = ''
  let raw = ''
  const origin: number[] = []
  const rawOrigin: number[] = []
  chars.forEach((c, i) => {
    const f = foldChar(c)
    const r = c.normalize('NFKC')
    folded += f
    raw += r
    for (let k = 0; k < f.length; k++) origin.push(i) // 以 UTF-16 單位對應，和 indexOf 回傳的位置一致
    for (let k = 0; k < r.length; k++) rawOrigin.push(i)
  })
  const marked = Array.from({ length: chars.length }, () => false)
  const mark = (from: number, to: number) => marked.fill(true, from, to + 1)
  for (const t of terms) {
    if (abbreviations?.has(t)) {
      for (const at of abbreviationAt(raw, t)) mark(rawOrigin[at], rawOrigin[at + t.length - 1])
      continue
    }
    for (let at = folded.indexOf(t); at >= 0; at = folded.indexOf(t, at + 1)) mark(origin[at], origin[at + t.length - 1])
  }
  const parts: { text: string; mark: boolean }[] = []
  chars.forEach((c, i) => {
    const last = parts[parts.length - 1]
    if (last && last.mark === marked[i]) last.text += c
    else parts.push({ text: c, mark: marked[i] })
  })
  return parts
}

// ---------- 網址 ----------
// #/bank/<範圍>[/<題號>][?q=關鍵字&s=學科&t=次主題]：範圍是 all、y113 或考卷 id。#/bank/topics 是常考排行。
// 可以把搜尋結果或某一題的網址分享出去；之後的 SEO 靜態頁也連回這裡。

export interface BankRoute {
  scope: string
  number: number | null // 只看這份考卷的這一題
  query: string
  subject: string
  topic?: string // 次主題 id（subtopics.ts），要搭配學科
  ranking?: boolean // 看常考排行（TopicRanking.tsx），其他條件不用
}

const SCOPE = /^(all|y\d{3}|\d{6}_\d)$/

export function parseBankHash(hash: string): BankRoute | null {
  const m = /^#\/bank(?:\/([^/?]+))?(?:\/(\d{1,3}))?\/?(?:\?(.*))?$/.exec(hash)
  if (!m) return null
  if (m[1] === 'topics') return { scope: 'all', number: null, query: '', subject: 'all', ranking: true }
  const scope = m[1] && SCOPE.test(m[1]) ? m[1] : 'all'
  const params = new URLSearchParams(m[3] ?? '')
  return {
    scope,
    number: m[2] && /^\d{6}_\d$/.test(scope) ? Number(m[2]) : null,
    query: params.get('q') ?? '',
    subject: params.get('s') ?? 'all',
    ...(params.get('t') && params.get('s') ? { topic: params.get('t')! } : {}),
  }
}

export function bankHash(r: BankRoute) {
  if (r.ranking) return '#/bank/topics'
  const params = new URLSearchParams()
  if (r.query.trim()) params.set('q', r.query.trim())
  if (r.subject !== 'all') params.set('s', r.subject)
  if (r.subject !== 'all' && r.topic) params.set('t', r.topic)
  const qs = params.toString()
  return `#/bank/${r.scope}${r.number !== null ? `/${r.number}` : ''}${qs ? `?${qs}` : ''}`
}
