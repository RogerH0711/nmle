// SEO 靜態頁和介紹頁的 HTML（不依賴瀏覽器環境）。build 後由 scripts/static-pages.ts 寫進 dist/q/ 和 dist/about.html。
// 網站本體是單頁應用，Google 看到的幾乎是空白頁；這些頁面把題目、正解、詳解直接寫在 HTML 裡，
// 讓搜「某藥名 醫師國考」的人找得到，再點進網站刷題。做法見 docs/design.md「公開與作品集」的 SEO。
import type { ExamFile, Index, PaperInfo, Question } from './types.ts'
import { LEVELS, parseExplanation, type ExplanationLevel } from './explanationText.ts'
import { STATIC_PAGE_CSP } from './csp.ts'
import { SITE } from './site.ts'
import { perExam, type TopicsData } from './topics.ts'
import { plainScripts, splitScripts } from './scriptText.ts'

const NAME = '醫師一階攻略'
const LETTERS = ['A', 'B', 'C', 'D']

export interface ExplanationData {
  model: string
  questions: Record<string, { text: string; level: ExplanationLevel }>
}

const esc = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

/** 題目和詳解的內文，上下標照原卷顯示。標題、摘要、JSON-LD 不能放標籤，用 plainScripts */
const rich = (s: string) =>
  splitScripts(s).map((p) => (p.script ? `<${p.script}>${esc(p.text)}</${p.script}>` : esc(p.text))).join('')

/** 一行摘要：去掉多餘空白和上下標的記號，太長就截斷 */
function clip(s: string, n: number) {
  const t = plainScripts(s).replace(/\s+/g, ' ').trim()
  return t.length > n ? t.slice(0, n) + '…' : t
}

// 和 web/src/bank.ts 的 paperLabel 一樣（那邊會讀 import.meta.env，Node 載入不了）
export const paperLabel = (p: PaperInfo) => `${p.year} 年${p.session ? `第 ${p.session} 次` : ''} ${p.paper}`

export const paperPath = (paperId: string) => `q/${paperId}.html`
export const TOPICS_PATH = 'q/topics.html'
export const ABOUT_PATH = 'about.html'
export const questionPath = (q: Question) => `q/${q.id.slice(0, q.id.lastIndexOf('_'))}/${q.number}.html`

// 每題、每份考卷、常考排行的上一層
const CRUMB = ' › <a href="{root}q/index.html">歷屆試題</a>'

// 所有靜態頁共用，寫成 q/style.css
export const STYLE = `
:root{--bg:#f6f4f1;--card:#fff;--text:#22201d;--muted:#6f6a63;--line:#e4dfd8;--accent:#a84e12;--right-bg:#e6f4ea;--right:#27743f}
@media (prefers-color-scheme:dark){:root{--bg:#1a1917;--card:#24221f;--text:#ece8e2;--muted:#a39d94;--line:#3a3733;--accent:#f0a46a;--right-bg:#1f3427;--right:#6cc58b}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,'Segoe UI','Noto Sans TC','Microsoft JhengHei',sans-serif;line-height:1.7}
.wrap{max-width:760px;margin:0 auto;padding:12px 16px 40px}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
nav.crumb{font-size:.85rem;color:var(--muted);margin-bottom:8px}
h1{font-size:1.3rem;line-height:1.4;margin:4px 0 12px}
h2{font-size:1.1rem;margin:0 0 8px}
details h2{font-size:1rem;margin:14px 0 4px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:12px}
.tag{font-size:.75rem;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.stem{font-size:1.05rem;white-space:pre-wrap}
sub,sup{font-size:.75em;line-height:0}
img{max-width:100%;background:#fff;border-radius:6px}
ol.opts{list-style:none;padding:0;margin:0 0 12px}
ol.opts li{display:flex;gap:8px;padding:4px 6px}
.key{flex:none;width:22px;height:22px;margin-top:3px;display:grid;place-items:center;border-radius:50%;background:var(--line);font-size:.8rem;font-weight:600}
details{border-top:1px solid var(--line);padding:8px 0}
summary{cursor:pointer;font-weight:600}
.answer{color:var(--right);font-weight:600}
.muted{color:var(--muted);font-size:.85rem}
.cta{display:inline-block;margin:8px 0;padding:8px 14px;border-radius:10px;background:#b8561a;color:#fff;text-decoration:none;font-weight:600}
.pager{display:flex;justify-content:space-between;gap:8px;margin:12px 0}
ul.list{list-style:none;padding:0;margin:0}
ul.list li{padding:8px 0;border-bottom:1px solid var(--line)}
table{width:100%;border-collapse:collapse}
th,td{padding:6px 4px;border-bottom:1px solid var(--line);text-align:left}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.about h1{font-size:1.9rem;margin-bottom:4px}
.about h2{font-size:1.25rem;margin:36px 0 8px}
.about h3{font-size:1rem;margin:10px 0 2px}
.about .lead{font-size:1.15rem;margin:0 0 8px}
.about li{margin:4px 0}
.shots{list-style:none;padding:0;margin:12px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:24px 20px}
.shots img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:14px}
.shots p{margin:0}
footer{margin-top:24px;font-size:.8rem;color:var(--muted)}
`

