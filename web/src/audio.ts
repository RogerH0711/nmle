import { useSyncExternalStore } from 'react'
import { dataUrl } from './bank'
import { clockMoves, keepRecent, normalizeAudio, voiceKeys, type AudioSettings } from './audioRules'
import { hasSilentMode } from './browserRules'
import type { PlayerTitle } from './player'
import { countVoice } from './usage'

// 聲音：音效、BGM、語音三個聲道，全部走 Web Audio。
// - 預設靜音，設定存在瀏覽器（audioRules.ts）。
// - 瀏覽器要使用者點過畫面才准出聲，所以第一次點擊或按鍵時才建立 AudioContext。
// - 音效用振盪器即時合成，不用音檔；BGM 和語音的音檔列在 data/audio/manifest.json，沒列的就不播。
// - 分頁切到背景時整個暫停；語音播放時 BGM 調小聲。
// - iPhone 切到別的 App 再回來，聲音會被系統中斷，要自己恢復（wake、checkStuck）。
// - iPhone、iPad 開著靜音模式時，只有自己按「開啟聲音」的這一次會出聲（overrideSilent）。
// - 語音輪到那一句才下載的話，網路一慢就來不及念，所以先下載接下來可能會念的（preloadVoice）。

const SETTINGS_KEY = 'nmle.audio.v1'
const FADE = 1.2 // BGM 換曲時淡入淡出的秒數
const DUCK = 0.4 // 語音播放時 BGM 降到幾成

export interface Manifest {
  bgm: Record<string, { file: string; loopStart?: number; loopEnd?: number }> // 曲目 id → 檔案（相對於 data/audio/）
  voice: string[] // 有語音的台詞，檔案是 data/audio/voice/<id>.mp3
}

// ---------- 設定 ----------

function loadSettings(): AudioSettings {
  try {
    return normalizeAudio(JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? 'null'))
  } catch {
    return normalizeAudio(null)
  }
}

let settings = loadSettings()
let manifest: Manifest = { bgm: {}, voice: [] }
let overSilent = false // 這次不管靜音模式（overrideSilent）
const listeners = new Set<() => void>()
let snapshot = { settings, manifest, overSilent }

function emit() {
  snapshot = { settings, manifest, overSilent }
  listeners.forEach((l) => l())
}

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const useAudio = () => useSyncExternalStore(subscribe, () => snapshot)

/** 只看有沒有開聲音：調音量時不用跟著重畫 */
export const useSoundOn = () => useSyncExternalStore(subscribe, () => settings.enabled)

export function setAudio(patch: Partial<AudioSettings>) {
  settings = normalizeAudio({ ...settings, ...patch })
  if (patch.enabled !== undefined) overrideSilent(patch.enabled)
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings))
  } catch {
    // 存不了就只在這次瀏覽有效
  }
  emit()
  if (settings.enabled) unlock()
  applyVolumes()
  void applyBgm()
  if (!settings.enabled) stopVoice()
}

let loading: Promise<void> | null = null

/** 載入音檔清單。沒有它就整場沒有音樂和語音，所以載不到（斷線、網路慢）時不要記住，下次點畫面、要念台詞時再試 */
function loadManifest(): Promise<void> {
  loading ??= fetch(dataUrl('audio/manifest.json'))
    .then((r) => (r.ok ? (r.json() as Promise<Partial<Manifest>>) : Promise.reject(new Error(String(r.status)))))
    .then((m) => {
      manifest = { bgm: m.bgm ?? {}, voice: m.voice ?? [] }
      emit()
      void applyBgm()
    })
    .catch(() => {
      loading = null
    })
  return loading
}
void loadManifest()

// ---------- iPhone、iPad 的靜音模式 ----------

/** 這台裝置有靜音模式，網頁的聲音預設會跟著關掉（bugs.webkit.org/show_bug.cgi?id=237322） */
export const SILENT_MODE = hasSilentMode(navigator.userAgent, navigator.maxTouchPoints)

// iOS 17 起可以改成不管靜音模式。TypeScript 還沒有這個型別
const session = SILENT_MODE ? (navigator as Navigator & { audioSession?: { type: string } }).audioSession : undefined
export const CAN_OVERRIDE_SILENT = !!session

const AWAY_MS = 10 * 60_000 // 離開這麼久再回來，就改回跟著靜音模式

/**
 * 自己按「開啟聲音」的這一次，開著靜音模式也出聲；關掉聲音就改回來。
 * 不能每次打開都這樣：開聲音的設定會記住，在家開過的人，之後在圖書館打開網站會突然出聲。
 * playback 也會讓手機正在放的音樂停下來（developer.mozilla.org/docs/Web/API/AudioSession/type）
 */
