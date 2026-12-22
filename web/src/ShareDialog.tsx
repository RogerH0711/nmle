import { useEffect, useState } from 'react'
import { portraitUrl, type Character } from './characters'
import { useDialog } from './dialog'
import { worn } from './outfits'
import { PASS_SCORE } from './mock'
import type { ShareCard } from './shareCard'
import { SITE } from './site'

// 成績分享圖：在瀏覽器裡用 canvas 畫，不上傳。內容由 shareCard.ts 決定。
// 顏色和能力值面板一樣是深色底；文字都用白色系，橘色只用在長條（單一數列，不需要圖例）。

const W = 1080
const H = 1350 // 4:5，IG 貼文和限時動態都放得下
const PAD = 72
const FONT = "system-ui, -apple-system, 'Segoe UI', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
const INK = '#ffffff'
const INK_2 = 'rgba(255, 255, 255, 0.72)'
const BAR = '#e8772e' // styles.css 的 --accent

function loadImage(src: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = src
  })
}

/** 她現在穿的那套的笑臉；缺圖退回原本的衣服，再沒有就不放立繪 */
async function loadPortrait(c: Character | undefined) {
  if (!c) return null
  const outfit = worn(c.id)?.folder
  return (outfit ? await loadImage(portraitUrl(c.id, 'happy', outfit)) : null) ?? (await loadImage(portraitUrl(c.id, 'happy')))
}

function draw(card: ShareCard, portrait: HTMLImageElement | null): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const g = canvas.getContext('2d')!
  const text = (s: string, x: number, y: number, size: number, { weight = 400, color = INK, align = 'left' as CanvasTextAlign, max = W - PAD - x } = {}) => {
    g.font = `${weight} ${size}px ${FONT}`
    g.fillStyle = color
    g.textAlign = align
    g.fillText(s, x, y, align === 'left' ? max : undefined)
    return g.measureText(s).width
  }

  const bg = g.createLinearGradient(0, 0, W * 0.4, H)
  bg.addColorStop(0, '#2a2438')
  bg.addColorStop(1, '#15131c')
  g.fillStyle = bg
  g.fillRect(0, 0, W, H)

  // 下半部的長條：列數決定列高，最多 10 科
  const n = card.bars.length
  const pitch = Math.min(72, 440 / Math.max(n, 1))
  const top = H - 130 - n * pitch
  const labelW = 262 // 放得下「胚胎及發育生物學」
  const x0 = PAD + labelW
  const full = W - PAD - 110 - x0 // 右邊留給數字

  // 立繪放右上，只畫到長條區上方，底部淡出
  if (portrait) {
    const w = 620
    const h = (portrait.naturalHeight / portrait.naturalWidth) * w
    const bottom = top - 110
    const layer = document.createElement('canvas')
    layer.width = W
    layer.height = bottom
    const l = layer.getContext('2d')!
    l.drawImage(portrait, W - w + 40, 70, w, h)
    l.globalCompositeOperation = 'destination-out'
    const fade = l.createLinearGradient(0, bottom - 160, 0, bottom)
    fade.addColorStop(0, 'rgba(0, 0, 0, 0)')
    fade.addColorStop(1, 'rgba(0, 0, 0, 1)')
    l.fillStyle = fade
    l.fillRect(0, bottom - 160, W, 160)
    g.drawImage(layer, 0, 0)
  }

  const textMax = portrait ? 520 : W - 2 * PAD // 左邊的字不要壓到立繪的臉
  text('醫師一階攻略', PAD, 104, 34, { weight: 600, color: INK_2 })
  text(card.title, PAD, 176, 44, { weight: 600, max: textMax })
  g.font = `700 220px ${FONT}`
  const size = Math.min(220, (220 * textMax) / g.measureText(card.big).width)
  text(card.big, PAD - 6, 390, size, { weight: 700 })
  text(card.unit, PAD, 456, 44, { weight: 600, max: textMax })
  card.lines.forEach((s, i) => text(s, PAD, 526 + i * 52, 34, { color: INK_2, max: textMax }))

  // 及格線：虛線畫在長條上面，名稱和數字寫在上端
  text(card.barsTitle, PAD, top - 56, 34, { weight: 600 })
  const passX = x0 + (PASS_SCORE / 100) * full
  text(`及格 ${PASS_SCORE}%`, passX, top - 10, 24, { color: INK_2, align: 'center' })
  card.bars.forEach((b, i) => {
    const y = top + i * pitch + pitch / 2
    const thick = Math.min(24, pitch * 0.5)
    text(b.label, PAD, y + 10, 30, { max: labelW - 18 })
    const w = Math.max((b.value / 100) * full, 2)
    g.fillStyle = BAR
    g.beginPath()
    g.roundRect(x0, y - thick / 2, w, thick, [0, 6, 6, 0])
    g.fill()
    text(`${b.value}%`, x0 + w + 14, y + 11, 32, { weight: 600 })
  })
  g.strokeStyle = INK_2
  g.lineWidth = 2
  g.setLineDash([8, 6])
  g.beginPath()
  g.moveTo(passX, top)
  g.lineTo(passX, top + n * pitch)
  g.stroke()

  text(card.date.replaceAll('-', '/'), PAD, H - 56, 28, { color: INK_2 })
  text(SITE.replace(/^https:\/\/|\/$/g, ''), W - PAD, H - 56, 28, { color: INK_2, align: 'right' })
  return canvas
}

/** character：角色模式才有，放在圖的右上角 */
export function ShareDialog({ card, character, onClose }: { card: ShareCard; character?: Character; onClose: () => void }) {
  const [image, setImage] = useState<{ url: string; file: File } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const dialogRef = useDialog(onClose) // Esc、Tab、焦點（dialog.ts）

  useEffect(() => {
    let alive = true
    void loadPortrait(character).then((portrait) => {
      if (!alive) return
      const canvas = draw(card, portrait)
      canvas.toBlob((blob) => {
        if (!alive) return
        if (!blob) return setError('這個瀏覽器畫不出圖片，請換一個瀏覽器再試。')
        // 預覽用 data: 網址：CSP 的 img-src 不允許 blob:，而且手機可以長按預覽圖直接存
        setImage({ url: canvas.toDataURL('image/png'), file: new File([blob], `nmle-${card.date}.png`, { type: 'image/png' }) })
      }, 'image/png')
    })
    return () => {
      alive = false
    }
  }, [card, character])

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
  const summary = [`${card.title}：${card.big} ${card.unit}`, ...card.lines, ...card.bars.map((b) => `${b.label} ${b.value}%`)].join('，')

  return (
    <div className="modal-backdrop share-backdrop" onClick={onClose}>
      <div className="modal share" role="dialog" aria-modal="true" aria-label="分享圖" ref={dialogRef} tabIndex={-1} onClick={(e) => e.stopPropagation()}>
        <h2>分享圖</h2>
        {image ? <img className="share-preview" src={image.url} width={W} height={H} alt={summary} /> : <p className="center-note">{error ? '' : '產生圖片中…'}</p>}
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
