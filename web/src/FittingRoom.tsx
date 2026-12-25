import { useEffect, useRef, useState } from 'react'
import './fitting.css'
import { goalText, STAGE_NAMES, type Affection } from './affection'
import { portraitUrl, type Character } from './characters'
import { Portrait, WornPortrait } from './CharacterStage'
import { useDialog } from './dialog'
import { STREAK_MIN_DAILY } from './messages'
import { outfitsOf, useOutfits, wear, worn, type Outfit, type OutfitCatalog, type OutfitStatus } from './outfits'
import { EARN } from './shop'
import { AffectionMeter } from './Story'

// 試衣間（12/25 Roger：造型要當賣點，要看得到全身、有試衣間的感覺）：
// - 立繪本來就是全身圖，這裡完整顯示。點一套就拉上簾子換好再拉開；還沒解鎖、書籤不夠的也能先試穿。
// - 試穿不會改變她平常的穿著，按「換上這套」或「送給她」才算。
// - 手機：簾子兩側就是操作區，左邊選學姊、右邊掛衣服，中間留給全身。電腦：衣服和說明在右邊一欄。

const CLOSE_MS = 280 // 簾子拉上的時間，和 fitting.css 的 .closed 一致
const MAX_WAIT_MS = 3000 // 圖太久沒載好就先拉開

// 試衣間裡可以換的表情（難過的不放）
const MOODS: [string, string][] = [
  ['normal', '平常'],
  ['happy', '開心'],
  ['shy', '害羞'],
  ['surprised', '驚訝'],
  ['pout', '鬧彆扭'],
  ['yandere', '眼神死'],
]

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

/** 圖片可以馬上畫出來時 resolve；載不到也 resolve（Portrait 會換成別張） */
function decoded(src: string) {
  const img = new Image()
  img.src = src
  return Promise.race([img.decode().catch(() => {}), sleep(MAX_WAIT_MS)])
}

export function HangerIcon() {
  return (
    <svg className="hanger-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M9.4 6.6a2.6 2.6 0 1 1 3.7 2.3c-.7.4-1.1.9-1.1 1.6v.6" />
      <path d="M12 11.1 3.5 16.7A1.3 1.3 0 0 0 4.2 19h15.6a1.3 1.3 0 0 0 .7-2.3Z" />
    </svg>
  )
}

/** 衣服下方的小標籤：價格或怎麼拿到 */
function tagOf(s: OutfitStatus, wearing: boolean) {
  switch (s.kind) {
    case 'owned':
      return wearing ? '穿著中' : '她的'
    case 'buy':
      return `🔖 ${s.price}`
    case 'stage':
      return `🔒 ${STAGE_NAMES[s.stage]}`
    case 'story':
      return '🔒 劇情'
  }
}

/** 還拿不到的話，差什麼 */
export function outfitNeed(s: OutfitStatus, balance: number) {
  if (s.kind === 'stage') return `好感度到「${STAGE_NAMES[s.stage]}」就能送`
  if (s.kind === 'story') return `看完「${STAGE_NAMES[s.stage]}」劇情就會收到`
  return s.kind === 'buy' && balance < s.price ? `還差 ${s.price - balance} 個書籤` : null
}

interface Props {
  characters: Character[]
  outfits: OutfitCatalog
  affections: Map<string, Affection>
  statusOf: (c: Character, o: Outfit) => OutfitStatus
  balance: number
  /** 一打開就看哪一位、哪一套；沒給就是第一位、她現在穿的 */
  initial: { character?: string; outfit?: string }
  /** 買下來送她：扣書籤並換上，回傳她的反應 */
  onBuy: (c: Character, o: Outfit) => { expression: string; text: string | null }
  onShare: (c: Character, o: Outfit, expression: string) => void
  onStudy: (c: Character) => void
  /** 好感度到了，這一階的劇情可以看（劇情服裝：只差去看那一段） */
  canWatch: (c: Character, stage: number) => boolean
  onStory: (c: Character, o: Outfit) => void
  onGifts: (c: Character) => void
  onClose: () => void
}

