// build 後產生 SEO 靜態頁：dist/q/index.html、每份考卷 dist/q/<考卷>.html、每題 dist/q/<考卷>/<題號>.html，
// 介紹頁 dist/about.html、找不到頁面時的 dist/404.html、舊路徑 dist/nmle/index.html，以及 dist/sitemap.xml、dist/robots.txt。
// HTML 的內容在 src/staticPages.ts。執行：npm run build（vite build 之後自動跑）
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import type { ExamFile, Index } from '../src/types.ts'
import {
  ABOUT_PATH, aboutPage, indexPage, notFoundPage, oldPathPage, paperPage, paperPath, questionPage, questionPath, robots, sitemap, STYLE, TOPICS_PATH, topicsPage,
  type ExplanationData,
} from '../src/staticPages.ts'
import type { TopicsData } from '../src/topics.ts'

const data = new URL('../../data/', import.meta.url)
const dist = new URL('../dist/', import.meta.url)
const read = <T>(path: string): T => JSON.parse(readFileSync(new URL(path, data), 'utf-8'))

function write(path: string, html: string) {
  const file = new URL(path, dist)
  mkdirSync(dirname(fileURLToPath(file)), { recursive: true })
  writeFileSync(file, html)
}

if (!existsSync(dist)) throw new Error('找不到 dist/，先跑 vite build')

const index = read<Index>('index.json')
const paths = ['', ABOUT_PATH, 'q/index.html', TOPICS_PATH]
let total = 0
write('q/index.html', indexPage(index))
write(TOPICS_PATH, topicsPage(index, read<TopicsData>('topics.json')))
write('q/style.css', STYLE)
write('404.html', notFoundPage())
write('nmle/index.html', oldPathPage())
write('robots.txt', robots())

for (const p of index.papers) {
  const file = read<ExamFile>(p.file)
  const expFile = new URL(`explanations/${p.id}.json`, data)
  const exp = existsSync(expFile) ? (JSON.parse(readFileSync(expFile, 'utf-8')) as ExplanationData) : undefined
  write(paperPath(p.id), paperPage(file, p, index))
  paths.push(paperPath(p.id))
  const qs = file.questions.filter((q) => q.valid)
  total += qs.length
  qs.forEach((q, i) => {
    write(questionPath(q), questionPage(q, p, index, exp, qs[i - 1], qs[i + 1]))
    paths.push(questionPath(q))
  })
}

write(ABOUT_PATH, aboutPage(index, total))
write('sitemap.xml', sitemap(paths))
console.log(`靜態頁：${paths.length - 1} 頁，sitemap.xml 共 ${paths.length} 個網址`)
