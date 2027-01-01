import { useEffect, useState } from 'react'
import { playVoice, preloadVoice, stopVoice } from './audio'
import { useDialog } from './dialog'
import { fillPlayer, type Character } from './characters'
import { Portrait, usePreloadPortraits } from './CharacterStage'
import { goalText, STAGE_NAMES, type Affection } from './affection'
import type { PlayerTitle } from './player'
import { backgroundUrl, sceneId, storyTimeline, type Scene, type StoryLine } from './stories'
import { sceneExpressions, upcomingVoices } from './storyRules'

// 背景圖還沒做好時改用漸層色，載入失敗的不要每次重抓
const missingBg = new Set<string>()

// 自動播放：字打完後每句停留的時間，依字數加長；快轉固定很短
const autoDelay = (text: string) => 1200 + text.length * 40
const FAST_DELAY = 250
// 有配音的句子：自動播放等語音念完，再停這麼久才換下一句
const VOICE_DELAY = 600

// 文字逐字出現：每個字的間隔，句尾標點多停一下
const CHAR_DELAY = 30
const PAUSE_DELAY = 180
const PAUSE_AFTER = '。！？…，'

// 系統設定「減少動態效果」時，文字直接整句出現
const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

type Mode = 'manual' | 'auto' | 'fast'

/**
 * 劇情播放：點一下（或 Enter、空白鍵）下一句，← 上一句，Esc 跳過。字還在逐字出現時，點一下先把整句顯示完。
 * 控制列有自動、快轉、紀錄（回看前面的台詞）。不需要存檔、讀檔：看過的劇情隨時可以從「劇情」清單重看。
 */
