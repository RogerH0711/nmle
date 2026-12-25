import { useSyncExternalStore } from 'react'
import { hasSession, loadSupabase } from './supabase'
import { BUILD } from './bank'
import { deviceId } from './device'
import { anonRequest } from './rest'
import type { Letter } from './types'

// 回報疑義：送到 Supabase 的 reports 表，Roger 在 Dashboard 處理。沒登入也能回報。
// 先存進瀏覽器再上傳，離線或失敗會留著，連上網路後重送；已回報的題目會記住，按鈕顯示「已回報」。

export type ReportReason = 'answer' | 'typo' | 'image' | 'subject' | 'explanation' | 'other'

export const REASONS: { id: ReportReason; label: string }[] = [
  { id: 'answer', label: '答案有誤' },
  { id: 'typo', label: '題目或選項有錯字、缺字' },
  { id: 'image', label: '圖片有問題' },
  { id: 'subject', label: '學科分類錯誤' },
  { id: 'explanation', label: '詳解有誤' },
  { id: 'other', label: '其他' },
]

export const NOTE_MAX = 500

interface PendingReport {
  id: string
  device_id: string
  question_id: string
  reason: ReportReason
  note: string | null
  picked: Letter | null
  build: string
  // 回報時登入的帳號（沒登入是 null；舊版存的沒有這個欄位）。送出時登入的不是他，就改成匿名送出，不會算到別人頭上
  owner?: string | null
}

/** 現在登入的帳號；讀的是瀏覽器裡的登入狀態，不用連網路 */
async function currentUserId(): Promise<string | null> {
  if (!hasSession()) return null // 沒登入的人回報時，不用下載 supabase-js
  const supabase = await loadSupabase()
  const { data } = await supabase.auth.getSession()
  return data.session?.user.id ?? null
}

const PENDING_KEY = 'nmle.reports.pending.v1'
const SENT_KEY = 'nmle.reports.sent.v1' // 回報過的題目 id

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // 存不了就只在這次瀏覽有效
  }
}


let pending = read<PendingReport[]>(PENDING_KEY, [])
let reported = new Set(read<string[]>(SENT_KEY, []))
const listeners = new Set<() => void>()

function changed() {
  write(PENDING_KEY, pending)
  reported = new Set([...read<string[]>(SENT_KEY, []), ...reported]) // 別的分頁回報過的題目也留著
  write(SENT_KEY, [...reported])
  snapshot = { reported, pending: pending.length }
  listeners.forEach((l) => l())
}

let snapshot = { reported, pending: pending.length }

export function useReports() {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => snapshot,
  )
}

/** 送出回報。回傳 true 代表已經上傳；false 代表先存著，之後會自動重送。 */
export async function submitReport(questionId: string, reason: ReportReason, note: string, picked: Letter | null) {
  const owner = await currentUserId().catch(() => null) // supabase-js 載入不了，畫面上也是沒登入
  pending = [
    ...pending,
    {
      id: crypto.randomUUID(),
      device_id: deviceId('report'),
      question_id: questionId,
      reason,
      note: note.trim().slice(0, NOTE_MAX) || null,
      picked,
      build: BUILD,
      owner,
    },
  ]
  reported = new Set([...reported, questionId])
  changed()
  return flushReports()
}

let flushing: Promise<boolean> | null = null

/** 把還沒上傳的回報送出去；全部送出回傳 true */
export function flushReports(): Promise<boolean> {
  flushing ??= sendPending()
    .catch(() => false) // 連不上：留著，之後再送
    .finally(() => (flushing = null))
  return flushing
}

async function sendPending(): Promise<boolean> {
  while (pending.length) {
    if (!navigator.onLine) return false
    const { owner, ...r } = pending[0]
    const user = owner ? await currentUserId() : null
    try {
      await upload({
        ...r,
        device_id: deviceId('report'), // 舊版存著還沒送的，用的是和使用統計相同的代碼
        user_id: owner && owner === user ? user : null,
      })
    } catch (e) {
      // 23xxx：同一個 id 已經送過（重送），或資料不合法；42501：權限不符。這些重送也沒用，從佇列拿掉，
      // 免得卡住後面的回報。回報太頻繁（觸發器擋下）或網路錯誤就留著，之後再送
      const code = (e as { code?: string }).code ?? ''
      if (!code.startsWith('23') && code !== '42501') return false
    }
    pending = pending.slice(1)
    changed()
  }
  return true
}

/** 送出一筆。算在帳號上的要帶登入身分，匿名的不用 */
async function upload(row: Omit<PendingReport, 'owner'> & { user_id: string | null }) {
  if (!row.user_id) return void (await anonRequest('reports', row))
  const supabase = await loadSupabase()
  const { error } = await supabase.from('reports').insert(row)
  if (error) throw error
}

window.addEventListener('online', () => void flushReports())
if (pending.length) void flushReports()