function overrideSilent(on: boolean) {
  if (!session || on === overSilent) return
  try {
    session.type = on ? 'playback' : 'auto'
  } catch {
    return // 不給改就照舊，跟著靜音模式
  }
  overSilent = on
  suspect = true // 換了類型，恢復後確認聲音有在走
}

// ---------- AudioContext ----------

let ctx: AudioContext | null = null
let sfxGain: GainNode
let bgmGain: GainNode
let voiceGain: GainNode

let suspect = false // 剛從背景回來，或被系統中斷過：可能卡住，恢復後要檢查

function unlock() {
  if (!settings.enabled) return
  void loadManifest()
  if (!ctx) {
    if (!('AudioContext' in window)) return // 瀏覽器沒有 Web Audio：當作沒有聲音，不要每點一下就出錯
    ctx = new AudioContext()
    ctx.onstatechange = () => {
      if (ctx?.state === 'interrupted') suspect = true
    }
    const bus = (v: number) => {
      const g = ctx!.createGain()
      g.gain.value = v
      g.connect(ctx!.destination)
      return g
    }
    sfxGain = bus(settings.sfx)
    bgmGain = bus(settings.bgm)
    voiceGain = bus(settings.voice)
  }
  wake()
}

/**
 * 讓聲音繼續。iPhone 切到別的 App 再回來時，狀態是 interrupted 而不是 suspended，也要自己恢復。
 * 系統還不准出聲時 resume() 會等著或失敗，下次點畫面再試
 */
function wake() {
  const c = ctx
  if (!c || !settings.enabled || document.hidden) return
  const resumed = c.state === 'running' ? Promise.resolve() : c.resume()
  resumed
    .then(() => {
      void applyBgm()
      if (suspect) void checkStuck(c)
    })
    .catch(() => {})
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
const STUCK_MS = 800 // 藍牙耳機剛接上時也會慢半拍，太短會誤判

/** 狀態說在播放，時間卻沒有在走 */
async function stuck(c: AudioContext, ms = STUCK_MS) {
  const t = c.currentTime
  await sleep(ms)
  return c === ctx && c.state === 'running' && !document.hidden && !clockMoves(t, c.currentTime, ms)
}

let checking = false

/**
 * Safari 的錯誤（bugs.webkit.org 263627、276687）：切回來後狀態是 running，時間卻不動、沒有聲音。
 * 先暫停再恢復；還是不動就丟掉，下次點畫面時換一個新的
 */
async function checkStuck(c: AudioContext) {
  if (checking) return
  checking = true
  suspect = false
  try {
    if (await stuck(c)) {
      await Promise.race([c.suspend().then(() => c.resume()), sleep(STUCK_MS)])
      if (await stuck(c)) {
        ctx = null
        current = null
        stopVoice()
        await c.close()
      }
    }
  } catch {
    suspect = true // 這時候不准動，下次點畫面再檢查
  } finally {
    checking = false
  }
}

// iPhone 上手指按下去（pointerdown）還不算「使用者點過」，放開後的 click 才算
for (const type of ['pointerdown', 'click', 'keydown'] as const) window.addEventListener(type, unlock, { capture: true })

let leftAt = 0
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    leftAt = Date.now()
    ctx?.suspend().catch(() => {})
    return
  }
  suspect = true
  if (!overSilent || Date.now() - leftAt < AWAY_MS) return wake()
  // 離開一陣子才回來，人可能已經在圖書館了：改回跟著靜音模式。改了要一下子才生效，晚一點再恢復聲音
  overrideSilent(false)
  emit()
  setTimeout(wake, 300)
})

const running = () => !!ctx && ctx.state === 'running' && settings.enabled

/** 剛切回來、剛點第一下時聲音還在恢復，等一下下再決定能不能播 */
async function ready() {
  if (!running() && ctx && settings.enabled && !document.hidden) await Promise.race([ctx.resume().catch(() => {}), sleep(500)])
  return running()
}

function applyVolumes() {
  if (!ctx) return
  const t = ctx.currentTime
  sfxGain.gain.setTargetAtTime(settings.sfx, t, 0.05)
  bgmGain.gain.setTargetAtTime(settings.bgm * (voicePlaying ? DUCK : 1), t, 0.05)
  voiceGain.gain.setTargetAtTime(settings.voice, t, 0.05)
}