export function StoryPlayer(props: {
  character: Character
  scene: Scene
  player: PlayerTitle
  affection?: Affection
  onClose: () => void
}) {
  const { character, scene, player, affection, onClose } = props
  const [picks, setPicks] = useState<number[]>([]) // 依序選了哪個選項
  const [pos, setPos] = useState(0)
  const [mode, setMode] = useState<Mode>('manual')
  const [backlog, setBacklog] = useState(false)
  const [, rerender] = useState(0)
  usePreloadPortraits(character.id, sceneExpressions(scene.lines, character.id), scene.outfit)

  const timeline = storyTimeline(scene.lines, picks)
  const line = timeline[pos]
  const choosing = line.speaker === 'choice'
  const last = !choosing && pos >= timeline.length - 1
  const shownLines = timeline.slice(0, pos + 1)

  // 旁白和玩家說話時，角色維持上一個表情；角色第一次說話前不顯示立繪
  const expression = [...shownLines].reverse().find((l) => l.speaker === character.id && l.expression)?.expression ?? 'normal'
  const shown = shownLines.some((l) => l.speaker === character.id)

  // 逐字出現：記下目前這句（第幾個選擇之後的第幾句）打到第幾個字，換句就從頭打
  const text = choosing ? '' : fillPlayer(line.text ?? '', player)
  const chars = Array.from(text)
  const lineKey = `${picks.length}:${pos}`
  const [typing, setTyping] = useState({ key: lineKey, count: 0 })
  const count = mode === 'fast' || reducedMotion() ? chars.length : typing.key === lineKey ? typing.count : 0
  const typed = count >= chars.length
  const finishTyping = () => setTyping({ key: lineKey, count: chars.length })

  useEffect(() => {
    if (typed || backlog) return
    const delay = PAUSE_AFTER.includes(Array.from(text)[count - 1] ?? '') ? PAUSE_DELAY : CHAR_DELAY
    const t = setTimeout(() => setTyping({ key: lineKey, count: count + 1 }), delay)
    return () => clearTimeout(t)
  }, [typed, backlog, lineKey, count, text])

  // 配音：換到角色有 id 的台詞就念（旁白、玩家不配音）；快轉時不念。換句、關掉劇情時停掉上一句
  const voiceId = !choosing && line.speaker === character.id ? line.id : undefined
  const fast = mode === 'fast'
  const [voiced, setVoiced] = useState<{ key: string; played: boolean } | null>(null)
  useEffect(() => {
    if (fast || !voiceId) {
      stopVoice()
      setVoiced({ key: lineKey, played: false })
      return
    }
    let alive = true
    void playVoice(voiceId, player).then((played) => alive && setVoiced({ key: lineKey, played }))
    return () => {
      alive = false
    }
  }, [lineKey, voiceId, fast, player])
  useEffect(() => stopVoice, [])
  const voiceDone = voiced?.key === lineKey
  // 後面幾句先下載，按到的時候才念得出來。用字串當依賴：timeline 每次都是新的陣列
  const upcoming = fast ? '' : upcomingVoices(timeline, pos, character.id).join()
  useEffect(() => {
    if (upcoming) void preloadVoice(upcoming.split(','), player)
  }, [upcoming, player])

  const next = () => {
    if (choosing || backlog) return
    if (!typed) finishTyping()
    else if (last) onClose()
    else setPos(pos + 1)
  }

  // 往回看的句子直接整句顯示
  const back = () => {
    const p = Math.max(0, pos - 1)
    setPos(p)
    setTyping({ key: `${picks.length}:${p}`, count: Infinity })
  }

  const choose = (i: number) => {
    setPicks([...picks, i])
    setPos(pos + 1) // 跳過「玩家說出選項」那一句（剛點過），直接看她的回應
  }

  // 自動、快轉：字打完、語音念完才開始計時，遇到選項或最後一句就停下來
  useEffect(() => {
    if (mode === 'manual' || backlog || choosing || !typed || !voiceDone) return
    if (last) {
      setMode('manual')
      return
    }
    const delay = mode === 'fast' ? FAST_DELAY : voiced?.played ? VOICE_DELAY : autoDelay(text)
    const t = setTimeout(() => setPos((p) => p + 1), delay)
    return () => clearTimeout(t)
  }, [mode, backlog, choosing, typed, voiceDone, voiced, last, pos, text])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // 用 Tab 選到自動、紀錄、跳過這些按鈕時，Enter 和空白鍵是按那個按鈕，不是下一句
      const onButton = e.target instanceof Element && !!dialogRef.current?.contains(e.target) && !!e.target.closest('button')
      if (onButton && !backlog && (e.key === 'Enter' || e.key === ' ')) return
      if (backlog) {
        if (e.key === 'Escape' || e.key === 'Enter' || e.key === ' ') setBacklog(false)
        else return
      } else if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowRight') next()
      else if (e.key === 'ArrowLeft') back()
      else if (e.key === 'Escape') onClose()
      else if (choosing && '123'.includes(e.key) && line.options?.[Number(e.key) - 1]) choose(Number(e.key) - 1)
      else return
      e.preventDefault()
      e.stopPropagation()
    }
    window.addEventListener('keydown', onKey, true) // 搶在作答的快捷鍵之前
    return () => window.removeEventListener('keydown', onKey, true)
  })

  const bg = backgroundUrl(scene.background)
  const nameOf = (l: StoryLine) => (l.speaker === character.id ? character.name : l.speaker === 'player' ? '我' : null)
  // 選項出現時，對話框留著上一句台詞
  const textLine = choosing ? [...shownLines].reverse().find((l) => l.speaker !== 'choice') : line
  const speaker = textLine && nameOf(textLine)
  const dialogRef = useDialog(onClose) // 焦點移進來、Tab 不跑到後面的地圖；按鍵由上面的 onKey 處理
  const toggle = (m: Mode) => {
    if (mode === 'fast') finishTyping() // 從快轉切出來時，這句已經整句顯示了，不要重打
    setMode(mode === m ? 'manual' : m)
  }
  // 點畫面任何地方：往下一句；自動、快轉時切回手動；打開紀錄時關掉紀錄
  const onClick = (e: React.MouseEvent) => {
    if ((e.target as Element).closest('.story-choices, .story-controls')) return // 選項和下面那排由按鈕自己處理，點到按鈕之間的空隙也不算
    if (backlog) setBacklog(false)
    else if (mode === 'manual') next()
    else toggle(mode)
  }

  return (
    // 鍵盤由上面的 onKey 處理（掛在 window，焦點跑掉也收得到），SonarCloud 看不到，會說只有滑鼠能用（S1082）
    <div // NOSONAR
      className={`story bg-${scene.background}`}
      style={{ '--char': character.color } as React.CSSProperties}
      role="dialog"
      aria-modal="true"
      aria-label={`${character.name}・${scene.title}`}
      ref={dialogRef}
      tabIndex={-1}
      onClick={onClick}
    >
      {!missingBg.has(bg) && (
        <img
          className="story-bg"
          src={bg}
          alt=""
          onError={() => {
            missingBg.add(bg)
            rerender((n) => n + 1)
          }}
        />
      )}
      <div className="story-head">
        <span className="story-title">
          {character.name}・{STAGE_NAMES[scene.stage]}
        </span>
        {affection && (
          <span className="story-heart" title={`好感度：${STAGE_NAMES[affection.stage]}`}>
            <span className="hearts">
              {Array.from({ length: STAGE_NAMES.length - 1 }, (_, i) => (i < affection.stage ? '♥' : '♡')).join('')}
            </span>
            {STAGE_NAMES[affection.stage]}
          </span>
        )}
      </div>
      <div className={shown ? 'story-figure' : 'story-figure hidden'}>
        <Portrait character={character} expression={expression} outfit={scene.outfit} />
      </div>

      {choosing && (
        <div className="story-choices">
          {line.options?.map((o, i) => (
            <button key={i} onClick={() => choose(i)}>
              {fillPlayer(o.text, player)}
            </button>
          ))}
        </div>
      )}

      <div className="story-bottom">
        {speaker && (
          <div className={textLine?.speaker === 'player' ? 'story-name player' : 'story-name'} aria-hidden>
            {speaker}
          </div>
        )}
        <div className={textLine?.speaker === 'narration' ? 'story-box narration' : 'story-box'} aria-live="polite">
          {choosing ? (
            <p>{fillPlayer(textLine?.text ?? '', player)}</p>
          ) : (
            // 逐字出現的字是給眼睛看的，螢幕閱讀器一次念整句。還沒打出來的字先佔位（看不見），對話框才不會邊打邊換行、變高
            <p>
              <span className="sr-only">{speaker ? `${speaker}：${text}` : text}</span>
              <span aria-hidden>{chars.slice(0, count).join('')}</span>
              <span className="story-untyped" aria-hidden>
                {chars.slice(count).join('')}
              </span>
              {typed && (
                <span className="story-more" aria-hidden>
                  {last ? '結束' : '▼'}
                </span>
              )}
            </p>
          )}
        </div>
        <nav className="story-controls">
          <button className={mode === 'auto' ? 'on' : ''} onClick={() => toggle('auto')} aria-pressed={mode === 'auto'}>
            自動
          </button>
          <button className={mode === 'fast' ? 'on' : ''} onClick={() => toggle('fast')} aria-pressed={mode === 'fast'}>
            快轉
          </button>
          <button onClick={() => setBacklog(true)}>紀錄</button>
          <button onClick={onClose}>跳過</button>
        </nav>
      </div>

      {backlog && (
        <div className="story-backlog">
          <h2>紀錄</h2>
          <ol>
            {shownLines
              .filter((l) => l.speaker !== 'choice')
              .map((l, i) => (
                <li key={i} className={l.speaker === 'narration' ? 'narration' : ''}>
                  {nameOf(l) && <strong className={l.speaker === 'player' ? 'player' : ''}>{nameOf(l)}</strong>}
                  <span>{fillPlayer(l.text ?? '', player)}</span>
                </li>
              ))}
          </ol>
          <p className="story-backlog-hint">點一下回到劇情</p>
        </div>
      )}
    </div>
  )
}