export function FittingRoom(props: Props) {
  const { characters, balance } = props
  const outfitState = useOutfits()
  const [cid, setCid] = useState(() => (characters.find((x) => x.id === props.initial.character) ?? characters[0])?.id ?? '')
  const [tryingId, setTryingId] = useState(props.initial.outfit ?? null) // null：她現在穿的那套
  const [mood, setMood] = useState('normal')
  const [near, setNear] = useState(false)
  const [asking, setAsking] = useState(false) // 按了「送給她」，等確認
  const [speech, setSpeech] = useState<string | null>(null) // 剛收到衣服時她說的話
  const [touched, setTouched] = useState(false) // 試穿過就不用再提示怎麼用
  const dialogRef = useDialog(props.onClose) // Esc、Tab、焦點（dialog.ts）
  const swipeFrom = useRef<{ x: number; y: number } | null>(null)

  const c = characters.find((x) => x.id === cid)
  const list = outfitsOf(props.outfits, cid)
  const wearingId = worn(cid, outfitState)?.id ?? list.find((x) => x.folder === null)?.id
  const o = list.find((x) => x.id === tryingId) ?? list.find((x) => x.id === wearingId) ?? list[0]

  // 台上穿著哪一套：和選的不一樣時簾子是拉上的，圖載好才換上、拉開。動到一半又點別套，直接換成最後點的那套
  const [shown, setShown] = useState<{ character: Character; outfit: Outfit } | null>(null)
  const closed = shown?.character.id !== c?.id || shown?.outfit.id !== o?.id
  useEffect(() => {
    if (!closed || !c || !o) return
    let alive = true
    const wait = shown && !reducedMotion() ? CLOSE_MS : 0 // 剛打開時簾子本來就是拉上的
    void Promise.all([sleep(wait), decoded(portraitUrl(c.id, 'normal', o.folder ?? undefined))]).then(() => {
      if (!alive) return
      setMood('normal')
      setShown({ character: c, outfit: o })
    })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c?.id, o?.id])

  if (!c || !o) return null

  const affection = props.affections.get(c.id)
  const status = props.statusOf(c, o)
  const on = status.kind === 'owned' && o.id === wearingId
  const need = outfitNeed(status, balance)
  const watchable = status.kind === 'story' && props.canWatch(c, status.stage) // 好感度夠了，只差去看劇情
  const moods = MOODS.filter(([id]) => c.expressions.includes(id))
  const moodName = moods.find(([id]) => id === mood)?.[1] ?? '平常'

  const reset = () => {
    setAsking(false)
    setSpeech(null)
    setTouched(true)
  }
  const choose = (id: string) => {
    if (id === cid) return
    setCid(id)
    setTryingId(null)
    reset()
  }
  const tryOn = (x: Outfit) => {
    if (x.id === o.id) return
    setTryingId(x.id)
    reset()
  }
  const step = (n: number) => tryOn(list[(list.indexOf(o) + n + list.length) % list.length])
  const nextMood = () => {
    const next = moods[(moods.findIndex(([id]) => id === mood) + 1) % moods.length][0]
    // 先載好再換，中間不會空一下
    void decoded(portraitUrl(c.id, next, o.folder ?? undefined)).then(() => setMood(next))
  }
  const send = () => {
    const r = props.onBuy(c, o)
    setAsking(false)
    dialogRef.current?.focus({ preventScroll: true }) // 按過的按鈕換掉了，焦點不要掉到畫面外
    setSpeech(r.text ?? '……謝謝。')
    void decoded(portraitUrl(c.id, r.expression, o.folder ?? undefined)).then(() => setMood(r.expression))
  }

  return (
    <div className="modal-backdrop fitting-backdrop" onClick={props.onClose}>
      <div
        className={closed ? 'fitting closed' : 'fitting'}
        role="dialog"
        aria-modal="true"
        aria-label="試衣間"
        ref={dialogRef}
        tabIndex={-1}
        style={{ '--char': c.color } as React.CSSProperties}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') step(1)
          else if (e.key === 'ArrowLeft') step(-1)
        }}
      >
        <div className="fit-head">
          <h2>試衣間</h2>
          <span className="shop-balance">
            <span aria-hidden>🔖</span> {Math.max(0, balance)}
            <span className="sr-only"> 個書籤</span>
          </span>
          <button className="ghost small" onClick={() => props.onGifts(c)}>
            買禮物
          </button>
          <button className="ghost small" onClick={props.onClose}>
            關閉
          </button>
          <p>每一套都能先試穿。寫題目賺書籤，喜歡就送她。</p>
        </div>

        {/* 點她可以拉近、拉遠（下面有一樣功能的按鈕，鍵盤用那個）；左右滑換衣服 */}
        <div
          className={near ? 'fit-stage near' : 'fit-stage'}
          onClick={() => setNear(!near)}
          onTouchStart={(e) => {
            swipeFrom.current = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null
          }}
          onTouchEnd={(e) => {
            const from = swipeFrom.current
            swipeFrom.current = null
            if (!from) return
            const dx = e.changedTouches[0].clientX - from.x
            const dy = e.changedTouches[0].clientY - from.y
            if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.5) step(dx < 0 ? 1 : -1)
          }}
        >
          <span className="fit-floor" aria-hidden />
          <span className="fit-curtain left" aria-hidden />
          <span className="fit-curtain right" aria-hidden />
          <div className="fit-figure">
            {shown && <Portrait character={shown.character} expression={mood} outfit={shown.outfit.folder ?? undefined} bust={shown.outfit.bust} decorative />}
          </div>
          <span className="fit-rod" aria-hidden />
          {!touched && !closed && <p className="fit-hint">點右邊的衣服試穿</p>}
          {speech && !closed && (
            <p className="fit-speech" role="status">
              {speech}
            </p>
          )}
        </div>

        <div className="fit-who" role="tablist" aria-label="幫誰換衣服">
          {characters.map((x) => (
            <button key={x.id} role="tab" aria-selected={x.id === c.id} style={{ '--char': x.color } as React.CSSProperties} onClick={() => choose(x.id)}>
              <span className="status-avatar">
                <WornPortrait character={x} expression="normal" decorative />
              </span>
              <span>{x.name}</span>
            </button>
          ))}
        </div>

        <ul className="fit-items" aria-label={`${c.name}的衣服`}>
          {list.map((x) => {
            const s = props.statusOf(c, x)
            return (
              <li key={x.id}>
                <button className={s.kind === 'stage' || s.kind === 'story' ? 'locked' : ''} aria-pressed={x.id === o.id} onClick={() => tryOn(x)}>
                  <span className="fit-mini">
                    <Portrait character={c} expression="normal" outfit={x.folder ?? undefined} bust={x.bust} decorative />
                  </span>
                  <span className="fit-name">{x.name}</span>
                  <span className="fit-tag">{tagOf(s, x.id === wearingId)}</span>
                </button>
              </li>
            )
          })}
        </ul>

        <div className="fit-panel">
          <div className="fit-title">
            <h3 aria-live="polite">{o.name}</h3>
            <button className="ghost small" onClick={() => setNear(!near)}>
              {near ? '看全身' : '近看'}
            </button>
            <button className="ghost small" onClick={nextMood}>
              表情：{moodName}
            </button>
          </div>
          <p className="fit-desc">{o.description}</p>
          {need ? (
            <div className="fit-need">
              <div>
                <strong>{need}</strong>
                {status.kind === 'buy' ? (
                  <>
                    <span className="fit-bar" aria-hidden>
                      <span style={{ width: `${(100 * Math.max(0, balance)) / status.price}%` }} />
                    </span>
                    <small>
                      第一次答對 +{EARN.firstCorrect}、按時複習 +{EARN.reviewPass}、一天寫滿 {STREAK_MIN_DAILY} 題 +{EARN.studyDay}
                    </small>
                  </>
                ) : (
                  affection &&
                  !watchable && (
                    <>
                      <AffectionMeter affection={affection} />
                      {affection.next && <small>下一階：{goalText(affection.next)}</small>}
                    </>
                  )
                )}
              </div>
              {watchable ? (
                <button className="primary" onClick={() => props.onStory(c, o)}>
                  去看劇情
                </button>
              ) : (
                <button className="primary" onClick={() => props.onStudy(c)}>
                  和她讀書
                </button>
              )}
            </div>
          ) : asking && status.kind === 'buy' ? (
            <div className="fit-act">
              <span>花 {status.price} 個書籤送給{c.name}？</span>
              <button className="ghost" onClick={() => setAsking(false)}>
                再想想
              </button>
              <button className="primary" autoFocus onClick={send}>
                送出
              </button>
            </div>
          ) : (
            <div className="fit-act">
              {status.kind === 'buy' ? (
                <button className="primary wide" onClick={() => setAsking(true)}>
                  送給她 <span aria-hidden>🔖</span> {status.price}
                </button>
              ) : (
                <>
                  <button className="ghost" onClick={() => props.onShare(c, o, mood)}>
                    分享這身穿搭
                  </button>
                  <button
                    className="primary"
                    disabled={on}
                    onClick={() => {
                      wear(c.id, o.folder === null ? null : o.id)
                      setTryingId(null)
                    }}
                  >
                    {on ? '穿著中' : '換上這套'}
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

/** 回合結束時提醒她的下一套衣服：剛賺到書籤，最想知道還差多少 */
export function NextOutfit({ character, outfit, status, balance, onOpen }: {
  character: Character
  outfit: Outfit
  status: OutfitStatus
  balance: number
  onOpen: () => void
}) {
  const need = outfitNeed(status, balance)
  return (
    <button className="next-outfit" style={{ '--char': character.color } as React.CSSProperties} onClick={onOpen}>
      <span className="fit-mini">
        <Portrait character={character} expression="normal" outfit={outfit.folder ?? undefined} bust={outfit.bust} decorative />
      </span>
      <span className="next-outfit-text">
        <span>{character.name}的下一套衣服</span>
        <strong>{outfit.name}</strong>
        {status.kind === 'buy' && (
          <span className="fit-bar" aria-hidden>
            <span style={{ width: `${Math.min(100, (100 * Math.max(0, balance)) / Math.max(1, status.price))}%` }} />
          </span>
        )}
        <span>{need ?? '書籤夠了，現在就能送她'}</span>
      </span>
      <span className="next-outfit-go">
        <HangerIcon />
        試穿
      </span>
    </button>
  )
}
