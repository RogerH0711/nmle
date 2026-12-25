// 線上錯誤回報：哪些錯誤要送、送出前怎麼整理。不依賴瀏覽器環境，方便測試；送出的部分在 errorReport.ts。

/**
 * render：畫面整個壞掉（ErrorBoundary）；error：事件處理等程式的例外；promise：沒接到的 Promise 錯誤；
 * load：題庫載入失敗；sync：雲端同步失敗。資料庫的 report_error() 也有這份清單
 */
export type ErrorKind = 'render' | 'error' | 'promise' | 'load' | 'sync'

export interface ErrorEntry {
  kind: ErrorKind
  message: string
  stack: string | null
}

export const MESSAGE_MAX = 300
export const STACK_MAX = 2000

// 連不上網路：各家瀏覽器 fetch 失敗的訊息（Chrome、Safari、Firefox；新版 Chrome 後面會加括號寫主機名稱）。
// 結尾要對齊：「Failed to fetch dynamically imported module」是部署後舊檔案不見了，不是網路問題，要回報
const NETWORK =
  /^(TypeError: )?(Failed to fetch( \(.*\))?|Load failed( \(.*\))?|NetworkError when attempting to fetch resource\.?|The network connection was lost\.?|The Internet connection appears to be offline\.?|cancelled)$/

// 不是程式錯誤：離開頁面時取消的請求、瀏覽器不准自動播放聲音、登入權杖過期又連不上伺服器（supabase.ts）
const HARMLESS = ['AbortError', 'NotAllowedError', 'SessionPendingError']

// 同步時載入不了 supabase-js：loadSupabase 已經用 load 回報過，每種紀錄同步時再報一次只是重複
const MODULE_FAILED = /dynamically imported module|Importing a module script failed/i

/** 遮掉可能認得出人的內容：網址參數（Google 登入回來時有一次性的 code）、Email、權杖、id */
export function scrub(text: string): string {
  return text
    .replace(/(https?:\/\/[^\s?#)]+)[?#][^\s):]*/g, '$1')
    .replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, '[email]')
    .replace(/eyJ[\w-]+(\.[\w-]+)+/g, '[token]')
    .replace(/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}/gi, '[id]')
}

const firstLines = (text: string, n: number) => text.split('\n').slice(0, n).join('\n')

/**
 * 整理成要送出的內容；不用回報的回傳 null。
 * assets 是網站程式所在的網址（https://.../assets/），用來分辨是不是我們的程式：瀏覽器擴充功能、
 * App 內建瀏覽器塞進來的 script 也會觸發全域的錯誤事件。componentStack 只有 ErrorBoundary 有。
 */
export function toEntry(kind: ErrorKind, reason: unknown, assets: string, componentStack = ''): ErrorEntry | null {
  const e = (typeof reason === 'object' && reason ? reason : {}) as { name?: unknown; message?: unknown; stack?: unknown }
  const name = typeof e.name === 'string' ? e.name : ''
  const text = typeof e.message === 'string' ? e.message : ''
  const stack = typeof e.stack === 'string' ? e.stack : ''

  // 畫面壞掉一定要回報，其他的先濾掉雜訊
  if (kind !== 'render') {
    if (!text || HARMLESS.includes(name) || NETWORK.test(text)) return null
    if (kind === 'sync' && MODULE_FAILED.test(text)) return null
    if (kind === 'error' && !stack.includes(assets)) return null
    if (kind === 'promise' && stack && !stack.includes(assets)) return null
  }

  const message = scrub(name && name !== 'Error' ? `${name}: ${text}` : text || String(reason))
  const full = [firstLines(stack, 12), firstLines(componentStack.trim(), 6)].filter(Boolean).join('\n--\n')
  return {
    kind,
    message: message.slice(0, MESSAGE_MAX) || '（沒有訊息）',
    stack: scrub(full.replaceAll(assets, 'assets/')).slice(0, STACK_MAX) || null,
  }
}

/** 這台裝置送過沒有：種類、訊息、stack 前三行一樣就算同一個（和資料庫的 fingerprint 同一套規則） */
export const entryKey = (e: ErrorEntry) => [e.kind, e.message, firstLines(e.stack ?? '', 3)].join('\n')

/** 網址 # 後面的畫面，例如 #/bank/115090_1/62；? 後面是使用者打的搜尋字，不送 */
export function pageOf(hash: string): string | null {
  return /^#\/[\w/-]*/.exec(hash)?.[0].slice(0, 60) ?? null
}

/** 粗略的瀏覽器名稱，例如「Safari 18 / iOS 18」。不送完整的 user agent：太細，看的時候也用不到 */
export function browserLabel(ua: string, touchPoints = 0): string {
  const v = (re: RegExp) => re.exec(ua)?.[1]
  const names: [string, string | undefined][] = [
    // App 內建的瀏覽器要先判斷：它們的 user agent 也含有 Safari 或 Chrome
    ['LINE', v(/\bLine\/(\d+)/)],
    ['Facebook', v(/\bFBAV\/(\d+)/)],
    ['Instagram', v(/\bInstagram (\d+)/)],
    ['Samsung', v(/SamsungBrowser\/(\d+)/)],
    ['Edge', v(/\bEdg(?:A|iOS)?\/(\d+)/)],
    ['Opera', v(/\bOPR\/(\d+)/)],
    ['Firefox', v(/(?:Firefox|FxiOS)\/(\d+)/)],
    ['WebView', /; wv\)/.test(ua) ? v(/Chrome\/(\d+)/) : undefined],
    ['Chrome', v(/(?:Chrome|CriOS)\/(\d+)/)],
    ['Safari', v(/Version\/(\d+).*Safari/)],
  ]
  const found = names.find(([, version]) => version)
  const ios = v(/(?:iPhone )?OS (\d+)[_\d]* like Mac/)
  const os =
    ios ? `iOS ${ios}`
    : /Android/.test(ua) ? 'Android'
    : /Windows/.test(ua) ? 'Windows'
    : /Macintosh/.test(ua) ? (touchPoints > 1 ? 'iPadOS' : 'macOS') // iPad 預設裝成 Mac，只能靠觸控分辨
    : /CrOS|Linux/.test(ua) ? 'Linux'
    : '其他'
  return `${found ? found.join(' ') : ios ? 'WebView' : '其他'} / ${os}`
}
