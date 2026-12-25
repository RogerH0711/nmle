// data/ 每個檔案的內容雜湊，build 時由 vite.config.ts 放進網站程式（bank.ts 的 dataUrl 加在網址後面）。
// 內容沒變的檔案網址就不變，部署新版後不用重新下載。做法見 docs/design.md「技術架構」的資料檔版本。
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

// 雜湊取前幾碼。vite.config.ts 的 service worker 用同一個演算法（SHA-256 的十六進位開頭）驗證下載的內容
const LENGTH = 10

export const contentHash = (content: Uint8Array) => createHash('sha256').update(content).digest('hex').slice(0, LENGTH)

/** 只收網站用 dataUrl 讀的檔案類型；圖示、隱私權政策等固定網址的檔案不用版本 */
const VERSIONED = /\.(json|webp|png|jpe?g|mp3)$/
const FIXED = /^(icons\/|cover-og\.jpg$)/

const VOICE = /^audio\/voice\/(.+)\.mp3$/

/** data：路徑（相對於 data/，用 / 分隔）→ 內容雜湊。voice：語音 id → 內容雜湊，另外放（src/voiceVersions.ts） */
export function dataVersions(dir: string) {
  const paths = readdirSync(dir, { recursive: true, encoding: 'utf-8' }).map((p) => p.replaceAll('\\', '/'))
  const data: Record<string, string> = {}
  const voice: Record<string, string> = {}
  for (const p of paths.filter((p) => VERSIONED.test(p) && !FIXED.test(p)).sort()) {
    const id = VOICE.exec(p)?.[1]
    if (id) voice[id] = contentHash(readFileSync(join(dir, p)))
    else data[p] = contentHash(readFileSync(join(dir, p)))
  }
  return { data, voice }
}