/**
 * 每題頁的 schema.org JSON-LD：Quiz 包一題 Question（eduQuestionType 是 Multiple choice），
 * 正解放 acceptedAnswer、其他選項放 suggestedAnswer；送分題沒有 acceptedAnswer。
 * 為什麼用這個型別、為什麼放正解，見 docs/design.md「公開與作品集」的 SEO。
 */
export function questionJsonLd(q: Question, p: PaperInfo, index: Index) {
  const subject = q.subject ? index.subjects[q.subject] : null
  const answer = (i: number) => ({ '@type': 'Answer', position: i + 1, name: LETTERS[i], text: plainScripts(q.options[i]) })
  const accepted = q.free_point ? [] : q.options.map((_, i) => i).filter((i) => (q.answers as string[]).includes(LETTERS[i]))
  const question: Record<string, unknown> = {
    '@type': 'Question',
    eduQuestionType: 'Multiple choice',
    name: `${paperLabel(p)} 第 ${q.number} 題`,
    text: plainScripts(q.stem),
    ...(q.images.length ? { image: q.images.map((src) => SITE + src) } : {}),
    suggestedAnswer: q.options.map((_, i) => i).filter((i) => !accepted.includes(i)).map(answer),
    ...(accepted.length ? { acceptedAnswer: accepted.map(answer) } : {}),
    ...(q.answer_note ? { comment: { '@type': 'Comment', text: q.answer_note } } : {}),
  }
  return {
    '@context': 'https://schema.org',
    '@type': 'Quiz',
    name: `醫師一階 ${paperLabel(p)} 第 ${q.number} 題`,
    url: SITE + questionPath(q),
    inLanguage: 'zh-Hant',
    educationalLevel: '醫師第一階段考試',
    ...(subject
      ? {
          about: { '@type': 'Thing', name: subject },
          educationalAlignment: { '@type': 'AlignmentObject', alignmentType: 'educationalSubject', targetName: subject },
        }
      : {}),
    isPartOf: { '@type': 'Quiz', name: `醫師一階 ${paperLabel(p)} 歷屆試題`, url: SITE + paperPath(p.id) },
    hasPart: [question],
  }
}

/** 放進 <script type="application/ld+json">：跳脫 <，題幹裡的 </script> 才不會提早結束標籤 */
export const jsonLdScript = (data: unknown) =>
  `<script type="application/ld+json">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>`

