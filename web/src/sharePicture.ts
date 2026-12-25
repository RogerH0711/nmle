import { portraitUrl, type Character } from './characters'
import { PASS_SCORE } from './mock'
import { worn, type Outfit } from './outfits'
import type { ShareCard } from './shareCard'
import { SITE } from './site'

// 分享圖：在瀏覽器裡用 canvas 畫，不上傳。ShareDialog.tsx 負責預覽、下載和分享。
// 兩種：成績（內容由 shareCard.ts 決定）、試衣間的穿搭（FittingRoom.tsx）。圖上都沒有暱稱。

export const W = 1080
export const H = 1350 // 4:5，IG 貼文和限時動態都放得下
const PAD = 72
const FONT = "system-ui, -apple-system, 'Segoe UI', 'Noto Sans TC', 'Microsoft JhengHei', sans-serif"
const INK = '#ffffff'
const INK_2 = 'rgba(255, 255, 255, 0.72)'
const BAR = '#e8772e' // styles.css 的 --accent
const HOST = SITE.replace(/^https:\/\/|\/$/g, '')

export interface SharePicture {
  file: string // 下載的檔名
  alt: string // 給螢幕閱讀器的說明
  draw: () => Promise<HTMLCanvasElement>
}

function loadImage(src: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = src
  })
}

function newCanvas() {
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
  return { canvas, g, text }
}

// ---------- 成績 ----------

/** 她現在穿的那套的笑臉；缺圖退回原本的衣服，再沒有就不放立繪 */
async function happyPortrait(c: Character | undefined) {
  if (!c) return null
  const outfit = worn(c.id)?.folder
  return (outfit ? await loadImage(portraitUrl(c.id, 'happy', outfit)) : null) ?? (await loadImage(portraitUrl(c.id, 'happy')))
}

// 顏色和能力值面板一樣是深色底；文字都用白色系，橘色只用在長條（單一數列，不需要圖例）
function drawRecord(card: ShareCard, portrait: HTMLImageElement | null): HTMLCanvasElement {
  const { canvas, g, text } = newCanvas()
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
  text(HOST, W - PAD, H - 56, 28, { color: INK_2, align: 'right' })
  return canvas
}

/** character：角色模式才有，放在圖的右上角 */
export const recordPicture = (card: ShareCard, character?: Character): SharePicture => ({
  file: `nmle-${card.date}.png`,
  alt: [`${card.title}：${card.big} ${card.unit}`, ...card.lines, ...card.bars.map((b) => `${b.label} ${b.value}%`)].join('，'),
  draw: async () => drawRecord(card, await happyPortrait(character)),
})

// ---------- 穿搭 ----------

/** 兩個 #rrggbb 混色，t 是第一個佔的比例 */
function mix(a: string, b: string, t: number) {
  const at = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16)
  return `rgb(${[0, 1, 2].map((i) => Math.round(at(a, i) * t + at(b, i) * (1 - t))).join(' ')})`
}

/** 和試衣間一樣的布景：她的顏色的簾子、圓台，全身站在中間；衣服和她的名字寫在下面 */
function drawLook(c: Character, o: Outfit, portrait: HTMLImageElement | null): HTMLCanvasElement {
  const { canvas, g, text } = newCanvas()
  const stage = H - 226 // 台子的高度，下面是字

  const wall = g.createRadialGradient(W / 2, stage * 0.42, 40, W / 2, stage * 0.42, stage * 0.72)
  wall.addColorStop(0, '#fff7ea')
  wall.addColorStop(0.5, mix(c.color, '#ecdfce', 0.14))
  wall.addColorStop(1, mix(c.color, '#8d7a6c', 0.4))
  g.fillStyle = wall
  g.fillRect(0, 0, W, stage)

  const floor = g.createLinearGradient(0, stage - 128, 0, stage)
  floor.addColorStop(0, mix(c.color, '#6d4f3e', 0.18))
  floor.addColorStop(1, '#35241f')
  g.fillStyle = floor
  g.fillRect(0, stage - 128, W, 128)
  const disc = (y: number, fill: string) => {
    g.fillStyle = fill
    g.beginPath()
    g.ellipse(W / 2, y, 330, 46, 0, 0, Math.PI * 2)
    g.fill()
  }
  disc(stage - 82, mix(c.color, '#7d6250', 0.3))
  disc(stage - 96, mix(c.color, '#ead6bd', 0.14))

  if (portrait) {
    const h = stage - 124
    const w = (portrait.naturalWidth / portrait.naturalHeight) * h
    g.shadowColor = 'rgba(40, 20, 30, 0.3)'
    g.shadowBlur = 24
    g.shadowOffsetY = 10
    g.drawImage(portrait, (W - w) / 2, 44, w, h)
    g.shadowColor = 'transparent'
  }

  // 收在兩側的簾子
  const [dark, mid, light] = [mix(c.color, '#150b1d', 0.28), mix(c.color, '#1d1028', 0.6), mix(c.color, '#ffffff', 0.82)]
  const curtain = 138
  const fold = curtain / 4
  for (const x of [0, W - curtain]) {
    for (let i = 0; i < 4; i++) {
      const v = g.createLinearGradient(x + i * fold, 0, x + (i + 1) * fold, 0)
      v.addColorStop(0, dark)
      v.addColorStop(0.3, mid)
      v.addColorStop(0.5, light)
      v.addColorStop(0.7, mid)
      v.addColorStop(1, dark)
      g.fillStyle = v
      g.fillRect(x + i * fold, 0, fold + 1, stage)
    }
  }
  const shade = g.createLinearGradient(0, 0, 0, stage)
  shade.addColorStop(0, 'rgba(0, 0, 0, 0.42)')
  shade.addColorStop(0.14, 'rgba(0, 0, 0, 0)')
  shade.addColorStop(0.8, 'rgba(0, 0, 0, 0)')
  shade.addColorStop(1, 'rgba(0, 0, 0, 0.45)')
  g.fillStyle = shade
  g.fillRect(0, 0, curtain, stage)
  g.fillRect(W - curtain, 0, curtain, stage)
  g.fillStyle = '#ffd166' // 桿子
  g.fillRect(0, 0, W, 16)

  g.fillStyle = '#1f1929'
  g.fillRect(0, stage, W, H - stage)
  g.fillStyle = c.color
  g.fillRect(0, stage, W, 6)
  text(o.name, PAD, stage + 88, 60, { weight: 700 })
  text(`${c.name}　${c.title}`, PAD, stage + 138, 32, { color: INK_2 })
  text('醫師一階攻略', PAD, H - 36, 28, { weight: 600 })
  text(HOST, W - PAD, H - 36, 28, { color: INK_2, align: 'right' })
  return canvas
}

export const lookPicture = (c: Character, o: Outfit, expression: string): SharePicture => ({
  file: `nmle-${o.id.replace('_', '-')}.png`,
  alt: `${c.name}穿著「${o.name}」的全身圖`,
  draw: async () => {
    const outfit = o.folder ?? undefined
    return drawLook(c, o, (await loadImage(portraitUrl(c.id, expression, outfit))) ?? (await loadImage(portraitUrl(c.id, 'normal', outfit))))
  },
})
