import { useEffect } from 'react'

/** 載入失敗的原因，畫面和通知共用 */
export const loadErrorReason = () =>
  navigator.onLine ? '可能是訊號不好，請再試一次。' : '現在沒有網路。這台裝置開過的內容可以繼續用，其他的要連上網路。'

/**
 * 載入失敗的說明和「再試一次」，連上網路時會自己再試。
 * 不要只寫「請重新整理」：加到主畫面的 iPhone 沒有重新整理鍵。
 */
export function LoadError({ what, onRetry }: { what: string; onRetry: () => void }) {
  useEffect(() => {
    window.addEventListener('online', onRetry)
    return () => window.removeEventListener('online', onRetry)
  }, [onRetry])

  return (
    <div className="load-error" role="alert">
      <p>
        {what}載入失敗。{loadErrorReason()}
      </p>
      <button className="ghost small" onClick={onRetry}>
        再試一次
      </button>
    </div>
  )
}
