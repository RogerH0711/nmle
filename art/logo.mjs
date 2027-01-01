// 標誌原圖：五片愛心花瓣排成一朵櫻花，每片一位學姊，背景是封面的天空（12/31 Roger 選的 2 號）。
// 五片一樣大、沒有主角；顏色是代表色；中間的加號是醫療，也是加分。設計見 docs/design.md「標誌與網站圖示」。
// 輸出 art/logo.webp、logo-maskable.webp（花縮小，Android 裁成圓形也切不到），再跑 art/icons.py 做成網站圖示。
// 素材在 art/bakeoff/logo/（臉是從封面圖層裁的去背圖，不進 repo，只有家裡 Windows 有）。
// 用法：node art/logo.mjs（用 web/ 裝的 Playwright 和電腦上的 Edge）
import { readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const path = (p) => fileURLToPath(new URL(p, import.meta.url))
const { chromium } = createRequire(path('../web/package.json'))('playwright')
const embed = (file, type) => `data:image/${type};base64,${readFileSync(path(`./bakeoff/logo/${file}`)).toString('base64')}`

// 從正上方順時針。at：兩眼中點的位置微調 [離中心多遠, 橫移, 直移]，單位是花瓣的長度
const PETALS = [
  { id: 'yiqing', color: '#e8772e', at: [0.64, 0.02, 0] },
  { id: 'fei', color: '#d23c4a', at: [0.64, -0.02, -0.02] },
  { id: 'zhixun', color: '#8a63c9', at: [0.64, 0.02, 0] },
  { id: 'jingcheng', color: '#3b6fd4', at: [0.64, 0.035, 0] },
  { id: 'ying', color: '#3d9a5b', at: [0.64, 0.035, -0.02] },
]
const HEART = 'M0,0 C-.12,-.14 -.46,-.36 -.505,-.665 C-.54,-.90 -.35,-1.0 -.19,-1.0 C-.08,-1.0 0,-.945 0,-.87 C0,-.945 .08,-1.0 .19,-1.0 C.35,-1.0 .54,-.90 .505,-.665 C.46,-.36 .12,-.14 0,0 Z'
const WEDGE = 'M0,-.036 L-.9,-1.2747 L.9,-1.2747 Z' // 每片只畫在自己的 72 度裡，中間留一條白縫
const PLUS = 'M-.034,-.1 h.068 v.066 h.066 v.068 h-.066 v.066 h-.068 v-.066 h-.066 v-.068 h.066 Z'
const FACE = 1.16 // 臉的裁圖（700 px，兩眼中點在 y = 345）有多寬
const mix = (a, b, t) =>
  '#' + [1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, '0')).join('')

/** scale：花瓣的長度（px），畫布是 1024 */
function logo(scale) {
  let defs = `<clipPath id="wedge"><path d="${WEDGE}"/></clipPath>`
  let border = ''
  let petals = ''
  PETALS.forEach(({ id, color, at: [r, dx, dy] }, i) => {
    const a = (i * 72 * Math.PI) / 180
    const [x, y] = [Math.sin(a) * r + dx, -Math.cos(a) * r + dy]
    defs += `<clipPath id="c-${id}"><path d="${HEART}" clip-path="url(#wedge)"/></clipPath>
      <radialGradient id="g-${id}" gradientUnits="userSpaceOnUse" cx="${x}" cy="${y - 0.12}" r=".62"><stop offset="0" stop-color="${mix(color, '#ffffff', 0.72)}"/><stop offset="1" stop-color="${mix(color, '#ffffff', 0.27)}"/></radialGradient>`
    border += `<path d="${HEART}" transform="rotate(${i * 72})" fill="#fff" stroke="#fff" stroke-width=".125" stroke-linejoin="round"/>`
    // 外層轉到花瓣的方向套剪裁，裡面再轉回來，臉才是正的
    petals += `<g transform="rotate(${i * 72})"><g clip-path="url(#c-${id})"><g transform="rotate(${-i * 72})"><rect x="-1.2" y="-1.2" width="2.4" height="2.4" fill="url(#g-${id})"/><image href="${embed(`face-${id}.png`, 'png')}" x="${x - FACE / 2}" y="${y - (FACE * 345) / 700}" width="${FACE}" height="${FACE}"/></g></g></g>`
  })
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">
    <defs>${defs}<filter id="shadow" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy=".02" stdDeviation=".04" flood-color="#141935" flood-opacity=".5"/></filter></defs>
    <image href="${embed('bg-sky.jpg', 'jpeg')}" width="1024" height="1024"/>
    <g transform="translate(512,${512 + Math.round(0.088 * scale)}) scale(${scale})"><g filter="url(#shadow)">${border}</g>${petals}
      <circle r=".165" fill="#fff"/><path d="${PLUS}" fill="#1b2244" stroke="#1b2244" stroke-width=".02" stroke-linejoin="round"/></g></svg>`
}

const browser = await chromium.launch({ channel: 'msedge' })
const page = await browser.newPage({ viewport: { width: 1024, height: 1024 } })
for (const [name, scale] of [['logo', 425], ['logo-maskable', 345]]) {
  await page.setContent(`<style>body { margin: 0 }</style>${logo(scale)}`)
  await page.waitForTimeout(200)
  const png = (await page.screenshot()).toString('base64')
  const webp = await page.evaluate(async (data) => {
    const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob())
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 1024
    canvas.getContext('2d').drawImage(image, 0, 0)
    return canvas.toDataURL('image/webp', 0.95).split(',')[1]
  }, png)
  writeFileSync(path(`./${name}.webp`), Buffer.from(webp, 'base64'))
}

// 分頁的圖示很小，臉會糊掉，用同樣排列的五顆愛心。向量檔放在 web/src/，標題列也用同一張（Brand.tsx）
await page.setContent(`<style>body { margin: 0 }</style>${readFileSync(path('../web/src/logo-hearts.svg'), 'utf-8')}`)
await page.screenshot({ path: path('./logo-hearts.png') })
await browser.close()
