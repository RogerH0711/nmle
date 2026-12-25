import { useState } from 'react'
import { downloadBackup } from './backup'
import { moveDate, movePhase } from './move'
import { localDate } from './review'
import { MOVE } from './site'

const SEEN_KEY = 'nmle.move.seen.v1' // 哪一天按過「知道了」

function seenToday() {
  try {
    return localStorage.getItem(SEEN_KEY) === localDate()
  } catch {
    return false
  }
}

/** 搬網域的公告。site.ts 的 MOVE 是 null 時不顯示。搬家前每天提醒一次；搬家後一直顯示，見 move.ts */
export function MoveNotice({ signedIn, onLogin }: { signedIn: boolean; onLogin?: () => void }) {
  const [hidden, setHidden] = useState(seenToday)
  const [status, setStatus] = useState<string | null>(null)
  const phase = movePhase(MOVE, localDate(), window.location.host)
  if (!MOVE || !phase || (phase === 'before' && hidden)) return null
  const site = new URL(MOVE.url).host

  const backup = () => {
    try {
      downloadBackup()
      setStatus(`已下載備份檔。到 ${site} 後，在「說明」的「備份與搬家」匯入。`)
    } catch {
      setStatus('瀏覽器不讓網站下載檔案，請換一個瀏覽器（例如 Chrome、Safari）再試。')
    }
  }
  const dismiss = () => {
    setHidden(true)
    try {
      localStorage.setItem(SEEN_KEY, localDate())
    } catch {
      // 存不了就下次再提醒
    }
  }

  return (
    <section className="site-notice" aria-label="網站搬家公告">
      <strong>{phase === 'after' ? `網站已經搬到 ${site}` : `${moveDate(MOVE.date)}網站會搬到 ${site}`}</strong>
      <p>
        {phase === 'after' && '你看到的是這台裝置存下來的舊版，不會再更新。'}
        {signedIn
          ? '在新網址登入同一個帳號，作答、模擬考、禮物、收藏和筆記都會回來；看過的劇情、服裝和設定要用備份檔搬。'
          : `沒登入的紀錄只存在這裡，不會自動搬過去。${phase === 'before' ? '請先登入，或下載備份檔，搬家後到新網址匯入。' : '請下載備份檔，到新網址匯入。'}`}
      </p>
      <div className="site-notice-actions">
        {phase === 'after' && (
          <a className="button-link" href={MOVE.url}>
            前往 {site}
          </a>
        )}
        {phase === 'before' && !signedIn && onLogin && (
          <button className="primary small" onClick={onLogin}>
            登入
          </button>
        )}
        <button className="ghost small" onClick={backup}>
          下載備份
        </button>
        {phase === 'before' && (
          <button className="ghost small" onClick={dismiss}>
            今天不再提醒
          </button>
        )}
      </div>
      {status && <p role="status">{status}</p>}
    </section>
  )
}
