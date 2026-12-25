// 題庫搜尋的比對與網址。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { abbreviationAt, bankHash, buildExpansions, expandTerms, fold, highlight, parseBankHash, parseQuery, searchable, searchBank, searchNotes } from './search.ts'
import { ABBREVIATIONS, NOT_PART_OF, SAME_NAMES, SPECIES } from './searchNames.ts'
import type { ExamFile, Index, Question } from './types.ts'

const q = (id: string, stem: string, options: string[], extra: Partial<Question> = {}): Question => ({
  id, number: Number(id.slice(-3)), subject: 'pharmacology', subject_status: 'range', stem,
  options: options as Question['options'], answers: ['A'], free_point: false, answer_note: null, override_reason: null,
  images: [], explanation: null, explanation_status: 'none', valid: true, issues: [], ...extra,
})

const bank = [
  q('113020_1_001', '下列何者屬於 aminoglycoside？', ['Gentamicin', 'Vancomycin', 'Penicillin', 'Aspirin']),
  q('113020_2_005', '第2天出現發燒', ['甲', '乙', '丙', '丁'], { subject: 'microbiology' }),
  q('112020_1_010', 'ＶＡＮＣＯＭＹＣＩＮ 的作用機轉', ['a', 'b', 'c', 'd']),
  q('112020_1_011', '沒出題', ['a', 'b', 'c', 'd'], { valid: false }),
]
const ids = (hits: { q: Question }[]) => hits.map((h) => h.q.id)
const g = (query: string) => expandTerms(parseQuery(query))

test('關鍵字不分大小寫、全半形，選項也搜', () => {
  const hits = searchBank(bank, { scope: 'all', subject: 'all', groups: g('vancomycin') })
  assert.deepEqual(ids(hits), ['113020_1_001', '112020_1_010'])
})

test('略過空白：「第 2 天」找得到「第2天」；多個關鍵字要同時出現', () => {
  assert.deepEqual(ids(searchBank(bank, { scope: 'all', subject: 'all', groups: g('第 2 天') })), ['113020_2_005'])
  assert.deepEqual(ids(searchBank(bank, { scope: 'all', subject: 'all', groups: g('gentamicin aspirin') })), ['113020_1_001'])
  assert.deepEqual(ids(searchBank(bank, { scope: 'all', subject: 'all', groups: g('gentamicin 發燒') })), [])
})

test('範圍：某年全部、單份考卷；學科；不列沒出題的題目', () => {
  assert.deepEqual(ids(searchBank(bank, { scope: 'y113', subject: 'all', groups: [] })), ['113020_1_001', '113020_2_005'])
  assert.deepEqual(ids(searchBank(bank, { scope: '112020_1', subject: 'all', groups: [] })), ['112020_1_010'])
  assert.deepEqual(ids(searchBank(bank, { scope: 'all', subject: 'microbiology', groups: [] })), ['113020_2_005'])
})

test('只有詳解提到的題目另外標示；關鍵字可以一半在題目、一半在詳解', () => {
  const exp = new Map([['112020_1_010', searchable('抑制細胞壁合成')], ['113020_2_005', searchable('病毒感染')]])
  const hits = searchBank(bank, { scope: 'all', subject: 'all', groups: g('細胞壁 vancomycin') }, exp)
  assert.deepEqual(hits.map((h) => [h.q.id, h.inExplanation]), [['112020_1_010', true]])
})

test('標示符合的片段，對回原文（含中間的空白、全形字）', () => {
  assert.deepEqual(highlight('與 IL-5 有關', parseQuery('與il-5')), [
    { text: '與 IL-5', mark: true },
    { text: ' 有關', mark: false },
  ])
  assert.deepEqual(highlight('ＡＢ和AB', parseQuery('ab')), [
    { text: 'ＡＢ', mark: true },
    { text: '和', mark: false },
    { text: 'AB', mark: true },
  ])
  assert.deepEqual(highlight('沒有', []), [{ text: '沒有', mark: false }])
})

