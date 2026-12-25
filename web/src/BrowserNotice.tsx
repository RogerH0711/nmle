import { useState } from 'react'
import { downloadBackup } from './backup'
import { inAppBrowser, isSafari } from './browserRules'
import { movePhase } from './move'
import { localDate } from './review'
import { MOVE } from './site'
import { hasSession } from './supabase'

// 沒登入的人紀錄會不見、或登入不了的兩種情況，各提醒一次（規則見 browserRules.ts）：
// - App 內建的瀏覽器（在 LINE、Dcard 裡點連結）：一打開就提醒，趁還沒開始寫換到平常的瀏覽器
// - Safari：寫了一些題目之後才提醒，沒有紀錄的人不用管

const standalone =
  matchMedia('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true

/** 現在是哪個 App 內建的瀏覽器；平常的瀏覽器是 null */
export const IN_APP = inAppBrowser(navigator.userAgent, standalone)
const SAFARI = isSafari(navigator.userAgent, standalone)
const SAFARI_MIN_ANSWERS = 20

type Kind = 'app' | 'safari'
const SEEN_KEY: Record<Kind, string> = { app: 'nmle.notice.app.v1', safari: 'nmle.notice.safari.v1' }

function seen(key: string) {
  try {
    return localStorage.getItem(key) !== null
  } catch {
    return false
  }
}

/** 換到平常用的瀏覽器：LINE 看到網址有 openExternalBrowser=1 會改用外部瀏覽器打開，其他 App 只能複製網址 */
export function OpenInBrowser() {
  const [status, setStatus] = useState<string | null>(null)
  const page = window.location.origin + window.location.pathname
  const hash = window.location.hash // 別人分享的題庫連結，換過去要是同一題

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(page + hash)
      setStatus('已複製。打開 Safari 或 Chrome，貼到網址列。')
    } catch {
      setStatus(`沒辦法複製，請自己在瀏覽器輸入：${page}`)
    }
  }

  return (
    <>
      {/* 網址已經有這個參數，表示剛才點了還是在 LINE 裡打開，不用再給同一個連結 */}
      {IN_APP === 'LINE' && !window.location.search.includes('openExternalBrowser') && (
        <a className="button-link" href={`${page}?openExternalBrowser=1${hash}`}>
          用瀏覽器打開
        </a>
      )}
      <button className="ghost small" onClick={() => void copy()}>
        複製網址
      </button>
      {status && <p role="status">{status}</p>}
    </>
  )
}

/** answers：這台裝置存著幾題。App.tsx 換題、換畫面時才讓它重新判斷，不會在看題目時突然把畫面往下推 */
export function BrowserNotice({ answers, onLogin }: { answers: number; onLogin: () => void }) {
  const [kind, setKind] = useState<Kind | null>(() => {
    if (hasSession() || movePhase(MOVE, localDate(), window.location.host)) return null // 搬家公告已經請大家登入或備份了
    const found: Kind | null = IN_APP ? 'app' : SAFARI && answers >= SAFARI_MIN_ANSWERS ? 'safari' : null
    return found && !seen(SEEN_KEY[found]) ? found : null
  })
  const [status, setStatus] = useState<string | null>(null)
  if (!kind) return null

  const dismiss = () => {
    try {
      localStorage.setItem(SEEN_KEY[kind], localDate())
    } catch {
      // 存不了就下次再提醒
    }
    setKind(null)
  }
  const backup = () => {
    try {
      downloadBackup()
      setStatus('已下載備份檔。紀錄不見時，在「說明」的「帳號與聲音」匯入。')
    } catch {
      setStatus('瀏覽器不讓網站下載檔案，請改用登入。')
    }
  }

  return kind === 'app' ? (
    <section className="site-notice" aria-label="換到平常的瀏覽器">
      <strong>現在是 {IN_APP} 內建的瀏覽器</strong>
      <p>在這裡寫的紀錄，之後用 Safari、Chrome 打開會看不到，也不能用 Google 登入。建議換到平常用的瀏覽器再開始。</p>
      <div className="site-notice-actions">
        <OpenInBrowser />
        <button className="ghost small" onClick={dismiss}>
          知道了
        </button>
      </div>
    </section>
  ) : (
    <section className="site-notice" aria-label="紀錄可能會不見">
      <strong>你的紀錄只存在 Safari 裡</strong>
      <p>大約一週沒打開，Safari 就會把網站存的資料刪掉，你寫的 {answers} 題也會不見。登入就會存到雲端，不用 Email 也能註冊；或下載備份檔自己留著。</p>
      <div className="site-notice-actions">
        <button className="primary small" onClick={onLogin}>
          登入
        </button>
        <button className="ghost small" onClick={backup}>
          下載備份
        </button>
        <button className="ghost small" onClick={dismiss}>
          知道了
        </button>
        {status && <p role="status">{status}</p>}
      </div>
    </section>
  )
}
