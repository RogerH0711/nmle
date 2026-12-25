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

/** 登入紀錄是誰的，不管權杖有沒有過期；沒有登入紀錄或看不懂就是 null */
export function userOf(session: string | null): User | null {
  try {
    const user = (JSON.parse(session ?? 'null') as Partial<Session> | null)?.user
    return typeof user?.id === 'string' ? user : null
  } catch {
    return null
  }
}
