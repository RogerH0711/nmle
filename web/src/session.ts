// supabase-js 什麼時候要載入（supabase.ts）。不依賴瀏覽器環境，方便測試。
import { SUPABASE_URL } from './supabaseConfig.ts'

/** supabase-js 把登入狀態存在 localStorage 的這個鍵。和套件的預設值一樣，換掉的話已經登入的人都會被登出 */
export const SESSION_KEY = `sb-${new URL(SUPABASE_URL).hostname.split('.')[0]}-auth-token`

/**
 * 一打開網站就要載入嗎？session 是 localStorage 裡的登入狀態，search 是網址參數。
 * 從 Google 登入頁轉回來時網址帶著 ?code=，要用 supabase-js 換成登入狀態。
 */
export const needsSupabase = (session: string | null, search: string) =>
  session !== null || new URLSearchParams(search).has('code')