test('網址來回轉換；亂打的範圍當成全部', () => {
  const r = { scope: '113020_1', number: 45, query: '抗生素', subject: 'pharmacology' }
  assert.deepEqual(parseBankHash(bankHash(r)), r)
  assert.deepEqual(parseBankHash('#/bank'), { scope: 'all', number: null, query: '', subject: 'all' })
  assert.deepEqual(parseBankHash('#/bank/y113'), { scope: 'y113', number: null, query: '', subject: 'all' })
  assert.equal(parseBankHash('#/bank/<script>')?.scope, 'all')
  assert.equal(parseBankHash('#/bank/y113/5')?.number, null) // 題號只對單份考卷有意義
  assert.equal(parseBankHash('#/other'), null)
  assert.equal(parseBankHash(''), null)
  // 次主題：要搭配學科，沒有學科的 t 不理會
  const t = { scope: 'all', number: null, query: '', subject: 'pathology', topic: 'renal_male' }
  assert.deepEqual(parseBankHash(bankHash(t)), t)
  assert.equal(bankHash(t), '#/bank/all?s=pathology&t=renal_male')
  const ranking = { scope: 'all', number: null, query: '', subject: 'all', ranking: true }
  assert.equal(bankHash(ranking), '#/bank/topics')
  assert.deepEqual(parseBankHash('#/bank/topics'), ranking)
  assert.equal(parseBankHash('#/bank/all?t=renal_male')?.topic, undefined)
})

// ---------- 同義詞與上位概念 ----------

const concepts = [
  { name: '抗生素', aliases: ['antibiotic'], includes: ['胺基醣苷'], members: ['vancomycin'] },
  { name: '胺基醣苷', aliases: ['aminoglycoside'], members: ['gentamicin'] },
  { name: '氫離子幫浦抑制劑', aliases: ['PPI'], members: ['omeprazole'] },
]
const exp = buildExpansions(concepts, [['epinephrine', '腎上腺素']])

test('上位概念：子概念的成員也找；結尾的「類」「藥」略過；別名也觸發', () => {
  assert.deepEqual(new Set(expandTerms(parseQuery('抗生素類'), exp)[0]), new Set(['抗生素類', '抗生素', 'antibiotic', 'vancomycin', '胺基糖苷', 'aminoglycoside', 'gentamicin'])) // 醣、糖當成同一個字
  assert.deepEqual(ids(searchBank(bank, { scope: 'all', subject: 'all', groups: expandTerms(parseQuery('抗生素'), exp) })), ['113020_1_001', '112020_1_010'])
  assert.ok(expandTerms(parseQuery('Antibiotic'), exp)[0].includes('gentamicin'))
})

test('短的縮寫只觸發、不拿去比對（ppi 會中 happiness）；同義詞雙向；沒有對照的字照舊', () => {
  const ppi = expandTerms(parseQuery('PPI'), exp)[0]
  assert.equal(ppi[0], 'ppi')
  assert.ok(ppi.includes('omeprazole'))
  assert.ok(!expandTerms(parseQuery('氫離子幫浦抑制劑'), exp)[0].includes('ppi'))
  assert.deepEqual(expandTerms(parseQuery('腎上腺素'), exp), [['腎上腺素', 'epinephrine']])
  assert.deepEqual(expandTerms(parseQuery('epinephrine'), exp), [['epinephrine', '腎上腺素']])
  assert.deepEqual(expandTerms(parseQuery('發燒 vancomycin'), exp), [['發燒'], ['vancomycin']])
  assert.equal(exp.labels.get('ppi'), 'PPI') // 畫面上列原本的寫法
})

// 用真的題庫和 data/search/ 的對照表抽查：該找到的找得到，常見的誤中不會發生
const data = new URL('../../data/', import.meta.url)
const readJson = <T>(path: string): T => JSON.parse(readFileSync(new URL(path, data), 'utf-8')) as T
const all = readJson<Index>('index.json').papers.flatMap((p) => readJson<ExamFile>(p.file).questions)
const real = buildExpansions(readJson<{ concepts: typeof concepts }>('search/concepts.json').concepts, readJson<{ groups: string[][] }>('search/synonyms.json').groups)
const find = (query: string) => searchBank(all, { scope: 'all', subject: 'all', groups: expandTerms(parseQuery(query), real), abbreviations: real.abbreviations }).map((h) => h.q)
const literal = (query: string) => searchBank(all, { scope: 'all', subject: 'all', groups: expandTerms(parseQuery(query)) }).map((h) => h.q)
const text = (q: Question) => [q.stem, ...q.options].join('\n').toLowerCase()

