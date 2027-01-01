import { BUILD } from './bank'
import { deviceId } from './device'
import { anonRequest } from './rest'
import { localDate } from './review'

// 匿名使用統計：每台裝置每天一筆「今天在這台裝置作答幾題、最遠走到哪一步、有沒有開聲音、聽了幾句配音」，
// 送到 Supabase 的 usage_daily（見 migration 20261020000000、20270101160000、20270102040000）。
// 只送隨機的裝置代碼、這幾個數字、有沒有開角色模式、有沒有登入、網站版本；不送 user id、作答內容，也不記是哪一句配音。
// 題數只算在這台裝置作答的（登入後從別的裝置同步下來的不算），才不會重複計算。
// 送不出去（離線、資料庫還沒更新）就算了，下次打開網站或作答時會再送一次最新的數字。

const KEY = 'nmle.usage.v1'
const DELAY_MS = 15_000 // 作答、聽完一句配音後等一下再送，不要每題、每句都送

interface Today {
  day: string
  answered: number
  step: number // 今天最遠走到哪一步，0 是還沒載入好
  sound: boolean // 今天開過聲音
  voices: number // 今天聽了幾句配音
}

interface Context {
  characterMode: boolean
  signedIn: boolean
  step: number // 現在看到的是哪一步，0 是不算的畫面
  sound: boolean // 現在開著聲音
}

const fresh = (): Today => ({ day: localDate(), answered: 0, step: 0, sound: false, voices: 0 })

let today: Today = load()
let context: Context | undefined // 打開網站後，App 第一次呼叫 reportUsage 才有
let timer: ReturnType<typeof setTimeout> | undefined

function load(): Today {
  try {
    const t = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Partial<Today> | null // 舊版存的欄位比較少
    if (t && t.day === localDate()) return { ...fresh(), ...t }
  } catch {
    // 讀不到就從 0 開始
  }
  return fresh()
}

function save() {
  try {
    localStorage.setItem(KEY, JSON.stringify(today))
  } catch {
    // 存不了就只在這次瀏覽有效
  }
}

function rollOver() {
  if (today.day !== localDate()) today = fresh()
}

async function send() {
  clearTimeout(timer)
  timer = undefined
  if (!navigator.onLine) return
  rollOver()
  try {
    await anonRequest('rpc/ping_usage', {
      device: deviceId('usage'),
      answered: Math.min(today.answered, 5000),
      character_mode: context?.characterMode ?? false,
      signed_in: context?.signedIn ?? false,
      build: BUILD,
      step: Math.max(today.step, context?.step ?? 0), // 開著過了午夜：新的一天從現在看到的這一步算起
      sound: today.sound || (context?.sound ?? false),
      voices: Math.min(today.voices, 5000),
    })
  } catch {
    // 統計送不出去不影響使用
  }
}

function add(key: 'answered' | 'voices', n: number) {
  rollOver()
  today = { ...today, [key]: today[key] + n }
  save()
  clearTimeout(timer)
  timer = setTimeout(() => void send(), DELAY_MS)
}

/** 這台裝置剛作答了 n 題 */
export const countAnswers = (n: number) => add('answered', n)

/** 這台裝置剛聽完一句配音（audio.ts） */
export const countVoice = () => add('voices', 1)

/**
 * 打開網站、換畫面、切換角色模式、聲音或登入狀態時呼叫。打開網站一定送一次（記錄「有打開但沒作答」），
 * 之後走到今天還沒到過的一步、或狀態有變才送。
 */
export function reportUsage(next: Context) {
  const changed = next.characterMode !== context?.characterMode || next.signedIn !== context.signedIn
  context = next
  rollOver()
  const further = next.step > today.step || (next.sound && !today.sound)
  if (further) {
    today = { ...today, step: Math.max(today.step, next.step), sound: today.sound || next.sound }
    save()
  }
  if (changed || further) void send()
}

// 關掉或切走分頁時，把還沒送的那次送出去
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden' && timer) void send()
})
