import type { CSSProperties, ReactNode } from 'react'
import { dataUrl } from './bank'
import { PORTRAIT_WIDTH, portraitUrl, type Character } from './characters'
import { backgroundUrl } from './stories'
import { STAGE_NAMES } from './affection'
import { INTERVALS } from './review'
import { SHORT_SUBJECTS } from './subjectNames'
import { COMIC, PINS, SAMPLE } from './comicText'
import type { PaperInfo } from './types'
import './comic.css'

// 漫畫版「怎麼玩」（12/25 Roger：請學姊們用漫畫說明，圖文並茂，比自己看一堆文字有趣）。
// 格子用 CSS 排，圖沿用現有的立繪和背景；字是真的文字，手機、深色模式、放大字、螢幕閱讀器都能用。
// 手機一格一格往下，寬螢幕中間四格排成兩欄。圖都是裝飾（alt=""），意思都寫在字裡。
// 說話的人是 art/comic_art.py 從立繪合成的 data/comic/*.webp：人物外的白邊畫在圖裡，用 CSS 的 filter 慢手機會卡。

const img = (src: string, props: { className?: string; style?: CSSProperties } = {}) => (
  <img src={src} alt="" className={props.className} style={props.style} loading="lazy" decoding="async" />
)

const art = (name: string) => dataUrl(`comic/${name}.webp`)
const WIDE = '(min-width: 720px)' // 和 comic.css 排兩欄的條件一樣

/** 胸像在立繪上的範圍（characters.json 的 bust），換成佔圖寬的比例給 comic.css 算位置 */
function bustVars(c: Character): CSSProperties {
  const b = c.bust ?? { x: 0, y: 0, w: PORTRAIT_WIDTH }
  return { '--bx': b.x / PORTRAIT_WIDTH, '--by': b.y / PORTRAIT_WIDTH, '--bw': b.w / PORTRAIT_WIDTH } as CSSProperties
}

/** 格子裡說話的人：放多大、胸像放在哪裡寫在 comic.css（--s、--x、--y） */
const Fig = ({ c }: { c: Character | undefined }) => (c ? img(art(c.id), { className: 'cp-fig', style: bustVars(c) }) : null)

/** 地圖標記的小圖：只露出臉 */
const Face = ({ c }: { c: Character }) => img(portraitUrl(c.id, 'normal'), { className: 'cp-face-img', style: bustVars(c) })

/**
 * 集中線：外粗內尖的三角形，都指向五個人的位置。每條的角度、粗細、長短有一點亂（固定的亂數，每次都一樣），才像手畫的。
 * 用一條 SVG path 畫，不用 CSS 的 conic-gradient：那個要逐像素算，四層疊起來慢手機會卡（12/25 量過）。
 */
function rays(count: number, seed: number, thick: [number, number], inner: [number, number]) {
  let state = seed
  const random = (lo: number, hi: number) => {
    state = (state * 16807) % 2147483647
    return lo + (state / 2147483647) * (hi - lo)
  }
  const at = (degree: number, r: number) => {
    const a = (degree * Math.PI) / 180
    return `${(50 + r * Math.cos(a)).toFixed(1)} ${(68 + r * Math.sin(a)).toFixed(1)}`
  }
  return Array.from({ length: count }, (_, i) => {
    const a = ((i + random(-0.35, 0.35)) * 360) / count
    const w = random(...thick)
    return `M${at(a, random(...inner))}L${at(a - w, 130)}L${at(a + w, 130)}Z`
  }).join('')
}
const WHITE_RAYS = rays(46, 7, [0.9, 2.1], [8, 26])
const INK_RAYS = rays(58, 21, [0.25, 0.8], [40, 62])

/** 對話框。名牌是說話的人；尾巴（SVG）的方向由 className 決定 */
function Say({ who, className = '', children }: { who: Character | undefined; className?: string; children: ReactNode }) {
  return (
    <p className={`cp-say ${className}`} style={{ '--char': who?.color } as CSSProperties}>
      {who && (
        <span className="cp-who">
          {who.name}
          <span className="sr-only">：</span>
        </span>
      )}
      {children}
      <svg className="cp-tail" viewBox="0 0 44 40" aria-hidden="true">
        <path d="M3 3 C 6 17, 16 30, 41 37 C 28 27, 25 16, 26 3" />
      </svg>
    </p>
  )
}

/** 一格：frame 是裁成斜邊的底圖和墨線，cast 是人物（頭可以超出上緣），剩下的是字 */
function Panel({ name, art, cast, children }: { name: string; art?: ReactNode; cast?: ReactNode; children: ReactNode }) {
  return (
    <li className={`cp cp-${name}`}>
      <div className="cp-frame" aria-hidden="true">
        <div className="cp-art">{art}</div>
      </div>
      {cast && (
        <div className="cp-cast" aria-hidden="true">
          {cast}
        </div>
      )}
      {children}
    </li>
  )
}

interface Props {
  characters: Character[]
  papers: PaperInfo[]
  roundSize: number
}

