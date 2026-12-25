import { useEffect, useState } from 'react'
import { useDialog } from './dialog'
import { H, W, type SharePicture } from './sharePicture'

/** 分享圖的預覽、下載、分享。畫圖在 sharePicture.ts */
export function ShareDialog({ picture, onClose }: { picture: SharePicture; onClose: () => void }) {
  const [image, setImage] = useState<{ url: string; file: File } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const dialogRef = useDialog(onClose) // Esc、Tab、焦點（dialog.ts）

  useEffect(() => {
    let alive = true
    void picture.draw().then((canvas) => {
      if (!alive) return
      canvas.toBlob((blob) => {
        if (!alive) return
        if (!blob) return setError('這個瀏覽器畫不出圖片，請換一個瀏覽器再試。')
        // 預覽用 data: 網址：CSP 的 img-src 不允許 blob:，而且手機可以長按預覽圖直接存
        setImage({ url: canvas.toDataURL('image/png'), file: new File([blob], picture.file, { type: 'image/png' }) })
      }, 'image/png')
    })
    return () => {
      alive = false
    }
  }, [picture])

  const canShare = !!image && !!navigator.canShare?.({ files: [image.file] })
  const share = () => {
    if (!image) return
    navigator.share({ files: [image.file] }).catch((e: unknown) => {
      if (!(e instanceof DOMException && e.name === 'AbortError')) setError('沒辦法直接分享，請下載圖片，或長按圖片儲存。')
    })
  }
  const download = () => {
    if (!image) return
    const a = document.createElement('a')
    a.href = image.url
    a.download = image.file.name
    document.body.append(a)
    a.click()
    a.remove()
  }

  return (
    <div className="modal-backdrop share-backdrop" onClick={onClose}>
      <div className="modal share" role="dialog" aria-modal="true" aria-label="分享圖" ref={dialogRef} tabIndex={-1} onClick={(e) => e.stopPropagation()}>
        <h2>分享圖</h2>
        {image ? <img className="share-preview" src={image.url} width={W} height={H} alt={picture.alt} /> : <p className="center-note">{error ? '' : '產生圖片中…'}</p>}
        <p className="goal-note" role="status">
          {error ?? '圖上沒有你的暱稱。圖片在你的裝置上產生，不會上傳。'}
        </p>
        <div className="confirm-actions">
          <button className="ghost small" onClick={onClose}>
            關閉
          </button>
          <button className={canShare ? 'ghost small' : 'primary small'} onClick={download} disabled={!image}>
            下載圖片
          </button>
          {canShare && (
            <button className="primary small" onClick={share}>
              分享
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
