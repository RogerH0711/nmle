import type { ExamFile, Index, PaperInfo, Question } from './types'

const BASE = import.meta.env.BASE_URL
const papers = new Map<string, Promise<ExamFile>>()

// 部署時的 commit（GitHub Actions 帶入 VITE_BUILD），寫在回報、使用統計和錯誤訊息裡，知道是哪一版
export const BUILD = (import.meta.env.VITE_BUILD as string | undefined)?.slice(0, 7) ?? 'dev'

// data/ 每個檔案的內容雜湊（語音除外，見 voiceVersions.ts），build 時由 vite.config.ts 填入；開發伺服器是空的
declare const __DATA_VERSIONS__: Record<string, string>
const VERSIONS = __DATA_VERSIONS__

/**
 * 資料檔網址（相對於網站根目錄），加上內容雜湊：檔案有改才換網址，沒改的部署後不用重新下載。
 * 不加的話，GitHub Pages 讓瀏覽器快取每個檔案 10 分鐘，剛部署完可能新程式配到舊的題庫或角色設定。
 */
export const dataUrl = (path: string, version = VERSIONS[path]) => `${BASE}${path}?v=${version ?? BUILD}`

export function loadIndex(): Promise<Index> {
  return fetch(dataUrl('index.json')).then((r) => {
    if (!r.ok) throw new Error(`index.json ${r.status}`)
    return r.json()
  })
}

/** 題目 id 前綴就是考卷 id：115090_1_062 → 115090_1 */
export function paperOf(questionId: string) {
  return questionId.slice(0, questionId.lastIndexOf('_'))
}

export function loadPaper(index: Index, paperId: string): Promise<ExamFile> {
  let p = papers.get(paperId)
  if (!p) {
    const info = index.papers.find((x) => x.id === paperId)
    if (!info) return Promise.reject(new Error(`找不到考卷 ${paperId}`))
    p = fetch(dataUrl(info.file)).then((r) => {
      if (!r.ok) throw new Error(`${info.file} ${r.status}`)
      return r.json()
    })
    p.catch(() => papers.delete(paperId)) // 失敗的下次重抓
    papers.set(paperId, p)
  }
  return p
}

/** 一份考卷的題目，id → 題目 */
export const questionMap = (file: ExamFile) => new Map(file.questions.map((q) => [q.id, q] as const))

/** 載入這些題目所在的考卷，回傳 id → 題目。 */
export async function loadQuestions(index: Index, ids: string[]): Promise<Map<string, Question>> {
  const paperIds = [...new Set(ids.map(paperOf))].filter((id) => index.papers.some((p) => p.id === id))
  const files = await Promise.all(paperIds.map((id) => loadPaper(index, id)))
  return new Map(files.flatMap((f) => f.questions.map((q) => [q.id, q] as const)))
}

/** 115 年第 2 次 醫學(一) */
export const paperLabel = (p: PaperInfo) => `${p.year} 年${p.session ? `第 ${p.session} 次` : ''} ${p.paper}`
