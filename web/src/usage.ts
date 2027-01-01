import { BUILD } from './bank'
import { deviceId } from './device'
import { anonRequest } from './rest'
import { localDate } from './review'

// 匿名使用統計：每台裝置每天一筆「今天在這台裝置作答幾題、最遠走到哪一步」，送到 Supabase 的 usage_daily
// （見 migration 20261020000000、20270101160000）。
// 只送隨機的裝置代碼、題數、走到哪一步（usageStep.ts）、有沒有開角色模式、有沒有登入、網站版本；不送 user id 或作答內容。
// 題數只算在這台裝置作答的（登入後從別的裝置同步下來的不算），才不會重複計算。
// 送不出去（離線、資料庫還沒更新）就算了，下次打開網站或作答時會再送一次最新的數字。

const KEY = 'nmle.usage.v1'
const DELAY_MS = 15_000 // 作答後等一下再送，連續作答時不要每題都送

interface Today {
  day: string
  answered: number
  step: number // 今天最遠走到哪一步，0 是還沒載入好
}

interface Context {
  characterMode: boolean
  signedIn: boolean
  step: number // 現在看到的是哪一步，0 是不算的畫面
}

let today: Today = load()
let context: Context | undefined // 打開網站後，App 第一次呼叫 reportUsage 才有
let timer: ReturnType<typeof setTimeout> | undefined

function load(): Today {
  try {
    const t = JSON.parse(localStorage.getItem(KEY) ?? 'null') as (Omit<Today, 'step'> & { step?: number }) | null // 1/1 以前存的沒有 step
    if (t && t.day === localDate()) return { step: 0, ...t }
  } catch {
    // 讀不到就從 0 開始
  }
  return { day: localDate(), answered: 0, step: 0 }
}

function save() {
  try {
    localStorage.setItem(KEY, JSON.stringify(today))
  } catch {
    // 存不了就只在這次瀏覽有效
  }
}

function rollOver() {
  if (today.day !== localDate()) today = { day: localDate(), answered: 0, step: 0 }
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
    })
  } catch {
    // 統計送不出去不影響使用
  }
}

/** 這台裝置剛作答了 n 題 */
export function countAnswers(n: number) {
  rollOver()
  today = { ...today, answered: today.answered + n }
  save()
  clearTimeout(timer)
  timer = setTimeout(() => void send(), DELAY_MS)
}

/**
 * 打開網站、換畫面、切換角色模式或登入狀態時呼叫。打開網站一定送一次（記錄「有打開但沒作答」），
 * 之後走到今天還沒到過的一步、或狀態有變才送。
 */
export function reportUsage(next: Context) {
  const changed = next.characterMode !== context?.characterMode || next.signedIn !== context.signedIn
  context = next
  rollOver()
  const further = next.step > today.step
  if (further) {
    today = { ...today, step: next.step }
    save()
  }
  if (changed || further) void send()
}

// 關掉或切走分頁時，把還沒送的那次送出去
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden' && timer) void send()
})