// 解碼後的音檔只留最近用過的幾個（audioRules.ts 的 keepRecent）：BGM 兩首（地圖和圖書館之間來回不用重新解碼），
// 語音 24 句。丟掉的再用到時重新下載、解碼：原始檔在 service worker 的快取裡，不走網路，解碼一首約零點幾秒
const KEEP = { bgm: 2, voice: 24 }
const buffers = { bgm: new Map<string, Promise<AudioBuffer | null>>(), voice: new Map<string, Promise<AudioBuffer | null>>() }
function loadBuffer(kind: keyof typeof KEEP, path: string, version?: string) {
  return keepRecent(buffers[kind], path, KEEP[kind], () =>
    fetch(dataUrl(`audio/${path}`, version))
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
      .then((b) => ctx!.decodeAudioData(b))
      .catch(() => {
        buffers[kind].delete(path) // 下載到一半切走、斷線：不要記成沒有，下次再試
        return null
      }),
  )
}

// ---------- 音效 ----------

export type Sfx = 'correct' | 'wrong' | 'streak' | 'unlock' | 'message' | 'gift'

// [頻率 Hz, 開始秒, 長度秒]，依序疊起來
const NOTES: Record<Sfx, { wave: OscillatorType; gain: number; notes: [number, number, number][] }> = {
  correct: { wave: 'triangle', gain: 0.5, notes: [[659, 0, 0.12], [880, 0.09, 0.22]] },
  wrong: { wave: 'triangle', gain: 0.45, notes: [[330, 0, 0.16], [262, 0.13, 0.28]] },
  streak: { wave: 'triangle', gain: 0.45, notes: [[1047, 0, 0.1], [1319, 0.08, 0.1], [1568, 0.16, 0.3]] },
  unlock: { wave: 'sine', gain: 0.5, notes: [[523, 0, 0.16], [659, 0.12, 0.16], [784, 0.24, 0.16], [1047, 0.36, 0.6]] },
  message: { wave: 'sine', gain: 0.4, notes: [[988, 0, 0.07], [1319, 0.08, 0.12]] },
  gift: { wave: 'sine', gain: 0.35, notes: [[1319, 0, 0.12], [1568, 0.07, 0.12], [2093, 0.14, 0.35]] },
}

export function sfx(name: Sfx) {
  if (!running()) return
  const { wave, gain, notes } = NOTES[name]
  const now = ctx!.currentTime
  for (const [freq, start, dur] of notes) {
    const osc = ctx!.createOscillator()
    const env = ctx!.createGain()
    osc.type = wave
    osc.frequency.value = freq
    // 很短的起音，再指數衰減，聽起來像敲鐘而不是嗶聲
    env.gain.setValueAtTime(0.0001, now + start)
    env.gain.exponentialRampToValueAtTime(gain, now + start + 0.01)
    env.gain.exponentialRampToValueAtTime(0.0001, now + start + dur)
    osc.connect(env).connect(sfxGain)
    osc.start(now + start)
    osc.stop(now + start + dur + 0.05)
  }
}

// ---------- BGM ----------

let wanted: string | null = null
let current: { id: string; source: AudioBufferSourceNode; gain: GainNode } | null = null
let token = 0 // 換曲時遞增，載入比較慢的舊曲目不會蓋掉新的

let settle: ReturnType<typeof setTimeout> | undefined

// 畫面切換時常常短暫經過別的畫面（例如劇情播完、題目載入前會回到地圖一下），
// 等一下再換曲，連續的切換只算最後一次，才不會來回淡入淡出
export function setBgm(id: string | null) {
  if (id === wanted) return
  wanted = id
  clearTimeout(settle)
  settle = setTimeout(() => void applyBgm(), 400)
}

function fadeOut() {
  if (!current || !ctx) return
  const { source, gain } = current
  gain.gain.setTargetAtTime(0, ctx.currentTime, FADE / 4)
  source.stop(ctx.currentTime + FADE)
  current = null
}

async function applyBgm() {
  const my = ++token
  if (!settings.enabled) return fadeOut()
  if (!running()) return // 還沒點過畫面，或分頁在背景（整個暫停中）：回來時再處理
  if (current?.id === wanted) return
  const track = wanted ? manifest.bgm[wanted] : undefined
  if (!wanted || !track) return fadeOut() // 這個畫面不放，或這首還沒做
  const id = wanted
  const buffer = await loadBuffer('bgm', track.file)
  if (my !== token || !buffer || !running()) return
  fadeOut()
  const source = ctx!.createBufferSource()
  source.buffer = buffer
  source.loop = true
  if (track.loopStart !== undefined) source.loopStart = track.loopStart
  if (track.loopEnd !== undefined) source.loopEnd = track.loopEnd
  const gain = ctx!.createGain()
  gain.gain.setValueAtTime(0, ctx!.currentTime)
  gain.gain.setTargetAtTime(1, ctx!.currentTime, FADE / 4)
  source.connect(gain).connect(bgmGain)
  source.start()
  current = { id, source, gain }
}