/** 角色的劇情清單：已解鎖的可以重看，沒解鎖的顯示條件 */
export function StoryList(props: {
  character: Character
  scenes: Scene[]
  affection: Affection
  seen: Set<string>
  onPlay: (scene: Scene) => void
  onClose: () => void
}) {
  const { character, scenes, affection, seen, onPlay, onClose } = props
  const dialogRef = useDialog(onClose) // Esc、點外面、Tab、焦點（dialog.ts）
  return (
    <div className="modal-backdrop">
      <div
        className="modal story-list"
        style={{ '--char': character.color } as React.CSSProperties}
        role="dialog"
        aria-modal="true"
        ref={dialogRef}
        tabIndex={-1}
        aria-label={`${character.name}的劇情`}
      >
        <h2>{character.name}的劇情</h2>
        <ol>
          {STAGE_NAMES.map((name, stage) => {
            const scene = scenes.find((s) => s.stage === stage)
            const open = scene && stage <= affection.stage
            return (
              <li key={stage} className={open ? '' : 'locked'}>
                <span className="story-stage">{name}</span>
                {open ? (
                  <button className="link" onClick={() => onPlay(scene)}>
                    {seen.has(sceneId(character.id, stage)) ? '重看' : '新劇情！'}
                  </button>
                ) : (
                  <span className="story-lock">
                    {stage === affection.stage + 1 && affection.next
                      ? goalText(affection.next)
                      : stage === STAGE_NAMES.length - 1
                        ? '考完一階後解鎖'
                        : '尚未解鎖'}
                  </span>
                )}
              </li>
            )
          })}
        </ol>
        <button className="primary small" onClick={onClose}>
          關閉
        </button>
      </div>
    </div>
  )
}

/** 好感度：愛心表示階段，下一階的進度條（校園地圖的地點上用）。外層是 span，才能放在按鈕裡 */
export function AffectionMeter({ affection }: { affection: Affection }) {
  const { stage, next } = affection
  const ratio = next ? Math.min(1, next.current / next.target) : 1
  return (
    <span className="affection" title={next ? `下一階：${goalText(next)}` : undefined}>
      <span className="sr-only">好感度：{STAGE_NAMES[stage]}</span>
      <span className="hearts" aria-hidden>
        {Array.from({ length: STAGE_NAMES.length - 1 }, (_, i) => (i < stage ? '♥' : '♡')).join('')}
      </span>
      <span className="affection-name" aria-hidden>
        {STAGE_NAMES[stage]}
      </span>
      {next && (
        <span className="affection-bar" aria-hidden>
          <span style={{ width: `${ratio * 100}%` }} />
        </span>
      )}
    </span>
  )
}
