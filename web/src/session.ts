// 這個瀏覽器的登入紀錄：是誰的、什麼時候要載入 supabase-js（supabase.ts）。不依賴瀏覽器環境，方便測試。
import type { Session, User } from '@supabase/supabase-js'
import { SUPABASE_URL } from './supabaseConfig.ts'

/** supabase-js 把登入狀態存在 localStorage 的這個鍵。和套件的預設值一樣，換掉的話已經登入的人都會被登出 */
export const SESSION_KEY = `sb-${new URL(SUPABASE_URL).hostname.split('.')[0]}-auth-token`

/**
 * 一打開網站就要載入嗎？session 是 localStorage 裡的登入狀態，search 是網址參數。
 * 從 Google 登入頁轉回來時網址帶著 ?code=，要用 supabase-js 換成登入狀態。
 */
export const needsSupabase = (session: string | null, search: string) =>
  session !== null || new URLSearchParams(search).has('code')

/**
 * 從 Google 登入頁轉回來的網址帶著什麼：code 要換成登入狀態，cancelled 是自己按了取消，error 是沒登入成功的原因。
 * 不是從登入頁轉回來就是 null。Supabase 把錯誤同時放在 ? 和 # 後面，這裡看 ? 的
 */
export function loginReturn(search: string): 'code' | 'cancelled' | { error: string } | null {
  const params = new URLSearchParams(search)
  if (params.has('code')) return 'code'
  const error = params.get('error')
  if (!error) return null
  // 按取消是 Google 給的 access_denied。Supabase 自己拒絕的（不開放註冊、帳號被封鎖）也是 access_denied，但會多帶 error_code
  const reason = params.get('error_code') ?? (error === 'access_denied' ? null : error)
  if (!reason) return 'cancelled'
  return { error: /^[a-z0-9_]{1,60}$/.test(reason) ? reason : 'unknown' } // 會顯示在畫面上，不像代碼的不要照抄
}

/** 登入紀錄是誰的，不管權杖有沒有過期；沒有登入紀錄或看不懂就是 null */
export function userOf(session: string | null): User | null {
  try {
    const user = (JSON.parse(session ?? 'null') as Partial<Session> | null)?.user
    return typeof user?.id === 'string' ? user : null
  } catch {
    return null
  }
}