// crumb：網站名稱後面的上層頁面。root：回到網站根目錄的路徑，預設是相對路徑
// refresh：打開後馬上轉到網站首頁
function page(opts: { title: string; description: string; path: string; crumb: string; body: string; jsonLd?: unknown; root?: string; noindex?: boolean; refresh?: boolean }) {
  const root = opts.root ?? '../'.repeat(opts.path.split('/').length - 1)
  return `<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${STATIC_PAGE_CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(opts.title)}</title>
<meta name="description" content="${esc(opts.description)}">
${opts.noindex ? '<meta name="robots" content="noindex">' : `<link rel="canonical" href="${SITE}${opts.path}">`}
${opts.refresh ? '<meta http-equiv="refresh" content="0; url={root}">\n' : ''}<meta property="og:type" content="article">
<meta property="og:url" content="${SITE}${opts.path}">
<meta property="og:title" content="${esc(opts.title)}">
<meta property="og:description" content="${esc(opts.description)}">
<meta property="og:image" content="${SITE}cover-og.jpg">
<link rel="icon" type="image/png" sizes="32x32" href="{root}icons/favicon-32.png">
<link rel="stylesheet" href="{root}q/style.css">
${opts.jsonLd ? jsonLdScript(opts.jsonLd) + '\n' : ''}</head>
<body>
<div class="wrap">
<nav class="crumb" aria-label="目前位置"><a href="{root}">${NAME}</a>${opts.crumb}</nav>
<main>
${opts.body}
</main>
<footer>
<p>非官方題庫。試題與答案取自考選部公開的歷屆試題，正解以考選部公告（含更正答案）為準。題目由程式從 PDF 解析，可能有誤，發現問題請到網站上按「回報疑義」。詳解由 AI 生成，沒有經過人工審核，和課本或官方答案不同時以課本與考選部為準。</p>
<p><a href="{root}">${NAME}</a>：用歷屆試題刷題、錯題複習、模擬考，免費，不登入也能用。</p>
<p><a href="{root}${ABOUT_PATH}">關於這個網站</a>・<a href="{root}privacy.html">隱私權政策與使用條款</a></p>
</footer>
</div>
</body>
</html>
`.replaceAll('{root}', root)
}

function explanationHtml(exp: ExplanationData | undefined, q: Question) {
  const item = exp?.questions[String(q.number)]
  if (!exp || !item) return ''
  const blocks = parseExplanation(item.text)
    .map((b) => {
      const inner = b.parts.map((p) => (p.bold ? `<strong>${rich(p.text)}</strong>` : rich(p.text))).join('')
      return b.kind === 'heading' ? `<h2>${inner}</h2>` : `<p>${inner}</p>`
    })
    .join('\n')
  const level = LEVELS[item.level]
  return `<details>
<summary>看詳解（AI 生成・${esc(level.label)}）</summary>
<p class="muted">${esc(level.note)}</p>
${blocks}
<p class="muted">由 ${esc(exp.model)} 生成，沒有經過人工審核。</p>
</details>`
}

export function questionPage(q: Question, p: PaperInfo, index: Index, exp: ExplanationData | undefined, prev?: Question, next?: Question) {
  const label = paperLabel(p)
  const subject = q.subject ? index.subjects[q.subject] : null
  const heading = `${label} 第 ${q.number} 題`
  const answer = q.free_point ? '本題官方一律給分。' : `正解：${q.answers.join('、')}`
  const crumb = `${CRUMB} › <a href="{root}${paperPath(p.id)}">${esc(label)}</a>`
  const body = `<h1>醫師一階 ${esc(heading)}</h1>
<article class="card">
<p>${subject ? `<span class="tag">${esc(subject)}</span>` : ''}</p>
<p class="stem">${rich(q.stem)}</p>
${q.images.map((src) => `<p><img src="{root}${esc(src)}" alt="第 ${q.number} 題附圖" loading="lazy"></p>`).join('\n')}
<ol class="opts">
${q.options.map((o, i) => `<li><span class="key">${LETTERS[i]}</span><span>${rich(o)}</span></li>`).join('\n')}
</ol>
<details>
<summary>看正解</summary>
<p class="answer">${answer}${q.answer_note && !q.free_point ? `（${esc(q.answer_note)}）` : ''}</p>
</details>
${explanationHtml(exp, q)}
</article>
<nav class="pager" aria-label="同一份考卷的上下題">
<span>${prev ? `<a href="{root}${questionPath(prev)}">← 第 ${prev.number} 題</a>` : ''}</span>
<span>${next ? `<a href="{root}${questionPath(next)}">第 ${next.number} 題 →</a>` : ''}</span>
</nav>
<a class="cta" href="{root}#/bank/${p.id}/${q.number}">在網站上看這題、刷整份考卷</a>`
  return page({
    title: `${clip(q.stem, 32)}｜醫師一階 ${heading}`,
    description: clip(`${heading}${subject ? `（${subject}）` : ''}：${q.stem} ${q.options.map((o, i) => `(${LETTERS[i]}) ${o}`).join(' ')}`, 150),
    path: questionPath(q),
    crumb,
    body,
    jsonLd: questionJsonLd(q, p, index),
  })
}

