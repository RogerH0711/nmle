// 題庫瀏覽與搜尋的比對（不依賴瀏覽器環境，方便測試）。做法見 docs/design.md「題庫瀏覽與搜尋」。
import { plainScripts, splitScripts, type Piece } from './scriptText.ts'
import { ABBREVIATIONS, GREEK, LETTER_NAMES, NOT_PART_OF, SAME_CHAR, SAME_NAMES, SPECIES } from './searchNames.ts'
import type { Question } from './types'

// ---------- 比對形式 ----------
// raw：全形轉半形、拿掉重音符號（Sjögren → Sjogren）、同一個字的不同寫法換成同一個，保留大小寫和空白。
// folded：raw 再轉小寫、去掉空白。考卷有的在中文和英數字之間留空格、有的沒有（「第 2 天」「第2天」），去掉才找得到兩種寫法。

const plain = new Map<string, string>()
function plainChar(c: string) {
  let p = plain.get(c)
  if (p === undefined) {
    p = SAME_CHAR[c] ?? [...c.normalize('NFKD').replace(/\p{M}/gu, '')].map((d) => SAME_CHAR[d] ?? d).join('')
    plain.set(c, p)
  }
  return p
}

// 英數字和大部分的漢字不用轉。只逐字轉這些，比全部逐字快四倍（題庫有 60 萬字）
const variants = Object.keys(SAME_CHAR).filter((c) => /[\u4e00-\u9fff]/.test(c))
const SPECIAL = new RegExp(`[^\\s!-~\\u4e00-\\u9fff]|[${variants.join('')}]`, 'gu')

/** 拿來比對的文字：folded 給一般的字，raw 給要看前後是不是獨立的字的（縮寫、數字） */
export interface Searchable {
  folded: string
  raw: string
}

export function searchable(text: string): Searchable {
  const raw = plainScripts(text).replace(SPECIAL, plainChar)
  return { raw, folded: raw.replace(/\s+/g, '').toLowerCase() }
}

export const fold = (text: string) => searchable(text).folded

/** 用空白分開；「第 2 型」這種編號前後的空白不算 */
const words = (query: string) => query.replace(/第\s+(?=[\dIVX一二三四五六七八九十])/gi, '第').replace(/(第[\dIVX一二三四五六七八九十]+)\s+/gi, '$1').split(/\s+/).filter(Boolean)

/** 搜尋框的字：空白分開的每一段都要出現（AND） */
export const parseQuery = (query: string): string[] => words(query).map(fold).filter(Boolean)

// ---------- 同一個東西的不同寫法 ----------
// 一個關鍵字會轉成正規表示式，把可以互換的寫法都放進去：腎小球 → (?:腎絲球|腎小球)、il2 → il-?2、beta-blocker → (?:β|beta)-?blocker

const ROMAN = ['', 'i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x', 'xi', 'xii', 'xiii']
const CHINESE = '〇一二三四五六七八九十'
const GREEK_NAME = Object.fromEntries(Object.entries(GREEK).map(([name, letter]) => [letter, name]))

const groupOf = new Map<string, string[]>() // 名稱 → 整組，第一個當作對照表的鍵
for (const line of SAME_NAMES) for (const n of line.split('|')) groupOf.set(n, line.split('|'))
const namesByFirst = new Map<string, string[]>() // 第一個字 → 這個字開頭的名稱和希臘字母，長的在前
for (const n of [...groupOf.keys(), ...Object.keys(GREEK)]) {
  namesByFirst.set(n[0], [...(namesByFirst.get(n[0]) ?? []), n].sort((a, b) => b.length - a.length))
}

/** 關鍵字拆成一段一段：name 是名詞表裡的名稱，no 是「第」後面的編號，greek 是希臘字母或它的英文念法，其他的一次一個字 */
interface Part {
  text: string
  name?: string[]
  no?: string
  greek?: string
}
function parts(term: string): Part[] {
  const list: Part[] = []
  for (let i = 0; i < term.length; i += list[list.length - 1].text.length) {
    const c = term[i]
    // 開啟題庫時要拆幾千個名稱：先用第一個字查，比一個很長的正規表示式快得多
    const name = namesByFirst.get(c)?.find((n) => term.startsWith(n, i))
    const no = c === '第' ? /^第(\d{1,2}|[一二三四五六七八九十]|x?i{1,3}|iv|vi{0,3}|ix)/.exec(term.slice(i, i + 5)) : null
    if (name) list.push(GREEK[name] ? { text: name, greek: GREEK[name] } : { text: name, name: groupOf.get(name) })
    else if (no) list.push({ text: no[0], no: no[1] })
    else list.push(c >= 'α' && c <= 'ω' ? { text: c, greek: c } : { text: c })
  }
  return list
}

