import { BUILD } from './bank'
import { browserLabel, entryKey, pageOf, toEntry, type ErrorKind } from './errorRules'
import { SUPABASE_KEY, SUPABASE_URL } from './supabaseConfig'

// 線上錯誤回報：程式在使用者的瀏覽器出錯時，送到 Supabase 的 client_errors（migration 20261223120000），Roger 在 Dashboard 看。
// 不送帳號、裝置代碼和作答內容；哪些錯誤要送、送出前遮掉什麼在 errorRules.ts。
//
// - main.tsx 第一個載入這個檔案，其他程式一載入就出錯也接得到。所以這裡直接用 fetch，不經過 supabase-js；
//   也因此不會帶登入身分。
// - 每台裝置每種錯誤、每個版本只送一次。先存進瀏覽器再送，離線或送不出去就留著，下次打開網站再送。
// - 開發伺服器不送。

const KEY = 'nmle.errors.v1'
const PENDING_MAX = 10
const SEEN_MAX = 50 // 同一個版本回報過這麼多種就不再送，免得訊息每次都不一樣時一直送

interface Payload {
  kind: ErrorKind
  message: string
  stack: string | null
  page: string | null
  browser: string
  build: string
}

interface Saved {
  build: string
  seen: string[] // 這個版本送過（或等著送）的錯誤
  pending: Payload[]
}

const ENABLED = import.meta.env.PROD
const ASSETS = new URL(`${import.meta.env.BASE_URL}assets/`, location.href).href
let saved: Saved = load()
let flushing = false

function load(): Saved {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Saved | null
    if (s && Array.isArray(s.seen) && Array.isArray(s.pending)) return { build: BUILD, seen: s.build === BUILD ? s.seen : [], pending: s.pending }
  } catch {
    // 讀不到就當作沒送過
  }
  return { build: BUILD, seen: [], pending: [] }
}

function store() {
  try {
    localStorage.setItem(KEY, JSON.stringify(saved))
  } catch {
    // 存不了就只在這次瀏覽有效
  }
}

/** 回報一個錯誤。任何地方都能呼叫，自己不會丟出錯誤，也不用等 */
export function reportError(kind: ErrorKind, reason: unknown, componentStack?: string) {
  if (!ENABLED) return
  try {
    const entry = toEntry(kind, reason, ASSETS, componentStack)
    if (!entry) return
    const key = entryKey(entry)
    if (saved.seen.includes(key) || saved.seen.length >= SEEN_MAX) return
    const payload = { ...entry, page: pageOf(location.hash), browser: browserLabel(navigator.userAgent, navigator.maxTouchPoints), build: BUILD }
    saved = { ...saved, seen: [...saved.seen, key], pending: [...saved.pending, payload].slice(-PENDING_MAX) }
    store()
    void flush()
  } catch {
    // 回報本身出錯就算了，不能讓狀況更糟
  }
}

async function flush() {
  if (flushing || !navigator.onLine) return
  flushing = true
  try {
    while (saved.pending.length) {
      const sending = saved.pending[0]
      const res = await fetch(`${SUPABASE_URL}/rest/v1/rpc/report_error`, {
        method: 'POST',
        keepalive: true, // 畫面壞掉時使用者會馬上重新整理，讓請求送完
        headers: { apikey: SUPABASE_KEY, 'Content-Type': 'application/json' },
        body: JSON.stringify(sending),
      })
      if (!res.ok && res.status !== 400) return // 400：資料不合法，重送也沒用。其他的（資料庫還沒更新、暫停）下次再送
      saved = { ...saved, pending: saved.pending.filter((p) => p !== sending) }
      store()
    }
  } catch {
    // 送不出去：留到下次打開網站
  } finally {
    flushing = false
  }
}

if (ENABLED) {
  window.addEventListener('error', (e) => {
    // 語法錯誤等情況只有位置、沒有 error 物件
    reportError('error', e.error ?? { message: e.message, stack: `${e.filename}:${e.lineno}:${e.colno}` })
  })
  window.addEventListener('unhandledrejection', (e) => reportError('promise', e.reason))
  window.addEventListener('online', () => void flush())
  if (saved.pending.length) void flush()
}
