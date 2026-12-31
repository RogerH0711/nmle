// SEO 靜態頁的 HTML。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ABOUT_PATH, aboutPage, notFoundPage, oldPathPage, paperPage, questionPage, questionPath, robots, sitemap, topicsPage } from './staticPages.ts'
import { SITE } from './site.ts'
import type { ExamFile, Index, PaperInfo, Question } from './types.ts'

const index: Index = { subjects: { pharmacology: '藥理學' }, papers: [] }
const paper: PaperInfo = { id: '113020_1', year: 113, session: 1, paper: '醫學(一)', file: 'questions/113020_1.json', count: 2 }
const q = (n: number, extra: Partial<Question> = {}): Question => ({
  id: `113020_1_${String(n).padStart(3, '0')}`, number: n, subject: 'pharmacology', subject_status: 'range',
  stem: '下列何者<script>alert(1)</script>正確？', options: ['甲 & 乙', '"丙"', '丁', '戊'], answers: ['B'],
  free_point: false, answer_note: null, override_reason: null, images: ['images/113020_1_045.png'],
  explanation: null, explanation_status: 'none', valid: true, issues: [], ...extra,
})

test('題目頁：內容跳脫、相對路徑回到網站根目錄、正解和詳解收在 details 裡', () => {
  const exp = { model: 'Qwen', questions: { '1': { text: '**答案：B**\n\n**關鍵觀念**\n<b>粗</b>**重點**', level: 'checked' as const } } }
  const html = questionPage(q(1), paper, index, exp, undefined, q(2))
  assert.equal(questionPath(q(1)), 'q/113020_1/1.html')
  assert.ok(!html.includes('<script>alert'), '題幹沒有跳脫')
  assert.ok(html.includes('&lt;script&gt;'))
  assert.ok(html.includes('甲 &amp; 乙') && html.includes('&quot;丙&quot;'))
  assert.ok(html.includes('&lt;b&gt;粗&lt;/b&gt;<strong>重點</strong>'), '詳解沒有跳脫')
  assert.ok(!html.includes('答案：B'), '詳解的答案那行應該略過')
  assert.ok(html.includes('<summary>看正解</summary>\n<p class="answer">正解：B</p>'))
  assert.ok(html.includes('href="../../q/style.css"') && html.includes('src="../../images/113020_1_045.png"'))
  assert.ok(html.includes('href="../../q/113020_1/2.html"'), '下一題')
  assert.ok(html.includes('href="../../#/bank/113020_1/1"'), '連回網站的題庫')
  assert.ok(html.includes(`<link rel="canonical" href="${SITE}q/113020_1/1.html">`))
  assert.ok(!html.includes('{root}'))
})