const escaped = (c: string) => c.replace(/[\\^$.*+?()[\]{}|]/, '\\$&')

/** 編號的三種寫法（第2型、第二型、第II型）；後面還接著數字的不算（第 2 不是第 20） */
function numeral(text: string) {
  const n = [Number(text), CHINESE.indexOf(text), ROMAN.indexOf(text)].find((x) => x > 0)
  if (!n || n > 10) return `${text}(?![0-9])`
  return `(?:${n}(?![0-9])|${CHINESE[n]}(?![${CHINESE}])|${ROMAN[n]}(?![ivx]))`
}

/** 關鍵字的正規表示式。gap：每個字之間可以有什麼（比對 raw 時要容許空白） */
function source(term: string, gap = ''): string {
  const out: string[] = []
  let before = ''
  let i = 0
  for (const { text, name, no, greek } of parts(term)) {
    const kind = greek ? 'greek' : /^[a-z]$/.test(text) ? 'latin' : /^\d$/.test(text) ? 'digit' : ''
    // 字母、數字、希臘字母交界的連字號可有可無：IL2 和 IL-2、TNFα 和 TNF-α、5FU 和 5-FU
    if (before && kind && before !== kind) out.push('-?')
    before = kind
    if (name) out.push(`(?:${name.join('|')})`)
    else if (no) out.push(`第${gap}${numeral(no)}`)
    else if (greek) out.push(GREEK_NAME[greek] ? `(?:${greek}|${GREEK_NAME[greek]})` : greek)
    else if (text === '-') out.push(i > 0 && i < term.length - 1 ? '-?' : '-') // 結尾的是離子（Cl-），要有
    else out.push(escaped(text))
    i += text.length
  }
  return out.join(gap)
}