/** 還在封面時先載入第一格的圖和字型，按「開始」就看得到完整的畫面。等封面自己載完才開始，不跟它搶網路 */
export function preloadComic() {
  const load = () => {
    document.fonts?.load("1em 'NMLE Comic'", COMIC.open.say).catch(() => {}) // 載不到就用系統字型
    new Image().src = art(window.matchMedia(WIDE).matches ? 'open-wide' : 'open')
  }
  if (document.readyState === 'complete') load()
  else window.addEventListener('load', load, { once: true })
}

export function GuideComic({ characters, papers, roundSize }: Props) {
  const who = (id: string) => characters.find((c) => c.id === id)
  const years = papers.map((p) => p.year)
  const total = papers.reduce((n, p) => n + p.count, 0)
  const letters = ['A', 'B', 'C', 'D']

  return (
    <ol className="comic" aria-label="漫畫：五位學姊說明怎麼玩">
      <Panel
        name="open"
        art={
          <svg className="cp-rays" viewBox="0 0 100 100" preserveAspectRatio="none">
            <path d={WHITE_RAYS} fill="#fff" />
            <path d={INK_RAYS} />
          </svg>
        }
        cast={
          <picture>
            <source media={WIDE} srcSet={art('open-wide')} />
            <img className="cp-group" src={art('open')} alt="" />
          </picture>
        }
      >
        <p className="cp-note">{COMIC.open.note(Math.min(...years), Math.max(...years), total)}</p>
        <Say who={who('yiqing')} className="tail-down">
          {COMIC.open.say}
        </Say>
      </Panel>

      <Panel name="map" cast={<Fig c={who('jingcheng')} />}>
        <p className="cp-note">{COMIC.map.note(roundSize)}</p>
        <div className="cp-campus">
          <div>
            {img(backgroundUrl('campus_map_tall'))}
            <ul>
              {characters.map((c) => {
                const at = PINS[c.location ?? '']
                if (!at) return null
                return (
                  <li key={c.id} className="cp-pin" style={{ '--char': c.color, '--px': at[0], '--py': at[1] } as CSSProperties}>
                    <span className="cp-face" aria-hidden="true">
                      <Face c={c} />
                    </span>
                    <span className="cp-tag">
                      <strong>{c.name}</strong> {c.subjects.map((s) => SHORT_SUBJECTS[s] ?? s).join('、')}
                    </span>
                  </li>
                )
              })}
            </ul>
          </div>
        </div>
        <Say who={who('jingcheng')} className="tail-right">
          {COMIC.map.say}
        </Say>
      </Panel>

      <Panel name="answer" cast={<Fig c={who('fei')} />}>
        <p className="cp-note">{COMIC.answer.note}</p>
        <div className="cp-quiz">
          <p className="cp-source">{SAMPLE.source}</p>
          <p className="cp-stem">{SAMPLE.stem}</p>
          <ul>
            {SAMPLE.options.map((o, i) => (
              <li key={o} className={i === SAMPLE.answer ? 'right' : i === SAMPLE.picked ? 'wrong' : undefined}>
                <b>{letters[i]}</b> {o}
                {i === SAMPLE.answer && (
                  <span className="cp-mark">
                    <span aria-hidden="true">✓</span>
                    <span className="sr-only">（正解）</span>
                  </span>
                )}
                {i === SAMPLE.picked && (
                  <span className="cp-mark">
                    <span aria-hidden="true">✕</span>
                    <span className="sr-only">（你選的，答錯）</span>
                  </span>
                )}
              </li>
            ))}
          </ul>
          <p className="cp-more" aria-hidden="true">
            看詳解
          </p>
        </div>
        <Say who={who('fei')} className="tail-right">
          {COMIC.answer.say}
        </Say>
      </Panel>

      <Panel name="review" art={img(backgroundUrl('library'), { className: 'cp-bg' })} cast={<Fig c={who('ying')} />}>
        <p className="cp-note">{COMIC.review.note}</p>
        <Say who={who('ying')} className="tail-left">
          {COMIC.review.say}
        </Say>
        <ul className="cp-days">
          {INTERVALS.map((n) => (
            <li key={n}>{COMIC.review.days(n)}</li>
          ))}
        </ul>
      </Panel>

      <Panel name="close" art={img(backgroundUrl('cafe'), { className: 'cp-bg' })} cast={<Fig c={who('zhixun')} />}>
        <p className="cp-note">{COMIC.close.note}</p>
        <Say who={who('zhixun')} className="tail-right">
          {COMIC.close.say}
        </Say>
        <ul className="cp-stages">
          {STAGE_NAMES.slice(0, -1).map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </Panel>

      <Panel
        name="end"
        art={
          <div className="cp-slices">
            {characters.map((c) => (
              <div key={c.id} style={{ '--char': c.color } as CSSProperties}>
                {img(portraitUrl(c.id, 'normal'), { className: 'cp-fig', style: bustVars(c) })}
              </div>
            ))}
          </div>
        }
      >
        <Say who={who('yiqing')} className="tail-left">
          {COMIC.end.say}
        </Say>
        <p className="cp-aside">
          <span className="sr-only">{who('fei')?.name}：</span>
          {COMIC.end.aside}
        </p>
      </Panel>
    </ol>
  )
}
