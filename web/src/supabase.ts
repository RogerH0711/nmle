import type { AuthChangeEvent, Session, SupabaseClient } from '@supabase/supabase-js'
import { reportError } from './errorReport'
import { usernameEmail } from './login'
import { needsSupabase, SESSION_KEY } from './session'
import { SUPABASE_KEY, SUPABASE_URL } from './supabaseConfig'

// supabase-js（gzip 約 55 KB）只有登入的人用得到，所以用到時才下載：
// - 一打開網站：有登入紀錄，或剛從 Google 登入頁轉回來（session.ts）
// - 打開登入對話框（LoginDialog.tsx）
// - 在別的分頁登入了
// 沒登入也會送的請求（使用統計、全站正確率、匿名回報）走 rest.ts。

let loading: Promise<SupabaseClient> | null = null
let created: (client: SupabaseClient) => void
const client = new Promise<SupabaseClient>((resolve) => (created = resolve)) // 載入成功才會有結果

/** 載入 supabase-js；載入過就直接回傳同一個。失敗（連不上網路、網站更新過，這一版的檔案不在了）時丟出錯誤，再呼叫一次會重試 */
export function loadSupabase(): Promise<SupabaseClient> {
  loading ??= import('@supabase/supabase-js').then(
    ({ createClient }) => {
      const c = createClient(SUPABASE_URL, SUPABASE_KEY, {
        auth: { flowType: 'pkce', persistSession: true, detectSessionInUrl: true, storageKey: SESSION_KEY },
      })
      created(c)
      return c
    },
    (e: unknown) => {
      loading = null
      if (navigator.onLine) reportError('load', e) // 連著網路卻載入不了，多半是部署後舊版的檔案不見了
      throw e
    },
  )
  return loading
}

function storedSession(): string | null {
  try {
    return localStorage.getItem(SESSION_KEY)
  } catch {
    return null
  }
}

/** 這個瀏覽器有登入紀錄。權杖可能過期了，能不能用要等 supabase-js 確認 */
export const hasSession = () => storedSession() !== null

function loadIfNeeded() {
  if (needsSupabase(storedSession(), window.location.search)) loadSupabase().catch(() => {}) // 失敗就先當作沒登入
}

loadIfNeeded()
window.addEventListener('online', loadIfNeeded) // 離線時載入失敗的，連上網路再試一次
window.addEventListener('storage', (e) => {
  if (e.key === SESSION_KEY && e.newValue) loadIfNeeded() // 在別的分頁登入了
})

/** 登入狀態改變時呼叫 listener。沒登入時不會載入 supabase-js，也就不會呼叫。回傳取消的函式 */
export function onAuthStateChange(listener: (event: AuthChangeEvent, session: Session | null) => void): () => void {
  let cancelled = false
  let unsubscribe = () => {}
  void client.then(async (c) => {
    await c.auth.initialize() // 等它讀完登入紀錄再訂閱，否則同一次登入會收到 SIGNED_IN 和 INITIAL_SESSION 兩個事件
    if (cancelled) return
    const { data } = c.auth.onAuthStateChange(listener)
    unsubscribe = () => data.subscription.unsubscribe()
  })
  return () => {
    cancelled = true
    unsubscribe()
  }
}

export async function signInWithGoogle() {
  // 登入完回到目前這一頁（本機開發是 localhost，上線是 GitHub Pages 的 /nmle/）
  const redirectTo = window.location.origin + window.location.pathname
  const supabase = await loadSupabase()
  const { error } = await supabase.auth.signInWithOAuth({ provider: 'google', options: { redirectTo } })
  if (error) throw error
}

// 帳號密碼登入：帳號名稱轉成 名稱@users.invalid（login.ts）。錯誤直接丟出，由畫面轉成中文訊息
// captchaToken 是 Cloudflare Turnstile 的驗證結果（turnstile.ts），Supabase 會向 Cloudflare 核對
export async function signInWithUsername(name: string, password: string, captchaToken: string) {
  const supabase = await loadSupabase()
  const { error } = await supabase.auth.signInWithPassword({ email: usernameEmail(name), password, options: { captchaToken } })
  if (error) throw error
}

export async function signUpWithUsername(name: string, password: string, captchaToken: string) {
  const supabase = await loadSupabase()
  const { data, error } = await supabase.auth.signUp({ email: usernameEmail(name), password, options: { captchaToken } })
  if (error) throw error
  // 線上沒關掉「Confirm email」時，註冊會等一封寄不出去的確認信，不會直接登入
  if (!data.session) throw { code: 'no_session', message: 'email confirmation required' }
}

const PAGE_SIZE = 1000 // PostgREST 一次最多回 1,000 列（supabase/config.toml 的 max_rows），超過的會被默默截斷

/** 分頁把資料全部拉下來。page 要用固定的排序，否則分頁之間會漏或重複 */
export async function fetchAllPages<T>(
  page: (from: number, to: number) => PromiseLike<{ data: T[] | null; error: { message: string } | null }>,
): Promise<T[]> {
  const rows: T[] = []
  for (let from = 0; ; from += PAGE_SIZE) {
    const { data, error } = await page(from, from + PAGE_SIZE - 1)
    if (error) throw new Error(error.message)
    rows.push(...(data ?? []))
    if (!data || data.length < PAGE_SIZE) return rows
  }
}

export async function getDisplayName(userId: string): Promise<string | null> {
  const supabase = await loadSupabase()
  const { data } = await supabase.from('profiles').select('display_name').eq('id', userId).maybeSingle()
  return (data?.display_name as string | undefined) ?? null
}

export async function setDisplayName(userId: string, name: string) {
  const supabase = await loadSupabase()
  const { error } = await supabase.from('profiles').update({ display_name: name }).eq('id', userId)
  if (error) throw new Error(error.message)
}

// 排行榜由資料庫函式彙總（supabase/migrations/20261015000000_leaderboard.sql），只回傳暱稱與統計數字
export interface WeeklyRow {
  display_name: string
  answered: number
  correct: number
  accuracy: number
  qualified: boolean
  is_me: boolean
}

export interface StreakRow {
  display_name: string
  streak: number
  is_me: boolean
}

export const WEEKLY_MIN_ANSWERS = 50
export const STREAK_MIN_DAILY = 10

export async function fetchWeekly(): Promise<WeeklyRow[]> {
  const supabase = await loadSupabase()
  const { data, error } = await supabase.rpc('leaderboard_weekly', { min_answers: WEEKLY_MIN_ANSWERS })
  if (error) throw new Error(error.message)
  return (data as WeeklyRow[]).map((r) => ({ ...r, accuracy: Number(r.accuracy) }))
}

export async function fetchStreaks(): Promise<StreakRow[]> {
  const supabase = await loadSupabase()
  const { data, error } = await supabase.rpc('leaderboard_streaks', { min_daily: STREAK_MIN_DAILY })
  if (error) throw new Error(error.message)
  return data as StreakRow[]
}

export interface MockRow {
  display_name: string
  paper_id: string
  score: number
  total: number
  seconds: number
  papers: number // 考過幾份不同的考卷
  is_me: boolean
}

/** paper 為 null：每人取各考卷第一次模擬考中最好的一次 */
export async function fetchMock(paper: string | null): Promise<MockRow[]> {
  const supabase = await loadSupabase()
  const { data, error } = await supabase.rpc('leaderboard_mock', { paper })
  if (error) throw new Error(error.message)
  return data as MockRow[]
}
