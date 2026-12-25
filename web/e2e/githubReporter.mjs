// node --test 的報告器，只在 GitHub Actions 用：把沒過的測試寫成註記（::error::）。
// 註記在執行結果的頁面最上面，公開的 API 也讀得到；完整紀錄要登入 GitHub 才能看。
import { stripVTControlCharacters } from 'node:util'

const escape = (s) => s.replaceAll('%', '%25').replaceAll('\r', '%0D').replaceAll('\n', '%0A')
const title = (s) => escape(s).replaceAll(':', '%3A').replaceAll(',', '%2C')

export default async function* annotate(source) {
  for await (const { type, data } of source) {
    if (type !== 'test:fail' || data.details.error?.failureType === 'subtestsFailed') continue
    const error = data.details.error?.cause ?? data.details.error
    const text = stripVTControlCharacters(String(error?.stack ?? error)).slice(0, 1500)
    yield `::error title=${title(data.name)}::${escape(text)}\n`
  }
}
