import { useEffect } from 'react'
import { dataUrl } from './bank'

const SEEN_KEY = 'nmle.title.seen.v1'

/** 每次打開網站先看到封面（同 galgame 的標題畫面）；同一個分頁重新整理不再出現 */
export function titleSeen(): boolean {
  try {
    return sessionStorage.getItem(SEEN_KEY) === '1'
  } catch {
    return false
  }
}

function markSeen() {
  try {
    sessionStorage.setItem(SEEN_KEY, '1')
  } catch {
    // 存不了就算了，重新整理時再顯示一次
  }
}

// 直式的螢幕（手機、平板直放）用另一張構圖（前後兩排、Logo 在上方）；styles.css 用同一個條件
const PORTRAIT_MEDIA = '(max-aspect-ratio: 1/1)'

// 網址要帶部署版本：圖片是 CacheFirst（vite.config.ts），不帶的話換了封面，用過網站的人還是看到快取裡的舊圖
const COVER = dataUrl('cover.webp')
const COVER_MOBILE = dataUrl('cover-mobile.webp')

/**
 * 開頭畫面：封面（Logo 已經在圖上）、一句話說明這是什麼網站、「開始」和「直接刷題」。
 * 電腦是 data/cover.webp，按鈕在右下角（芷薰的白袍下襬旁）；手機是 data/cover-mobile.webp，說明在 Logo 下面的天空，
 * 按鈕在下方的白袍下半、粉色的霧上。兩種都不會擋到臉。
 * 瀏覽器要使用者點過畫面才能播聲音，點「開始」剛好解鎖（audio.ts 在 pointerdown、keydown 時解鎖），進去就有 BGM。
 * onStart：進校園地圖（第一次會先看說明、選稱呼）；onQuick：跳過這些，馬上看到題目。
 */
export function TitleScreen({ onStart, onQuick }: { onStart: () => void; onQuick: () => void }) {
  const start = () => {
    markSeen()
    onStart()
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Enter' && e.key !== ' ') return
      if (e.target instanceof Element && e.target.closest('button')) return // 選到哪個按鈕就按哪個
      e.preventDefault()
      markSeen()
      onStart()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onStart])

  return (
    <main className="title-screen" onClick={start}>
      <div className="title-backdrop landscape" style={{ backgroundImage: `url(${COVER})` }} aria-hidden="true" />
      <div className="title-backdrop portrait" style={{ backgroundImage: `url(${COVER_MOBILE})` }} aria-hidden="true" />
      <div className="title-frame">
        <picture>
          <source media={PORTRAIT_MEDIA} srcSet={COVER_MOBILE} />
          <img className="title-cover" src={COVER} alt="醫師一階攻略～五位學姊陪你考過～：五位穿白袍的學姊站在櫻花樹下的醫學院前" />
        </picture>
        <div className="title-menu">
          <p className="title-note">
            <span>105–115 年歷屆試題</span>
            <span className="title-dot">・</span>
            <span>免費・不用登入</span>
          </p>
          <button
            className="title-start"
            onClick={(e) => {
              e.stopPropagation() // 外層也會 start，不要跑兩次
              start()
            }}
          >
            開始
          </button>
          <button
            className="title-quick"
            onClick={(e) => {
              e.stopPropagation()
              markSeen()
              onQuick()
            }}
          >
            直接刷題
          </button>
        </div>
      </div>
    </main>
  )
}