// ---------- 語音 ----------

let voice: AudioBufferSourceNode | null = null
let voicePlaying = false
let voiceEnded: (() => void) | null = null // 讓等這句念完的人（劇情的自動播放）繼續
// 每次停止或要播新的一句就加一：音檔還在下載時換了句子，下載完的舊句子就不播
let voiceRequest = 0

export function stopVoice() {
  voiceRequest++
  voice?.stop()
  voice = null
  voiceEnded?.() // 聲音暫停或卡住時 onended 不會來，不能讓劇情一直等
  voiceEnded = null
  if (!voicePlaying) return
  voicePlaying = false
  applyVolumes()
}

/** 每個語音檔的內容雜湊。載不到就用沒有雜湊的網址，一樣播得出來，只是不會存進離線快取 */
async function voiceVersions(): Promise<Record<string, string>> {
  try {
    return (await import('./voiceVersions')).default
  } catch {
    return {}
  }
}

/** 這句台詞的語音檔名（不含副檔名），沒有錄的是 undefined */
const voiceKey = (lineId: string, player: PlayerTitle) => voiceKeys(lineId, player).find((k) => manifest.voice.includes(k))

/**
 * 先下載接下來可能會念的句子。輪到那一句才下載的話，網路一慢就來不及：玩家已經按到下一句，那句就不念了
 * （12/31 遇到的：網路掉封包，整段都沒有語音）。聲音關著、語音調到 0 就不下載，不浪費流量
 */
export async function preloadVoice(lineIds: (string | null)[], player: PlayerTitle) {
  if (!settings.enabled || !settings.voice) return
  await loadManifest()
  const keys = lineIds.flatMap((id) => (id && voiceKey(id, player)) || [])
  if (!keys.length) return
  const versions = await voiceVersions()
  for (const key of keys) {
    if (ctx) void loadBuffer('voice', `voice/${key}.mp3`, versions[key])
    // 重新整理後還沒點過畫面，不能解碼：先下載，等一下從瀏覽器的快取拿
    else void fetch(dataUrl(`audio/voice/${key}.mp3`, versions[key])).then((r) => r.arrayBuffer()).catch(() => {})
  }
}

/**
 * 播這句台詞的語音（有的話）。同時只有一句，新的會打斷舊的。
 * 播完（或被打斷）時 resolve true；沒有語音、聲音關著、下載途中被換掉時 resolve false。劇情的自動播放用來等語音念完
 */
export async function playVoice(lineId: string | null, player: PlayerTitle): Promise<boolean> {
  stopVoice()
  const request = voiceRequest
  if (!lineId || !settings.enabled) return false
  await Promise.race([loadManifest(), sleep(3000)]) // 清單下載太久就先當作沒有語音，不要卡住劇情的自動播放
  const key = voiceKey(lineId, player)
  if (!key || !(await ready())) return false
  const buffer = await loadBuffer('voice', `voice/${key}.mp3`, (await voiceVersions())[key])
  if (!buffer || !running() || request !== voiceRequest) return false
  const c = ctx!
  const source = c.createBufferSource()
  source.buffer = buffer
  source.connect(voiceGain)
  const began = c.currentTime
  const ended = new Promise<boolean>((resolve) => {
    voiceEnded = () => resolve(true)
    source.onended = () => {
      if (settings.voice > 0 && c.currentTime - began >= buffer.duration / 2) countVoice() // 念了一半以上才算聽過，一路快按過去的不算
      resolve(true)
      if (voice !== source) return
      voice = null
      voiceEnded = null
      voicePlaying = false
      applyVolumes()
    }
  })
  voice = source
  voicePlaying = true
  applyVolumes()
  source.start()
  // 音效裝置沒有回應時（12/31 遇到 USB 音效卡卡住）時間不會動，onended 也不會來：當作沒念，劇情的自動播放才不會一直等；
  // 下次點畫面時照 checkStuck 的做法換一個新的，裝置換好就有聲音，不用重新整理。等 3 秒：藍牙喇叭從待機醒來也要一兩秒
  const dead = stuck(ctx!, 3000).then((yes) => {
    if (!yes || voice !== source) return ended
    voiceEnded = null
    stopVoice()
    suspect = true
    return false
  })
  return Promise.race([ended, dead])
}