test('真實題庫：搜類別找得到只寫藥名、菌名的題目', () => {
  for (const [query, member] of [['抗生素', 'gentamicin'], ['β阻斷劑', 'propranolol'], ['革蘭氏陰性菌', 'pseudomonas'], ['線蟲', '絲蟲'], ['腎上腺素', 'epinephrine']]) {
    const found = find(query)
    assert.ok(found.length > literal(query).length, `「${query}」展開後沒有多找到題目`)
    assert.ok(found.some((q) => text(q).includes(member) && !text(q).includes(query)), `「${query}」找不到只寫 ${member} 的題目`)
  }
})

test('縮寫只找獨立的字；大小寫交界（ARBs、mRNA）和中文旁邊也算', () => {
  assert.deepEqual(abbreviationAt('ARB、ARBs，和ARB類；(ARB)', 'arb'), [0, 4, 10, 16])
  for (const text of ['carboxylase', 'Carbamoyl', 'CARBON', 'barb']) assert.deepEqual(abbreviationAt(text, 'arb'), [], text)
  assert.deepEqual(abbreviationAt('mRNA tRNA RNase', 'rna'), [1, 6])
  assert.deepEqual(abbreviationAt('CD4 CD40', 'cd4'), [0])
  const abbr = new Set(['arb'])
  assert.deepEqual(highlight('carboxylase 與 ARBs', ['arb'], abbr).filter((p) => p.mark), [{ text: 'ARB', mark: true }])
  assert.deepEqual(highlight('ＡＲＢ 類', ['arb'], abbr)[0], { text: 'ＡＲＢ', mark: true })
  const list = [q('113020_1_001', 'pyruvate carboxylase', ['a', 'b', 'c', 'd']), q('113020_1_002', '下列何者是 ARB', ['a', 'b', 'c', 'd'])]
  const filter = { scope: 'all', subject: 'all', groups: [['arb']] }
  assert.deepEqual(ids(searchBank(list, { ...filter, abbreviations: abbr })), ['113020_1_002'])
  assert.deepEqual(ids(searchBank(list, filter)), ['113020_1_001', '113020_1_002']) // 不是縮寫的字照舊找片段（mab、pril）
  // 詳解裡的也一樣
  const exp = new Map([['113020_1_001', searchable('carbon')], ['113020_1_002', searchable('x')]])
  assert.deepEqual(ids(searchBank(list, { ...filter, abbreviations: abbr }, exp)), ['113020_1_002'])
})

test('真實題庫：打縮寫不會中別的字，全名和成員照樣找得到', () => {
  for (const [abbr, noise, member] of [['ARB', /carbox|carbam/, 'losartan'], ['PPI', /capping|trapping/, 'omeprazole']] as const) {
    const found = find(abbr)
    assert.ok(found.some((x) => text(x).includes(member)), `${abbr} 找不到 ${member}`)
    const wrong = found.filter((x) => noise.test(text(x)) && !new RegExp(`\\b${abbr}`, 'i').test(text(x)) && expandTerms(parseQuery(abbr), real)[0].slice(1).every((t) => !text(x).replace(/\s/g, '').includes(t)))
    assert.deepEqual(wrong.map((x) => x.id), [], abbr)
  }
})

test('真實題庫：類別不會誤中名字相近的字', () => {
  // 展開的寫法如果有 statin 會中 nystatin、somatostatin；influenza 會中 Haemophilus influenzae；azole 會中 metronidazole。
  // 直接打 statin 本來就會中（打的字照原樣比對），這裡檢查的是類別名稱展開出來的寫法
  const nystatin = find('降血脂藥').filter((q) => /nystatin|somatostatin/.test(text(q)) && !/simvastatin|atorvastatin|atrovastatin|rosuvastatin|pravastatin|lovastatin/.test(text(q)))
  assert.deepEqual(nystatin.map((q) => q.id), [])
  const flu = find('RNA病毒').filter((q) => text(q).includes('influenzae') && !/influenza (virus|a|b)|流感|rna/.test(text(q)))
  assert.deepEqual(flu.map((q) => q.id), [])
  const azole = find('azole類抗黴菌藥').filter((q) => /metronidazole|omeprazole|albendazole/.test(text(q)) && !/conazole|clotrimazole|miconazole|抗黴菌|antifungal/.test(text(q)))
  assert.deepEqual(azole.map((q) => q.id), [])
})

