// 題庫抽檢：data/ 的考卷、圖片、正解 seed、詳解彼此對得起來，也沒有解析殘留。執行：npm test
// 題庫由 pipeline/build_exam.py 產生；這裡不通過時，修正走 pipeline/overrides/，不要直接改 data/。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import type { ExamFile, Index, Letter, Question } from './types.ts'
import { topicsFromData } from '../scripts/topics.ts'
import type { TopicsData } from './topics.ts'

const root = new URL('../../', import.meta.url)
const data = new URL('data/', root)
const readJson = <T>(path: string, base = data): T => JSON.parse(readFileSync(new URL(path, base), 'utf-8')) as T

const index = readJson<Index>('index.json')
const exams = index.papers.map((p) => ({ paper: p, exam: readJson<ExamFile>(p.file) }))
const questions = exams.flatMap((e) => e.exam.questions)
const byId = new Map(questions.map((q) => [q.id, q]))
const LETTERS: Letter[] = ['A', 'B', 'C', 'D']

test('index.json 列出的每份考卷都存在，題數、題號、題目 id 一致', () => {
  assert.ok(index.papers.length >= 24)
  const listed = index.papers.map((p) => p.file.replace(/^questions\//, ''))
  assert.equal(new Set(listed).size, listed.length, 'index.json 有重複的考卷')
  const onDisk = readdirSync(new URL('questions/', data)).filter((f) => f.endsWith('.json'))
  assert.deepEqual([...onDisk].sort(), [...listed].sort(), 'data/questions/ 和 index.json 的考卷不一致')
  for (const { paper, exam } of exams) {
    assert.equal(exam.exam.id, paper.id, `${paper.file} 的考卷 id`)
    assert.equal(exam.exam.paper, paper.paper, `${paper.id} 的科目`)
    // count 是可出題的題數（build_exam.py），沒出題的題目仍留在考卷裡
    assert.equal(exam.questions.length, 100, `${paper.id} 不是 100 題`)
    assert.equal(exam.questions.filter((q) => q.valid).length, paper.count, `${paper.id} 的可出題題數`)
    assert.deepEqual(exam.problems, [], `${paper.id} 有解析問題`)
    exam.questions.forEach((q, i) => {
      assert.equal(q.number, i + 1, `${paper.id} 第 ${i + 1} 題的題號`)
      assert.equal(q.id, `${paper.id}_${String(q.number).padStart(3, '0')}`, `${paper.id} 第 ${q.number} 題的 id`)
    })
  }
  assert.equal(byId.size, questions.length, '題目 id 重複')
})

test('學科區段涵蓋整份考卷，和每題的學科一致', () => {
  for (const { paper, exam } of exams) {
    const runs = paper.subject_runs ?? []
    assert.ok(runs.length > 0, `${paper.id} 沒有 subject_runs`)
    let next = 1
    for (const [from, to, subject] of runs) {
      assert.equal(from, next, `${paper.id} 的學科區段不連續`)
      assert.ok(subject in index.subjects, `${paper.id} 的學科 ${subject} 不在 subjects 裡`)
      for (const q of exam.questions.slice(from - 1, to)) assert.equal(q.subject, subject, `${q.id} 的學科`)
      next = to + 1
    }
    assert.equal(next, exam.questions.length + 1, `${paper.id} 的學科區段沒有涵蓋到最後一題`)
  }
})

// 頁首頁尾（代號：1301 頁次：8－2、背面尚有試題）、選項標記混進題幹、
// 亂碼（U+FFFD、字型私用區、控制字元、零寬字元；換行另外檢查）
const RESIDUE: [string, RegExp][] = [
  ['頁首頁尾', /代號|頁次|背面尚有|請翻頁|請接背面|第\s*\d+\s*頁|共\s*\d+\s*頁/],
  ['頁碼', /\d+\s*[－—–]\s*\d+\s*$/],
  ['選項標記', /^\s*[(（][A-DＡ-Ｄ][)）]|[(（][AＡ][)）].*[(（][BＢ][)）]/],
  ['亂碼', /[\p{Cc}\p{Cf}\p{Co}\p{Cs}\p{Zl}\p{Zp}\uFFFD]/u],
  // 字型把字錯對應到別的文字系統（11/20 抓到：113020_2 的 ①② 變成西里爾字母 ћќ、106100_2 的「令」變成曼達文），
  // 以及康熙部首這類看起來一樣、但搜尋不到的字（pipeline 的 fix_cjk 應該已經轉掉）
  ['錯對應的字', /[\u0400-\u052f\u0590-\u08ff\u0900-\u0eff\u2e80-\u2fdf\uf900-\ufaff]/u], // 西里爾、希伯來到曼達文、印度諸文到寮文、部首、相容表意字
  ['中文字之間夾拉丁字母', /\p{Script=Han}[\u00c0-\u024f]\p{Script=Han}/u],
]

function residue(text: string): string[] {
  const found = RESIDUE.filter(([, re]) => re.test(text)).map(([name]) => name)
  if (text !== text.trim()) found.push('前後空白')
  if (/\s{3,}|\n/.test(text)) found.push('連續空白或換行')
  return found
}

test('每題都有題幹和 4 個選項，沒有空字串，也沒有疑似解析殘留', () => {
  const problems: string[] = []
  for (const q of questions) {
    if (!q.valid) {
      // 沒出題的題目要寫原因（例如選項全是圖），而且只能是官方送分的題目
      assert.ok(q.issues.length > 0, `${q.id} 沒出題卻沒寫原因`)
      assert.ok(q.free_point, `${q.id} 沒出題，但不是送分題`)
      continue
    }
    assert.deepEqual(q.issues, [], `${q.id} 可出題卻有 issues`)
    assert.equal(q.options.length, 4, `${q.id} 不是 4 個選項`)
    const texts: [string, string][] = [['題幹', q.stem], ...q.options.map((o, i): [string, string] => [`選項 ${LETTERS[i]}`, o])]
    for (const [where, text] of texts) {
      if (typeof text !== 'string' || text.trim() === '') problems.push(`${q.id} ${where}是空的`)
      else for (const r of residue(text)) problems.push(`${q.id} ${where}：${r}（${JSON.stringify(text.slice(0, 40))}）`)
    }
    if (new Set(q.options).size !== 4) problems.push(`${q.id} 有重複的選項`)
  }
  assert.deepEqual(problems, [])
})

test('題目引用的圖片都在 data/images/，data/images/ 也沒有沒用到的圖', () => {
  const used = new Set<string>()
  for (const q of questions) {
    for (const img of q.images) {
      assert.match(img, new RegExp(`^images/${q.id.slice(0, -4)}/[\\w.-]+\\.(png|jpg|webp)$`), `${q.id} 的圖片路徑`)
      assert.ok(existsSync(new URL(img, data)), `${q.id} 的圖片 ${img} 不存在`)
      used.add(img)
    }
  }
  const onDisk = readdirSync(new URL('images/', data)).flatMap((dir) =>
    readdirSync(new URL(`images/${dir}/`, data)).map((f) => `images/${dir}/${f}`),
  )
  assert.deepEqual(onDisk.filter((f) => !used.has(f)), [], '沒有題目用到的圖片')
})

test('正解：格式合法，一題多解與送分題照官方', () => {
  for (const q of questions) {
    const { answers } = q
    assert.ok(answers.length >= 1, `${q.id} 沒有正解`)
    assert.ok(answers.every((a) => LETTERS.includes(a)), `${q.id} 的正解不在 A–D：${answers}`)
    assert.deepEqual(answers, LETTERS.filter((l) => answers.includes(l)), `${q.id} 的正解要依序且不重複`)
    if (q.free_point) {
      // 一律給分：四個都算對，並附上更正答案的說明（「一律給分」「除未作答者不給分外，其餘均給分」或 105 年的「答Ａ、Ｂ、Ｃ、Ｄ給分」）
      assert.deepEqual(answers, LETTERS, `${q.id} 送分題的正解要是 A–D`)
      assert.match(q.answer_note ?? '', /一律給分|均給分|Ａ、Ｂ、Ｃ、Ｄ給分/, `${q.id} 送分題沒有說明`)
    } else if (answers.length > 1) {
      // 一題多解：2–3 個正解，並附上更正答案的說明（四個都對應該是送分題）
      assert.ok(answers.length <= 3, `${q.id} 四個都對卻不是送分題`)
      assert.match(q.answer_note ?? '', /給分/, `${q.id} 一題多解沒有說明`)
      for (const a of answers) assert.ok(q.answer_note!.includes(String.fromCharCode(a.charCodeAt(0) + 0xfee0)) || q.answer_note!.includes(a), `${q.id} 的說明沒提到 ${a}`)
    } else if (q.answer_note !== null) {
      // 更正成另一個答案（例：107100_2_032 原本 C，「第32題答Ｄ給分」）：說明要提到更正後的答案
      const [a] = answers
      assert.ok(q.answer_note.includes(String.fromCharCode(a.charCodeAt(0) + 0xfee0)) || q.answer_note.includes(a), `${q.id} 的更正說明沒提到 ${a}`)
    }
  }
})

test('正解 seed 的題目和 data/questions/ 一一對應，正解一致', () => {
  const file = readdirSync(new URL('supabase/seed/', root)).find((f) => f.endsWith('.sql')) // 檔名帶內容雜湊
  const sql = readFileSync(new URL(`supabase/seed/${file}`, root), 'utf-8')
  const rows = [...sql.matchAll(/^\('(\w+)', '\{([A-D,]*)\}', (true|false)\),?$/gm)]
  const declared = Number(/^-- (\d+) 題$/m.exec(sql)?.[1])
  assert.equal(rows.length, declared, 'seed 的列數和開頭註明的題數不同（格式可能跑掉了）')
  const keys = new Map<string, { answers: string[]; free: boolean }>()
  for (const [, id, answers, free] of rows) {
    assert.ok(!keys.has(id), `seed 裡 ${id} 重複`)
    keys.set(id, { answers: answers.split(','), free: free === 'true' })
  }
  // export_keys.py：沒出題的題目不匯出，但官方送分的要匯出
  const expected = questions.filter((q) => q.valid || q.free_point)
  assert.deepEqual([...keys.keys()].sort(), expected.map((q) => q.id).sort(), 'seed 和題庫的題目不一致，請重跑 pipeline/export_keys.py')
  for (const q of expected) {
    const k = keys.get(q.id)!
    assert.deepEqual(k.answers, q.answers, `${q.id} 的正解和題庫不同，請重跑 pipeline/export_keys.py`)
    assert.equal(k.free, q.free_point, `${q.id} 的送分標記和題庫不同`)
  }
})

test('data/explanations/ 的題號都對得到可出題的題目，詳解寫的答案和正解一致', () => {
  const files = readdirSync(new URL('explanations/', data)).filter((f) => f.endsWith('.json'))
  assert.ok(files.length > 0)
  const papers = new Set(index.papers.map((p) => p.id))
  const levels = new Set(['checked', 'terms', 'conflict', 'unchecked'])
  for (const f of files) {
    const paper = f.replace(/\.json$/, '')
    assert.ok(papers.has(paper), `${f} 不在 index.json 的考卷裡`)
    type Item = { text: string; level: string; terms?: { en: string; correct?: string }[] }
    const file = readJson<{ questions: Record<string, Item> }>(`explanations/${f}`)
    for (const [num, e] of Object.entries(file.questions)) {
      assert.match(num, /^[1-9]\d*$/, `${f} 的題號 ${num}`)
      const q: Question | undefined = byId.get(`${paper}_${num.padStart(3, '0')}`)
      assert.ok(q, `${f} 第 ${num} 題不在題庫裡`)
      assert.ok(q.valid, `${q.id} 沒出題卻有詳解`)
      assert.ok(levels.has(e.level), `${q.id} 詳解的分級 ${e.level}`)
      assert.ok(e.text.trim().length > 0, `${q.id} 詳解是空的`)
      // 名詞提示：「名詞可能有誤」一定有提示、「已比對」一定沒有；同一題同一個英文只列一次（畫面上拿 en 當 key）
      const terms = e.terms ?? []
      if (e.level === 'terms') assert.ok(terms.length > 0, `${q.id} 標成名詞可能有誤，卻沒有列出名詞`)
      if (e.level === 'checked') assert.equal(terms.length, 0, `${q.id} 標成已比對，卻有名詞提示`)
      assert.equal(new Set(terms.map((t) => t.en.toLowerCase())).size, terms.length, `${q.id} 的名詞提示重複`)
      for (const t of terms) assert.ok(t.en && t.correct !== '', `${q.id} 的名詞提示有空的欄位`)
      // 第一行是「**答案：D**」或「**答案：（D）**」，一題多解會列好幾個
      const head = /^\*\*答案：([^*\n]+)\*\*/.exec(e.text)
      assert.ok(head, `${q.id} 詳解沒有答案那行`)
      assert.deepEqual([...new Set(head[1].match(/[A-D]/g))].sort(), q.answers, `${q.id} 詳解的答案和正解不同`)
      // 模型把思考過程一起寫進來的話，會有第二份答案、整行英文或 </think>（12/25 有 6 篇這樣上線過）
      assert.equal(e.text.split('**答案').length, 2, `${q.id} 詳解裡有兩份答案`)
      const leftover = e.text.split('\n').find((l) => /<\/?think|count check/i.test(l) || (l.length > 40 && !/\p{Script=Han}/u.test(l)))
      assert.equal(leftover, undefined, `${q.id} 詳解裡有生成過程的殘留`)
      assert.doesNotMatch(e.text, /\$[^$\n]+\$|\\[A-Za-z]/, `${q.id} 詳解裡有 LaTeX（export_web.py 的 plain_math）`)
      assert.doesNotMatch(e.text, /[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}\p{Script=Cyrillic}\ufffd]/u, `${q.id} 詳解裡有別的文字系統的字`)
    }
  }
})

test('data/subtopics.json：每份考卷長度對、次主題都在那一科的清單裡、可出題的題目都有分類', () => {
  if (!existsSync(new URL('subtopics.json', data))) return // 還沒跑分類（pipeline/explain/classify.py）
  const sub = readJson<{ subjects: Record<string, { id: string }[]>; papers: Record<string, string[]> }>('subtopics.json')
  const taxonomy = readJson<{ subjects: Record<string, { id: string }[]> }>('pipeline/subtopics.json', root)
  assert.deepEqual(
    Object.fromEntries(Object.entries(sub.subjects).map(([s, l]) => [s, l.map((x) => x.id)])),
    Object.fromEntries(Object.entries(taxonomy.subjects).map(([s, l]) => [s, l.map((x) => x.id)])),
    'data/subtopics.json 的分類表和 pipeline/subtopics.json 不同，要重新匯出',
  )
  assert.deepEqual(Object.keys(sub.papers).sort(), index.papers.map((p) => p.id).sort())
  const missing: string[] = []
  for (const { paper, exam } of exams) {
    const row = sub.papers[paper.id]
    assert.equal(row.length, exam.questions.length, `${paper.id} 的次主題數和題數不同`)
    exam.questions.forEach((q, i) => {
      if (!row[i]) {
        if (q.valid) missing.push(q.id)
        return
      }
      assert.ok(q.subject && sub.subjects[q.subject]?.some((s) => s.id === row[i]), `${q.id} 的次主題 ${row[i]} 不在 ${q.subject} 的清單裡`)
    })
  }
  assert.deepEqual(missing.slice(0, 5), [], `${missing.length} 題還沒分類`)
})

test('常考排行 data/topics.json 和題庫、次主題、搜尋分類一致（不一致就跑 npm --prefix web run topics）', () => {
  assert.deepEqual(readJson<TopicsData>('topics.json'), JSON.parse(JSON.stringify(topicsFromData())))
})
