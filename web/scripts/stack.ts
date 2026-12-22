// 把線上錯誤回報（client_errors 的 stack 欄位）裡壓縮過的位置還原成原始碼的檔名和行數。
//
// 執行：npm --prefix web run stack -- <存著 stack 的文字檔>（不給檔名就從標準輸入讀）
//
// 對照的 source map 從線上網站抓，所以只認得目前部署的版本。舊版本要先在本機重建那個版本（版本是 build 欄位）：
//   git worktree add ../nmle-old <版本>，在裡面 npm ci --prefix web，
//   再用 VITE_BUILD=<那個 commit 的完整 40 字> npm run build --prefix web，
//   然後在這裡加上 --dist ../nmle-old/web/dist
// VITE_BUILD 一定要給：它會寫進程式裡，長度不同的話位置會跑掉。
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { SourceMap } from 'node:module'
import { join } from 'node:path'
import { parseArgs } from 'node:util'
import { SITE } from '../src/site.ts'

const { values, positionals } = parseArgs({ allowPositionals: true, options: { dist: { type: 'string' } } })
const text = readFileSync(positionals[0] ?? 0, 'utf-8')
const maps = new Map<string, SourceMap | null>()

/** file 例：index-C6TheDVI.js */
async function loadMap(file: string): Promise<SourceMap | null> {
  if (values.dist) {
    // 本機重建的檔名可能不一樣（Windows 的換行會改變資料檔的雜湊），用前面的名字找
    const dir = join(values.dist, 'assets')
    const name = file.slice(0, file.indexOf('-') + 1)
    const found = existsSync(dir) ? readdirSync(dir).find((f) => f.startsWith(name) && f.endsWith('.js.map')) : undefined
    return found ? new SourceMap(JSON.parse(readFileSync(join(dir, found), 'utf-8'))) : null
  }
  const res = await fetch(`${SITE}assets/${file}.map`)
  return res.ok ? new SourceMap(await res.json()) : null
}

for (const line of text.split(/\r?\n/)) {
  const m = /([\w-]+\.js):(\d+):(\d+)/.exec(line)
  if (!m) {
    console.log(line)
    continue
  }
  const [, file, row, col] = m
  if (!maps.has(file)) maps.set(file, await loadMap(file))
  const entry = maps.get(file)?.findEntry(Number(row) - 1, Number(col) - 1)
  if (entry && 'originalSource' in entry) {
    const source = entry.originalSource.replace(/^(\.\.\/)+/, '')
    console.log(`${source}:${entry.originalLine + 1}:${entry.originalColumn + 1}`)
  } else console.log(`${line.trim()}（對照不到）`)
}
if ([...maps.values()].includes(null)) {
  console.error(`\n有檔案找不到 source map：${values.dist ? `${values.dist} 裡沒有` : '線上已經是別的版本，做法見這個檔案開頭的說明'}`)
  process.exitCode = 1
}