test('對照表的格式：概念名稱不重複、includes 都存在、同義詞每組至少兩個', () => {
  const list = readJson<{ concepts: typeof concepts }>('search/concepts.json').concepts
  const names = list.map((c) => c.name)
  assert.equal(new Set(names).size, names.length, '概念名稱重複')
  for (const c of list) for (const i of c.includes ?? []) assert.ok(names.includes(i), `${c.name} includes 的「${i}」不存在`)
  for (const grp of readJson<{ groups: string[][] }>('search/synonyms.json').groups) assert.ok(grp.length >= 2, grp.join('/'))
})

test('真實題庫：同一個東西的不同打法，找到的題目一樣', () => {
  const same: string[][] = [
    ['Vmax', 'V_max'], ['Km', 'K_M'], ['kcat', 'k_cat'], // 下標
    ['IL2', 'IL-2', 'IL 2'], ['TNFα', 'TNF-alpha', 'TNF-α'], ['beta-blocker', 'β-blocker', 'β blockers'], ['5FU', '5-FU'], // 連字號、希臘字母
    ['Sjogren', 'Sjögren'], ['HCO3-', 'HCO₃⁻'], ['Ca2+', 'Ca²⁺'], ['Parkinson’s', "Parkinson's"], // 重音、上下標、彎引號
    ['type 2', 'type II'], ['factor 8', 'factor VIII'], ['第2型糖尿病', '第 2 型糖尿病', '第二型糖尿病', '第II型糖尿病'], // 編號
    ['腎小球', '腎絲球'], ['攝護腺', '前列腺'], ['受器', '受體'], ['腦脊髓液', '腦脊液'], ['維他命D', '維生素D', 'vitamin D'], // 譯名
    ['IgG', 'Ig G', 'immunoglobulin G', '免疫球蛋白 G'],
    ['H. pylori', 'H.pylori', 'H pylori', 'Helicobacter pylori', '幽門螺旋桿菌', '幽門桿菌'], // 學名
    ['hepatitis B', 'B型肝炎', 'B 型肝炎'], ['IVC', 'inferior vena cava', '下腔靜脈'], ['SLE', 'systemic lupus erythematosus'],
  ]
  for (const [first, ...rest] of same) {
    const expected = find(first).map((q) => q.id)
    assert.ok(expected.length > 0, `「${first}」找不到題目`)
    for (const other of rest) assert.deepEqual(find(other).map((q) => q.id), expected, `「${other}」和「${first}」不一樣`)
  }
})

test('真實題庫：打縮寫找得到只寫全名或中文的，而且不會中別的字', () => {
  // 題庫沒有一題寫 IVC、MI；改之前打 MI 會中 995 題（vitamin、aminoglycoside…）
  for (const [abbr, name, limit] of [['IVC', '下腔靜脈', 30], ['MI', '心肌梗塞', 30], ['RA', '類風濕性關節炎', 30], ['SCC', '鱗狀細胞癌', 30], ['ALS', 'amyotrophic', 10]] as const) {
    const found = find(abbr)
    assert.ok(found.some((q) => text(q).includes(name) && !new RegExp(`\\b${abbr}\\b`).test([q.stem, ...q.options].join('\n'))), `${abbr} 找不到只寫「${name}」的題目`)
    assert.ok(found.length <= limit, `${abbr} 找到 ${found.length} 題，太多了`)
  }
  assert.ok(!find('T cell receptor').some((q) => !/T\s*cell|T\s*細胞|TCR/i.test([q.stem, ...q.options].join('\n'))))
})