export function paperPage(file: ExamFile, p: PaperInfo, index: Index) {
  const label = paperLabel(p)
  const qs = file.questions.filter((q) => q.valid)
  const body = `<h1>醫師一階 ${esc(label)} 歷屆試題</h1>
<p>共 ${qs.length} 題，點題目看選項、正解和 AI 詳解。</p>
<a class="cta" href="{root}#/bank/${p.id}">在網站上刷這份考卷</a>
<ul class="list card">
${qs
  .map((q) => {
    const subject = q.subject ? index.subjects[q.subject] : null
    return `<li><a href="{root}${questionPath(q)}">第 ${q.number} 題</a>${subject ? ` <span class="tag">${esc(subject)}</span>` : ''}<br>${esc(clip(q.stem, 80))}</li>`
  })
  .join('\n')}
</ul>`
  return page({
    title: `醫師一階 ${label} 歷屆試題與詳解｜${NAME}`,
    description: `考選部醫師第一階段考試 ${label} 全部 ${qs.length} 題，含正解與 AI 詳解，可以直接在網站上刷題。`,
    path: paperPath(p.id),
    crumb: CRUMB,
    body,
  })
}

/** 常考排行：各科的次主題，和常考的藥物與病原分類（topics.ts） */
export function topicsPage(index: Index, t: TopicsData) {
  const span = `${t.years[0]}–${t.years[1]} 年`
  const table = (rows: { name: string; total: number; recent: number; href: string }[]) => `<table>
<tr><th>主題</th><th class="num">平均每次</th><th class="num">近三年</th><th class="num">共幾題</th></tr>
${rows
  .map((r) => {
    const { all, recent } = perExam(r, t)
    return `<tr><td><a href="{root}${esc(r.href)}">${esc(r.name)}</a></td><td class="num">${all.toFixed(1)}</td><td class="num">${recent.toFixed(1)}</td><td class="num">${r.total}</td></tr>`
  })
  .join('\n')}
</table>`
  const body = `<h1>醫師一階常考主題排行（${span}）</h1>
<p>統計 ${span}共 ${t.sessions} 次考試的歷屆試題，每次考試 200 題。「平均每次」是平均一次考試出幾題，點主題可以看那些題目。</p>
<a class="cta" href="{root}#/bank/topics">在網站上看排行、直接刷題</a>
${Object.entries(index.subjects)
  .map(([subject, name]) => {
    const rows = t.subtopics.filter((s) => s.subject === subject && s.total > 0)
    return rows.length
      ? `<section class="card"><h2>${esc(name)}</h2>${table(rows.map((s) => ({ ...s, href: `#/bank/all?s=${s.subject}&t=${s.id}` })))}</section>`
      : ''
  })
  .join('\n')}
<section class="card"><h2>藥物與病原</h2>
<p class="muted">題幹或選項裡出現這一類的名稱就算一題，不一定是考點；大類包含小類，會重複計算。</p>
${table(t.concepts.filter((c) => c.total > 0).slice(0, 40).map((c) => ({ ...c, href: `#/bank/all?q=${encodeURIComponent(c.query)}` })))}</section>
<p class="muted">次主題由 AI 依題目內容分類，可能有少數分錯。</p>`
  return page({
    title: `醫師一階常考主題排行（${span}）｜${NAME}`,
    description: `醫師第一階段考試 ${span}歷屆試題各科最常考的主題、藥物與病原，平均每次考試出幾題，點進去可以直接看題目。`,
    path: TOPICS_PATH,
    crumb: CRUMB,
    body,
  })
}

export function indexPage(index: Index) {
  const years = [...new Set(index.papers.map((p) => p.year))].sort((a, b) => b - a)
  const body = `<h1>醫師一階歷屆試題（${years[years.length - 1]}–${years[0]} 年）</h1>
<p>考選部醫師第一階段考試歷屆試題，每題都有正解，多數附 AI 詳解。想刷題、錯題複習、模擬考，到<a href="{root}">網站</a>上做。</p>
<p><a href="{root}${TOPICS_PATH}">常考主題排行</a>：各科最常考哪些主題、藥物與病原。</p>
${years
  .map(
    (y) => `<section class="card"><h2>${y} 年</h2><ul class="list">
${index.papers
  .filter((p) => p.year === y)
  .map((p) => `<li><a href="{root}${paperPath(p.id)}">${esc(paperLabel(p))}</a> <span class="muted">${p.count} 題</span></li>`)
  .join('\n')}
</ul></section>`,
  )
  .join('\n')}`
  return page({
    title: `醫師一階歷屆試題與詳解（${years[years.length - 1]}–${years[0]} 年）｜${NAME}`,
    description: `考選部醫師第一階段考試 ${years[years.length - 1]}–${years[0]} 年歷屆試題，依年度與考卷瀏覽，含正解與 AI 詳解。`,
    path: 'q/index.html',
    crumb: '',
    body,
  })
}

// 介紹頁的四張截圖（data/screenshots/，scripts/screenshots.ts 拍的，712×908）
const SHOTS = [
  ['quiz', '題目畫面：選了正確的選項，下面寫著答對了和正解', '刷題', '作答後馬上看正解和詳解。答錯的題目隔幾天會再回來考你。'],
  ['mock', '模擬考成績：總分、各科得分與平均每題用時', '模擬考', '一份考卷 100 題、限時 2 小時，和正式考試一樣。交卷後看各科得分，以及哪幾題花最久。'],
  ['topics', '常考排行：每個主題平均每次考試出幾題', '常考排行', '各科最常考的主題、藥物與病原，平均每次考幾題。點一列就能刷那些題目。'],
  ['map', '校園地圖：五位學姊各在自己的地點', '學姊陪讀', '五位虛構的角色各負責幾科，答對、答錯都會回應你。不想看可以關掉，只留題目。'],
]

/**
 * 介紹頁：這是什麼網站、Google 登入會用到哪些資料、角色圖片怎麼來的。total 是可以作答的題數。
 * Google 登入的品牌驗證要求首頁寫清楚這些。網站打開只有封面和「開始」（封面維持乾淨是 Roger 的決定），
 * 所以另外做一頁，Google 那邊的「應用程式首頁」填這一頁。
 * 寫的都要是真的，改功能時一起改；登入的部分要和 data/privacy.html 一致。英文那段給 Google 的審查人員看。
 */
export function aboutPage(index: Index, total: number) {
  const years = index.papers.map((p) => p.year)
  const [first, last] = [Math.min(...years), Math.max(...years)]
  const count = total.toLocaleString('en-US')
  const description = `準備醫師第一階段考試（一階國考）的免費刷題網站：考選部 ${first}–${last} 年歷屆試題 ${count} 題，有正解、詳解、錯題複習、模擬考和常考排行。`
  return page({
    title: `關於${NAME}：醫師一階歷屆試題的免費刷題網站`,
    description,
    path: ABOUT_PATH,
    crumb: ' › 關於這個網站',
    jsonLd: {
      '@context': 'https://schema.org',
      '@type': 'WebApplication',
      name: NAME,
      url: SITE,
      description,
      inLanguage: 'zh-Hant',
      applicationCategory: 'EducationalApplication',
      operatingSystem: 'Web',
      isAccessibleForFree: true,
      offers: { '@type': 'Offer', price: 0, priceCurrency: 'TWD' },
    },
    body: `<div class="about">
<h1>${NAME}</h1>
<p class="lead">準備醫師第一階段考試（一階國考）的免費刷題網站。</p>
<p>收錄考選部 ${first}–${last} 年公開的歷屆試題，共 ${count} 題，每題都有正解，多數附詳解。個人製作、非官方，沒有廣告，不登入也能用。</p>
<p><a class="cta" href="{root}">開始刷題</a></p>

<h2>可以做什麼</h2>
<ul class="shots">
${SHOTS.map(
  ([file, alt, title, text], i) =>
    `<li><img src="{root}screenshots/${file}.webp" width="712" height="908" alt="${esc(alt)}"${i ? ' loading="lazy"' : ''}><h3>${title}</h3><p>${text}</p></li>`,
).join('\n')}
</ul>

<h2>Google 登入會用到哪些資料</h2>
<p>登入是選用的，用來在不同裝置同步作答紀錄、參加排行榜。可以用 Google 登入，也可以自己取帳號密碼。</p>
<ul>
<li>用 Google 登入時，本站只會收到你的 Email、名稱和大頭貼網址，只用來認出這是你的帳號。</li>
<li>這些資料不會顯示給其他使用者，不會販售或分享，也不會交給 AI。</li>
<li>本站看不到你的信件、相簿和雲端硬碟，也拿不到你的 Google 密碼。</li>
<li>登入後可以自己刪除帳號和雲端上的作答紀錄。</li>
</ul>
<p>完整內容見<a href="{root}privacy.html">隱私權政策與使用條款</a>。</p>

<h2>角色圖片怎麼來的</h2>
<p>五位學姊都是虛構的成年人，不是真人。立繪、服裝和背景是製作網站時先用 AI 畫好的固定圖檔，每個人看到的都一樣。</p>
<p>這個網站沒有用 AI 產生圖片的功能，也不能上傳照片。Google 帳號的資料和大頭貼不會用在任何圖片上。</p>

<h2>聯絡</h2>
<p>有問題或建議，到 <a href="https://github.com/RogerH0711/nmle/issues">GitHub Issues</a> 留言。題目有錯，在網站上按那一題的「回報疑義」。</p>

<section lang="en">
<h2>About this app</h2>
<p>${NAME} is a free, unofficial practice site for Stage 1 of Taiwan’s Medical Licensing Examination. It has ${count} past exam questions published by the Ministry of Examination (${first + 1911}–${last + 1911}). You can answer questions with explanations, review your mistakes, take timed mock exams, and see which topics come up most often. No sign-in is needed.</p>
<p>Google Sign-In is optional. The site receives only your name, email address and profile picture URL, and uses them only to recognize your account so that your study progress syncs across devices. This data is never sold, shared, or sent to any AI service. You can delete your account at any time.</p>
<p>The five study companions are fictional adults, not real people. Their pictures were drawn in advance with AI tools and are fixed files that look the same for everyone. The site has no AI image generation and does not accept photo uploads.</p>
<p><a href="{root}privacy.html">Privacy policy and terms of use</a> (in Chinese)</p>
</section>
</div>`,
  })
}

/** 網址打錯、連結失效時看到的頁面（GitHub Pages 用根目錄的 404.html）。網址可能有好幾層，連結要從網站根目錄算 */
export function notFoundPage() {
  return page({
    title: `找不到這個頁面｜${NAME}`,
    description: '網址可能打錯，或頁面已經搬走。',
    path: '404.html',
    crumb: '',
    root: new URL(SITE).pathname,
    noindex: true,
    body: `<h1>找不到這個頁面</h1>
<p>網址可能打錯，或頁面已經搬走。你可以：</p>
<ul>
<li><a href="{root}">回首頁刷題</a></li>
<li><a href="{root}q/index.html">從歷屆試題總覽找題目</a></li>
<li><a href="{root}#/bank">用關鍵字搜尋題庫</a></li>
</ul>`,
  })
}

/**
 * 新網域底下的 /nmle/：11/05 設定網域時，GitHub 有半小時把舊網址轉到這裡，記住轉址的瀏覽器會一直來這一頁。帶回首頁。
 * 平常的舊網址由 GitHub 直接轉到首頁，不會經過這裡
 */
export function oldPathPage() {
  return page({
    title: `網站搬家了｜${NAME}`,
    description: '網站已經搬到新網址，會自動帶你過去。',
    path: 'nmle/index.html',
    crumb: '',
    noindex: true,
    refresh: true,
    body: `<h1>網站搬家了</h1>
<p>會自動帶你到首頁。沒有動靜的話，<a href="{root}">按這裡回首頁刷題</a>。</p>`,
  })
}

/** 網域根目錄的 robots.txt：全部可以爬，順便告訴搜尋引擎 sitemap 在哪裡 */
export const robots = () => `User-agent: *\nAllow: /\n\nSitemap: ${SITE}sitemap.xml\n`

export function sitemap(paths: string[]) {
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${paths.map((p) => `<url><loc>${SITE}${esc(p)}</loc></url>`).join('\n')}
</urlset>
`
}