/** 打單數或複數都找得到：antibodies 和 antibody、cells 和 cell（單數加 s 的不用列，找單數就找得到）；Alzheimer's 也找 Alzheimer disease */
function inflected(term: string): string[] {
  const swap = (re: RegExp, end: string) => (re.test(term) ? [term.replace(re, `$1${end}`)] : null)
  return (
    swap(/([a-z]{3})'s$/, '') ??
    swap(/([a-z]{3})ies$/, 'y') ??
    swap(/([a-z]{3}[b-df-hj-np-tv-z])y$/, 'ies') ??
    swap(/([a-z]{2}(?:us|ss|x|ch|sh))es$/, '') ??
    swap(/([a-z]{3}[b-df-hj-np-rtv-ze])s$/, '') ??
    []
  )
}

// 單獨的英文字母（屬名縮寫有句點：H. pylori）、數字、羅馬數字：T 細胞、vitamin D、type II、第 2 天
const LONE = /^(?:[a-z]\.|[a-zα-ω]|\d{1,2}|i{2,3}|iv|vi{1,3}|ix|xi{1,3})$/

/** 一個寫法怎麼比對。先用 fast 在 folded 裡找；有 exact 或是縮寫的，再到 raw 確認是獨立的字 */
interface Rule {
  fast: string
  exact?: string // 第 1 組是前面的邊界，不算在符合的範圍裡
  abbreviation?: string
}

/** 兩個字中間有空白的寫法（「t 細胞」「type ii」）：其中一個是單獨的字母或數字，要連在一起、而且是獨立的字 */
function pairRule(a: string, b: string): Rule {
  // H. pylori：屬名寫全名（Helicobacter pylori）的也算
  if (/^[a-z]\.$/.test(a)) return { fast: source(b), exact: `(^|[^a-z])${a[0]}[a-z]*\\.?\\s*${source(b, '\\s*')}` }
  const letter = (t: string) => /^[a-z]$/.test(t)
  const digit = (t: string) => /^\d+$/.test(t)
  const n = digit(b) ? Number(b) : ROMAN.indexOf(b)
  // 英文字後面的編號，阿拉伯數字和羅馬數字都找：type 2 和 type II、factor 8 和 factor VIII
  const both = n >= 1 && n < ROMAN.length && /[a-z]{3}$/.test(a)
  const left = letter(a) ? `(^|[^a-z])${a}` : digit(a) ? `(^|[^0-9.])${a}` : `()${source(a, '\\s*')}`
  const right = both ? `(?:${n}(?![0-9])|${ROMAN[n]}(?![a-z]))` : letter(b) ? `${b}(?![a-z])` : digit(b) ? `${b}(?![0-9])` : source(b, '\\s*')
  return { fast: `${source(a)}[-.]?${both ? `(?:${n}|${ROMAN[n]})` : source(b)}`, exact: `${left}[\\s.-]*${right}` }
}

// 名稱 → [前面不能接的字, 後面不能接的字]
const notPartOf = new Map(NOT_PART_OF.map((s) => {
  const [, before = '', name, after = ''] = /^(?:\((.+?)\))?(.+?)(?:\((.+)\))?$/.exec(s)!
  return [name, [before, after]]
}))

/** 只找獨立的字：對照表裡的縮寫，和兩個字母以內的（NK、GI，當成片段找的話幾乎每題都有） */
const isAbbreviation = (term: string, abbreviations?: ReadonlySet<string>) => !!abbreviations?.has(term) || /^[a-z]{1,2}$/.test(term)

function ruleOf(entry: string, abbreviations?: ReadonlySet<string>): Rule {
  const [a, b] = entry.split(' ')
  if (b) return pairRule(a, b)
  if (entry === 'mu') return { fast: 'μ|mu', exact: '(^|[^a-z])(?:μ|mu)(?![a-z])' }
  // 單獨一個字母不套用縮寫的規則：大小寫交界也算的話，Blood 會被當成有獨立的 b
  if (/^[a-z]$/.test(entry)) return { fast: entry, exact: `(^|[^a-z])${entry}(?![a-z])` }
  const [before, after] = notPartOf.get(entry) ?? []
  const end = after ? `(?![${after}])` : ''
  if (isAbbreviation(entry, abbreviations)) return end ? { fast: entry + end, exact: `(^|[^a-z])${entry}(?![a-z${after}])` } : { fast: escaped(entry), abbreviation: entry }
  if (before) return { fast: source(entry) + end, exact: `(^|[^${before}])${source(entry, '\\s*')}${end}` }
  if (after) return { fast: source(entry) + end }
  // 連字號可有可無，太短的要是獨立的字：CAR-T 不要中 cartilage、Ara-C 不要中 arachnoid
  if (/^[a-z]+(-[a-z]+)+$/.test(entry) && entry.length <= 6) return { fast: source(entry), exact: `(^|[^a-z])${source(entry)}(?![a-z])` }
  const [starts, ends] = [/^\d/.test(entry), /\d$/.test(entry)]
  // 頭尾是數字的要是完整的數字：IL-1 不要中 IL-10、CD4 不要中 CD45，但「PaCO2 40 mmHg」要找得到（去掉空白會黏在一起，所以看 raw）
  if (starts || ends) return { fast: source(entry), exact: `${starts ? '(^|[^0-9.])' : '()'}${source(entry, '\\s*')}${ends ? '(?![0-9])' : ''}` }
  return { fast: source(entry) }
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
  table: Map<string, string[]> // 鍵（keyForm）→ 也要找的其他寫法
  abbreviations: Set<string> // 對照表裡的英文縮寫（arb、ppi）：打這些字時只找獨立的字，見 abbreviationAt
  labels: Map<string, string> // 比對用的寫法 → 原本的寫法，畫面上列「也找了哪些」用
}

/**
 * 對照表的鍵。不同寫法要對到同一個：攝護腺 → 前列腺、beta-blockers → βblocker；
 * 概念名稱結尾的「類」「藥」「藥物」略過，抗生素類、抗瘧藥都對得到。
 */
function keyForm(folded: string) {
  let key = ''
  for (const { text, name, greek } of parts(folded.includes("'") ? folded.replace(/'s/g, '') : folded)) {
    if (text !== '-' && text !== '.') key += name?.[0] ?? greek ?? text
  }
  if (key.endsWith('s')) return key.replace(/([a-z]{3})ies$/, '$1y').replace(/([a-z]{3}[b-df-hj-np-rtv-ze])s$/, '$1')
  return key.replace(/(藥物|藥|類)+$/, '') || folded
}

/** 名稱頭尾是單獨字母的（T cell、protein kinase A）留著那個空白，比對時才知道要看邊界；其他的去掉空白 */
function entryOf(name: string) {
  if (!/\s/.test(name)) return fold(name)
  const [first, ...rest] = parseQuery(name)
  if (!rest.length) return first
  if (LONE.test(first)) return `${first} ${rest.join('')}`
  const last = rest.pop()!
  return [first, ...rest].join('') + (LONE.test(last) ? ' ' : '') + last
}

// 五個字以內的英數字（PPI、TCA、5-FU）當成別的字展開出來的寫法時，只拿來觸發，不拿去比對內文：子字串比對又略過空白，
// 「ppi」會中 happiness、「tca」會中 TCA cycle
export const isShortTerm = (folded: string) => /^[\x21-\x7e]{1,4}$/.test(folded)

export function buildExpansions(concepts: Concept[], synonyms: string[][]): Expansions {
  const work = expansionSteps(concepts, synonyms)
  let step = work.next()
  while (!step.done) step = work.next()
  return step.value
}

/** 建對照表，每整理完一組名稱停一下，畫面上用 inSlices 分段做：四千多個名稱一次做完，慢手機要卡 0.3 秒 */
export function* expansionSteps(concepts: Concept[], synonyms: string[][]): Generator<void, Expansions> {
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
  const abbreviations = new Set<string>()
  // 同一個藥名會出現在好幾個上層的分類裡，每個名稱只整理一次
  const seen = new Map<string, { entry: string; key: string }>()
  const prepare = (name: string) => {
    let p = seen.get(name)
    if (!p) {
      // 表裡的屬名縮寫照字面找（去掉句點，見 pairRule）：E. coli 展開屬名的話會中大腸阿米巴（Entamoeba coli）
      const entry = entryOf(name).replace(/^([a-z])\. /, '$1 ')
      const folded = entry.replace(' ', '')
      seen.set(name, (p = { entry, key: keyForm(folded) }))
      if (!labels.has(entry)) labels.set(entry, name)
    }
    return p
  }
  // abbreviation：這個縮寫也拿去比對內文（只找獨立的字）
  const add = (keys: string[], alternatives: string[], abbreviation?: string) => {
    const alts = alternatives.map((name) => prepare(name).entry).filter((a) => !isShortTerm(a) || a === abbreviation)
    for (const k of keys) {
      const { entry, key } = prepare(k)
      if (isShortTerm(entry) && /[a-z]/.test(entry)) abbreviations.add(entry)
      const set = table.get(key) ?? new Set<string>()
      alts.forEach((a) => set.add(a))
      table.set(key, set)
    }
  }
  for (const group of LETTER_NAMES) add(group, group)
  const lines = (table: string) => table.split(/[;\n]/).map((l) => l.trim().split('|')).filter((l) => l.length > 1)
  for (const names of lines(SPECIES)) {
    const all = [...names, names[0].replace(/^(\w)\w+/, '$1.')] // 有的題目只寫 E. coli
    add(all, all)
    yield
  }
  for (const [short, ...names] of lines(ABBREVIATIONS)) {
    const abbr = short.replace('*', '')
    add([abbr, ...names], [abbr, ...names], abbr === short ? fold(abbr) : undefined)
    yield
  }
  for (const c of concepts) {
    add([c.name, ...(c.aliases ?? [])], names(c))
    yield
  }
  for (const group of synonyms) {
    add(group, group)
    yield
  }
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
 * 對照表裡找得到的關鍵字：幾個連起來是一個名稱的（radial nerve ↔ 橈神經，長的優先），以及每一個單獨的。
 * 兩種都要：只看片語的話，「botulinum toxin」會漏掉寫「Clostridium botulinum 的毒素」的題目。
 */
function lookup(terms: string[], expansions?: Expansions) {
  const found: { from: number; to: number; names: string[] }[] = []
  const names = (from: number, to: number) => expansions?.table.get(keyForm(terms.slice(from, to + 1).join('')))
  for (let from = 0; from < terms.length - 1; from++) {
    for (let to = terms.length - 1; to > from; to--) {
      const list = names(from, to)
      if (!list) continue
      found.push({ from, to, names: list })
      from = to
      break
    }
  }
  terms.forEach((_, i) => {
    const list = names(i, i)
    if (list) found.push({ from: i, to: i, names: list })
  })
  return found
}

/**
 * 每個關鍵字展開成一組可以互相取代的寫法（第一個是原本打的字）；沒有對照表就只有自己。
 * 組和組之間是 AND，組內是 OR。幾個字合起來是一個名稱時，它的其他寫法放進每個字的組：
 * （radial 或 橈神經）而且（nerve 或 橈神經），等於「兩個字都出現，或出現橈神經」。
 */
export function expandTerms(terms: string[], expansions?: Expansions): string[][] {
  const found = lookup(terms, expansions)
  const genus = (i: number) => /^[a-z]\.$/.test(terms[i] ?? '') && i < terms.length - 1
  const groups = terms.map((t, i) => {
    // 屬名縮寫和後面的種名是一個名稱，種名不單獨找。對照表有的照表找，E. coli 才不會中大腸阿米巴（Entamoeba coli）
    const from = genus(i) ? i : genus(i - 1) ? i - 1 : -1
    if (from >= 0) return [`${found.some((f) => f.from === from && f.to > from) ? terms[from][0] : terms[from]} ${terms[from + 1]}`]
    if (terms.length === 1 || !LONE.test(t)) return [t, ...inflected(t)]
    if (t.endsWith('.')) return [t]
    // 單獨的字母、數字幾乎每題都有，要連著前面或後面的字：「T 細胞」「vitamin D」
    return [...(i > 0 ? [`${terms[i - 1]} ${t}`] : []), ...(i < terms.length - 1 ? [`${t} ${terms[i + 1]}`] : [])]
  })
  for (const { from, to, names } of found)
    for (let i = from; i <= to; i++) {
      // 已經包含原字的寫法不用另外找，找原字就找得到。縮寫除外：amyotrophic lateral sclerosis 裡面有 als，但不是獨立的字
      const typed = groups[i][0] === terms[i] && !isAbbreviation(terms[i], expansions?.abbreviations) ? terms[i] : null
      groups[i].push(...names.filter((n) => !groups[i].includes(n) && !(typed && n.includes(typed))))
    }
  return groups
}

/** 關鍵字裡的名詞換成別的寫法：腎小球腎炎 → 腎絲球腎炎。包含打的字的（接受器）不用列，找「受器」就找得到 */
function otherWritings(term: string) {
  const found = parts(term).find((p) => p.name)
  if (!found) return []
  const { text, name = [] } = found
  return name.filter((n) => !n.includes(text) && !name.some((m) => m !== n && n.includes(m))).map((n) => term.replace(text, n))
}

/** 除了打的字還找了哪些名稱，畫面上要列出來，不然會疑惑為什麼有的題目沒有這個字 */
export function searchNotes(query: string, expansions?: Expansions): { term: string; names: string[] }[] {
  const typed = words(query).filter(fold)
  const terms = typed.map(fold)
  // 幾個字合起來是一個名稱的只列那個名稱（vitamin D → 維生素D，不用再列 vitamin → 維生素）
  const found = lookup(terms, expansions).filter((f, _, all) => !all.some((g) => g.to - g.from > f.to - f.from && g.from <= f.from && f.to <= g.to))
  for (const i of terms.keys()) if (!found.some((f) => f.from <= i && i <= f.to)) found.push({ from: i, to: i, names: [] })
  return found
    .sort((a, b) => a.from - b.from)
    .map(({ from, to, names }) => {
      const term = typed.slice(from, to + 1).join(' ')
      // 只差連字號、單複數的（β-blockers）只列一個，和打的字一樣的不列
      const seen = [keyForm(terms.slice(from, to + 1).join(''))]
      const others = names.map((n) => expansions?.labels.get(n) ?? n).filter((n) => {
        const key = keyForm(fold(n))
        if (key.includes(seen[0]) || seen.includes(key)) return false
        seen.push(key)
        return true
      })
      return { term, names: [...(from === to ? otherWritings(term) : []), ...others] }
    })
    .filter((n) => n.names.length > 0)
}

// ---------- 篩選 ----------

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

// 題幹加選項，每題只算一次（搜尋框每打一個字都會重新篩）
const cache = new WeakMap<Question, Searchable>()
function searchableQuestion(q: Question) {
  let s = cache.get(q)
  if (s === undefined) cache.set(q, (s = searchable([q.stem, ...q.options].join('\n'))))
  return s
}

/** 分段做慢的工作，每段約 5 毫秒，中間讓瀏覽器處理輸入和畫面。做完呼叫 done；回傳取消用的函式 */
export function inSlices<T>(work: Generator<void, T>, done?: (result: T) => void): () => void {
  const slice = () => {
    const until = performance.now() + 5
    let step = work.next()
    while (!step.done && performance.now() < until) step = work.next()
    if (step.done) done?.(step.value)
    else timer = setTimeout(slice)
  }
  let timer = setTimeout(slice)
  return () => clearTimeout(timer)
}

/** 題庫載好後先把比對用的文字整理好（配合 inSlices）：等第一次打字才整理 4,200 題的話，慢的手機會卡住快半秒 */
export function* prepareSearch(questions: Question[]): Generator<void, void> {
  for (const q of questions) {
    searchableQuestion(q)
    yield
  }
}

/**
 * 一組寫法有沒有任何一個出現。寫法多的時候（「抗生素」會展開成 155 個藥名）合成一個正規表示式，比一個一個找快十倍；
 * 要確認邊界的先用 folded 篩（快），再到 raw 看是不是獨立的字。
 */
function matcher(group: string[], abbreviations?: ReadonlySet<string>): (s: Searchable) => boolean {
  const rules = group.map((entry) => ruleOf(entry, abbreviations))
  const simple = rules.filter((r) => !r.exact && !r.abbreviation).map((r) => r.fast)
  const any = simple.length ? new RegExp(simple.join('|')) : null
  const strict = rules.flatMap((r) => {
    const { exact, abbreviation } = r
    if (abbreviation) return [{ fast: new RegExp(r.fast), found: (raw: string) => abbreviationAt(raw, abbreviation).length > 0 }]
    if (!exact) return []
    const re = new RegExp(exact, 'i')
    return [{ fast: new RegExp(r.fast), found: (raw: string) => re.test(raw) }]
  })
  return (s) => !!any?.test(s.folded) || strict.some((r) => r.fast.test(s.folded) && r.found(s.raw))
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

// ---------- 標示 ----------

export interface MarkedPiece extends Piece {
  mark: boolean
}

/**
 * 回傳把原文切成一般文字和符合關鍵字的片段的函式，畫面上標示用。比對規則和 searchBank 一樣。
 * 先把正規表示式準備好：一個畫面有上百段文字，「抗生素」又有 155 個寫法，每段都重新準備會卡。
 */
export function highlighter(terms: string[], abbreviations?: ReadonlySet<string>): (text: string) => MarkedPiece[] {
  const rules = terms.map((t) => ruleOf(t, abbreviations))
  const simple = rules.filter((r) => !r.exact && !r.abbreviation).map((r) => r.fast)
  const fast = simple.length ? new RegExp(simple.join('|'), 'g') : null
  const exact = rules.flatMap((r) => (r.exact ? [new RegExp(r.exact, 'gi')] : []))
  const short = rules.flatMap((r) => r.abbreviation ?? [])

  return (text) => {
    const pieces = splitScripts(text)
    if (!terms.length) return pieces.map((p) => ({ ...p, mark: false }))
    const chars = pieces.flatMap((p) => [...p.text].map((c) => ({ c, script: p.script, mark: false })))
    // 比對字串的每個字對應到原文第幾個字
    let folded = ''
    let raw = ''
    const origin: number[] = []
    const rawOrigin: number[] = []
    chars.forEach(({ c }, i) => {
      const r = /\s/.test(c) ? c : plainChar(c)
      const f = /\s/.test(c) ? '' : r.toLowerCase()
      raw += r
      folded += f
      for (let k = 0; k < r.length; k++) rawOrigin.push(i) // 以 UTF-16 單位對應，和比對回傳的位置一致
      for (let k = 0; k < f.length; k++) origin.push(i)
    })
    const mark = (from: number, to: number) => {
      for (let i = from; i <= to; i++) chars[i].mark = true
    }
    if (fast) for (const m of folded.matchAll(fast)) mark(origin[m.index], origin[m.index + m[0].length - 1])
    for (const re of exact)
      for (const m of raw.matchAll(re)) mark(rawOrigin[m.index + m[1].length], rawOrigin[m.index + m[0].length - 1])
    for (const t of short) for (const at of abbreviationAt(raw, t)) mark(rawOrigin[at], rawOrigin[at + t.length - 1])

    const parts: MarkedPiece[] = []
    for (const { c, script, mark } of chars) {
      const last = parts[parts.length - 1]
      if (last && last.mark === mark && last.script === script) last.text += c
      else parts.push(script ? { text: c, mark, script } : { text: c, mark })
    }
    return parts
  }
}

export const highlight = (text: string, terms: string[], abbreviations?: ReadonlySet<string>) => highlighter(terms, abbreviations)(text)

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