test('真實題庫：短的名稱不會中包含它的另一個詞', () => {
  for (const [query, noise] of [['白質', '蛋白質'], ['大腸', '大腸桿菌'], ['甲狀腺', '副甲狀腺'], ['前列腺', '前列腺素'], ['CAR-T', 'cartilage'], ['renal', 'adrenal'], ['IL-1', 'il-10']]) {
    const group = expandTerms(parseQuery(query), real).flat()
    const only = find(query).filter((q) => text(q).includes(noise) && !group.some((g) => highlight(text(q).replaceAll(noise, '　'), [g], real.abbreviations).some((p) => p.mark)))
    assert.deepEqual(only.map((q) => q.id), [], `「${query}」中了「${noise}」`)
  }
})

test('標示：上下標保留，連字號、譯名的不同寫法也標', () => {
  const marked = (t: string, query: string) => highlight(t, expandTerms(parseQuery(query), real).flat(), real.abbreviations)
  assert.deepEqual(marked('降低 V_max', 'Vmax'), [
    { text: '降低 ', mark: false },
    { text: 'V', mark: true },
    { text: 'max', mark: true, script: 'sub' },
  ])
  const words = (t: string, query: string) => marked(t, query).filter((p) => p.mark).map((p) => p.text)
  assert.deepEqual(words('IL-2 與 IL-20', 'il2'), ['IL-2'])
  assert.deepEqual(words('腎絲球腎炎', '腎小球腎炎'), ['腎絲球腎炎'])
  assert.deepEqual(words('T 細胞、成骨細胞', 'T細胞'), ['T 細胞'])
  assert.deepEqual(words('Helicobacter pylori（H. pylori）', 'H. pylori'), ['Helicobacter pylori', 'H. pylori'])
  assert.deepEqual(words('Trypanosoma cruzi', 'T. cruzi'), ['Trypanosoma cruzi']) // 不在 SPECIES 裡的也行
  // 大腸阿米巴不是大腸桿菌，直接打縮寫和打上位概念都不能中
  for (const query of ['E. coli', '大腸桿菌', '革蘭氏陰性菌']) assert.deepEqual(words('Entamoeba coli', query), [], query)
  assert.deepEqual(words('E. coli、Escherichia coli', '大腸桿菌'), ['E. coli', 'Escherichia coli'])
})

test('「也找了」：用打的字列出其他名稱，同一個名稱只列一次', () => {
  const notes = (query: string) => searchNotes(query, real).map((n) => `${n.term}→${n.names.join('、')}`)
  assert.deepEqual(notes('腎小球腎炎'), ['腎小球腎炎→腎絲球腎炎'])
  assert.deepEqual(notes('vitamin D'), ['vitamin D→維生素D'])
  assert.deepEqual(notes('radial nerve 損傷'), ['radial nerve→橈神經'])
  assert.deepEqual(notes('IVC'), ['IVC→inferior vena cava、下腔靜脈'])
  assert.deepEqual(notes('發燒的病人'), [])
  const blockers = searchNotes('β-blocker', real)[0].names
  assert.ok(!blockers.some((n) => /β-?\s?blockers?$/i.test(n)), blockers.join('、'))
})

test('名稱表：都是比對用的寫法、不重複，每組至少一個在題庫裡', () => {
  const bankText = all.map((q) => searchable([q.stem, ...q.options].join('\n')).folded).join('\n')
  const seen = new Set<string>()
  for (const group of SAME_NAMES) {
    const names = group.split('|')
    assert.ok(names.length >= 2, group)
    for (const n of names) {
      assert.equal(fold(n), n, `「${n}」要寫成比對用的樣子（${fold(n)}）`)
      assert.ok(!seen.has(n), `「${n}」重複`)
      seen.add(n)
    }
    assert.ok(names.some((n) => bankText.includes(n)), `題庫裡沒有「${group}」`)
  }
  for (const s of NOT_PART_OF) assert.match(s, /^(\([^()]+\))?[^()]+(\([^()]+\))?$/)
  for (const line of [...SPECIES.split(/[;\n]/), ...ABBREVIATIONS.split(/[;\n]/)].map((l) => l.trim()).filter(Boolean)) {
    const [first, ...names] = line.split('|')
    assert.ok(names.length > 0 && names.every(Boolean), line)
    assert.ok([first.replace('*', ''), ...names].some((n) => find(n).length > 0), `題庫裡沒有「${line}」`)
  }
})