test('上下標：內文用標籤，標題、摘要、JSON-LD 用純文字', () => {
  const exp = { model: 'Qwen', questions: { '1': { text: '**K_M** 不變', level: 'checked' as const } } }
  const html = questionPage(q(1, { stem: '下列何者使 V_max 下降？', options: ['K_M<1', '乙', '丙', '丁'] }), paper, index, exp)
  assert.ok(html.includes('<p class="stem">下列何者使 V<sub>max</sub> 下降？</p>') && html.includes('<span>K<sub>M</sub>&lt;1</span>'))
  assert.ok(html.includes('<strong>K<sub>M</sub></strong> 不變'), '詳解')
  assert.ok(/<title>[^<]*Vmax 下降/.test(html) && /<meta name="description" content="[^"]*Vmax 下降[^"]*KM&lt;1/.test(html))
  const [d] = jsonLd(html)
  assert.equal(d.hasPart[0].text, '下列何者使 Vmax 下降？')
  assert.ok(!html.includes('V_max') && !html.includes('K_M'))
})

test('考卷頁：只列可出題的題目', () => {
  const file: ExamFile = { exam: { id: '113020_1', year: 113, session: 1, paper: '醫學(一)' }, problems: [], questions: [q(1), q(2, { valid: false })] }
  const html = paperPage(file, paper, index)
  assert.ok(html.includes('q/113020_1/1.html'))
  assert.ok(!html.includes('q/113020_1/2.html'))
  assert.ok(html.includes('href="../q/style.css"'))
})

test('sitemap 用絕對網址', () => {
  assert.equal(sitemap(['', 'q/index.html']).match(/<loc>/g)?.length, 2)
  assert.ok(sitemap(['q/index.html']).includes(`<loc>${SITE}q/index.html</loc>`))
})

test('robots.txt 指到 sitemap；舊路徑自動回首頁；只有要轉走的頁面才轉', () => {
  assert.ok(robots().includes(`Sitemap: ${SITE}sitemap.xml`))
  assert.match(oldPathPage(), /<meta http-equiv="refresh" content="0; url=\.\.\/">/)
  assert.match(oldPathPage(), /<a href="\.\.\/">按這裡回首頁刷題<\/a>/)
  for (const html of [notFoundPage(), questionPage(q(1), paper, index, undefined)]) assert.ok(!html.includes('http-equiv="refresh"'))
})

// Google 登入的品牌驗證看的就是這一頁：名稱和同意畫面一致、寫清楚用途和資料怎麼用、連到隱私權政策
test('介紹頁：名稱、用途、Google 登入的資料、圖片來源、隱私權政策，不用跑程式就看得到', () => {
  const html = aboutPage({ subjects: {}, papers: [paper, { ...paper, year: 105 }] }, 4199)
  assert.ok(html.includes('<h1>醫師一階攻略</h1>') && html.includes('105–113 年公開的歷屆試題，共 4,199 題'))
  assert.match(html, /只會收到你的 Email、名稱和大頭貼網址/)
  assert.match(html, /沒有用 AI 產生圖片的功能，也不能上傳照片/)
  assert.match(html, /<section lang="en">[\s\S]*published by the Ministry of Examination \(2016–2024\)/)
  assert.ok(html.includes('<a href="privacy.html">隱私權政策與使用條款</a>') && html.includes(`<link rel="canonical" href="${SITE}${ABOUT_PATH}">`))
  assert.deepEqual(html.match(/<script(?! type="application\/ld\+json")/g), null, 'CSP 不允許程式')
  assert.equal(jsonLd(html)[0]['@type'], 'WebApplication')
  assert.ok(!html.includes('{root}'))
})

/** 從頁面取出所有 JSON-LD 並解析（解析失敗就是格式錯） */
function jsonLd(html: string) {
  return [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map((m) => JSON.parse(m[1]))
}

test('題目頁 JSON-LD：Quiz 包一題選擇題，正解在 acceptedAnswer', () => {
  const html = questionPage(q(1, { stem: '題幹</script><script>alert(1)</script>結尾' }), paper, index, undefined)
  assert.ok(!html.includes('</script><script>alert'), '題幹裡的 </script> 沒有跳脫')
  const all = jsonLd(html)
  assert.equal(all.length, 1)
  assert.ok(html.indexOf('application/ld+json') < html.indexOf('</head>'), 'JSON-LD 放在 head 裡')
  const d = all[0]
  assert.equal(d['@context'], 'https://schema.org')
  assert.equal(d['@type'], 'Quiz')
  assert.equal(d.url, `${SITE}q/113020_1/1.html`)
  assert.equal(d.inLanguage, 'zh-Hant')
  assert.deepEqual(d.about, { '@type': 'Thing', name: '藥理學' })
  assert.equal(d.educationalAlignment.alignmentType, 'educationalSubject')
  assert.equal(d.isPartOf.url, `${SITE}q/113020_1.html`)
  assert.equal(d.hasPart.length, 1)
  const qu = d.hasPart[0]
  assert.equal(qu['@type'], 'Question')
  assert.equal(qu.eduQuestionType, 'Multiple choice')
  assert.equal(qu.text, '題幹</script><script>alert(1)</script>結尾', '解析回來要是原本的題幹')
  assert.deepEqual(qu.image, [`${SITE}images/113020_1_045.png`])
  assert.deepEqual(qu.acceptedAnswer, [{ '@type': 'Answer', position: 2, name: 'B', text: '"丙"' }])
  assert.deepEqual(qu.suggestedAnswer.map((a: { name: string }) => a.name), ['A', 'C', 'D'])
  for (const a of [...qu.acceptedAnswer, ...qu.suggestedAnswer]) assert.equal(a['@type'], 'Answer')
  assert.equal(qu.comment, undefined)
})

test('題目頁 JSON-LD：一題多解、送分題、沒有附圖和學科', () => {
  const multi = jsonLd(questionPage(q(1, { answers: ['A', 'D'], answer_note: '答Ａ或Ｄ均給分', images: [] }), paper, index, undefined))[0]
  const mq = multi.hasPart[0]
  assert.deepEqual(mq.acceptedAnswer.map((a: { name: string }) => a.name), ['A', 'D'])
  assert.deepEqual(mq.suggestedAnswer.map((a: { name: string }) => a.name), ['B', 'C'])
  assert.deepEqual(mq.comment, { '@type': 'Comment', text: '答Ａ或Ｄ均給分' })
  assert.equal(mq.image, undefined)

  const free = jsonLd(questionPage(q(1, { answers: ['A', 'B', 'C', 'D'], free_point: true, subject: null }), paper, index, undefined))[0]
  assert.equal(free.hasPart[0].acceptedAnswer, undefined, '送分題沒有正解')
  assert.equal(free.hasPart[0].suggestedAnswer.length, 4)
  assert.equal(free.about, undefined)
  assert.equal(free.educationalAlignment, undefined)
})

test('考卷頁沒有 JSON-LD', () => {
  const file: ExamFile = { exam: { id: '113020_1', year: 113, session: 1, paper: '醫學(一)' }, problems: [], questions: [q(1)] }
  assert.equal(jsonLd(paperPage(file, paper, index)).length, 0)
})

test('常考排行頁：各科列出次主題，連到題庫的篩選；沒考過的不列', () => {
  const t = {
    years: [105, 115] as [number, number], sessions: 21, recentSessions: 6,
    subtopics: [{ subject: 'anatomy', id: 'head_neck', name: '頭頸部', total: 42, recent: 18 }, { subject: 'anatomy', id: 'none', name: '沒考過', total: 0, recent: 0 }],
    concepts: [{ name: 'ARB', query: '血管張力素受體阻斷劑', total: 7, recent: 4 }],
  }
  const html = topicsPage({ subjects: { anatomy: '解剖學', histology: '組織學' }, papers: [] }, t)
  assert.ok(html.includes('href="../#/bank/all?s=anatomy&amp;t=head_neck">頭頸部</a></td><td class="num">2.0</td><td class="num">3.0</td><td class="num">42</td>'))
  assert.ok(html.includes(`#/bank/all?q=${encodeURIComponent('血管張力素受體阻斷劑')}`))
  assert.ok(!html.includes('沒考過') && !html.includes('組織學'))
})
