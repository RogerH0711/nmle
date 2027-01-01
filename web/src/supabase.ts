import type { AuthChangeEvent, SupabaseClient, User } from '@supabase/supabase-js'
import { WEEKLY_MIN_ANSWERS } from './boardRules'
import { reportError } from './errorReport'
import { usernameEmail } from './login'
import { STREAK_MIN_DAILY } from './messages'
import { loginReturn, needsSupabase, SESSION_KEY, userOf } from './session'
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

/**
 * 這個瀏覽器登入的是誰。登入權杖一小時就過期，離線時換不到新的，但紀錄還是這個人的，所以過期也算。
 * 真的失效（登入被撤銷、帳號刪了）時，supabase-js 連上線會把登入紀錄刪掉
 */
export const storedUser = () => userOf(storedSession())

function loadIfNeeded() {
  // 離線時先不載入：換不到新的權杖，而且 supabase-js 失敗後一分鐘內不會再試，連上網路也要多等。畫面先用 storedUser()
  if (!navigator.onLine) return
  if (needsSupabase(storedSession(), window.location.search)) loadSupabase().catch(() => {}) // 連上網路時再試一次
}

const signedOut = new Set<() => void>() // 登入紀錄不見了，supabase-js 卻可能還沒載入、不會通知的情況

loadIfNeeded()
window.addEventListener('online', loadIfNeeded)
window.addEventListener('storage', (e) => {
  if (e.key !== SESSION_KEY) return
  if (e.newValue) loadIfNeeded() // 在別的分頁登入了
  else signedOut.forEach((f) => f())
})

/** 只清掉這台裝置的登入紀錄，不用連伺服器。supabase-js 每次都從 localStorage 讀，刪掉就是登出了 */
export function forgetSession() {
  try {
    localStorage.removeItem(SESSION_KEY)
  } catch {
    // 讀不到瀏覽器儲存空間，也就沒有登入紀錄
  }
  signedOut.forEach((f) => f())
}

/**
 * 登入的人改變時呼叫 listener，回傳取消的函式。有登入紀錄時馬上先用它呼叫一次（STORED），不等 supabase-js 載入和確認，
 * 離線打開才看得到自己的紀錄。沒登入時不會載入 supabase-js，也就不會呼叫。
 */
export function onUserChange(listener: (event: AuthChangeEvent | 'STORED', user: User | null) => void): () => void {
  let cancelled = false
  let unsubscribe = () => {}
  const stored = storedUser()
  if (stored) listener('STORED', stored)
  const removed = () => listener('SIGNED_OUT', null)
  signedOut.add(removed)
  void client.then(async (c) => {
    await c.auth.initialize() // 等它讀完登入紀錄再訂閱，否則同一次登入會收到 SIGNED_IN 和 INITIAL_SESSION 兩個事件
    if (cancelled) return
    const { data } = c.auth.onAuthStateChange((event, session) => {
      // 連不上伺服器、換不到新的權杖時，supabase-js 也會說沒有登入，但登入紀錄還在
      listener(event, session?.user ?? storedUser())
      if (session) resume()
    })
    unsubscribe = () => data.subscription.unsubscribe()
  })
  return () => {
    cancelled = true
    signedOut.delete(removed)
    unsubscribe()
  }
}

/** 登入權杖過期，又連不上伺服器換新的。不算同步失敗，換到之後會自動再同步（onReconnect） */
export class SessionPendingError extends Error {
  name = 'SessionPendingError'
}

/**
 * 要用登入身分送請求時用這個。supabase-js 換不到新的權杖時會默默改用沒登入的身分送：拉紀錄拿到空的、
 * 上傳被拒絕、改暱稱沒改到也不說。所以先確認有能用的權杖，沒有就丟出 SessionPendingError。
 */
export async function loadSignedIn(): Promise<SupabaseClient> {
  const c = await loadSupabase()
  const { data } = await c.auth.getSession()
  if (data.session) return c
  waiting = true
  throw new SessionPendingError('登入權杖過期，連上線才能換新的')
}

let waiting = false // 有事情因為換不到新的權杖而沒做
const reconnected = new Set<() => void>()

/** 又能用登入身分連線時呼叫：瀏覽器連上網路，或過期的權杖換到新的了 */
export function onReconnect(listener: () => void) {
  window.addEventListener('online', listener)
  reconnected.add(listener)
}

function resume() {
  if (!waiting) return
  waiting = false
  setTimeout(() => reconnected.forEach((f) => f()), 0) // supabase 文件提醒不要在登入事件裡直接呼叫其他 supabase API
}

export async function signInWithGoogle() {
  // 登入完回到目前這一頁（本機開發是 localhost，上線是 site.ts 的網址）。Supabase 的 Redirect URLs 要有這個網址，否則不會回來
  const redirectTo = window.location.origin + window.location.pathname
  const supabase = await loadSupabase()
  const { error } = await supabase.auth.signInWithOAuth({ provider: 'google', options: { redirectTo } })
  if (error) throw error
}

/**
 * 打開網站時呼叫：從 Google 登入頁轉回來的話，拿掉網址上的 code、error；沒登入成功就回傳原因（login.ts 的 loginReturnText）。
 * 不說的話，使用者只看得到「按了登入，回來還是沒登入」。登入成功、自己按了取消，或不是從登入頁回來都是 null
 */
export async function finishLogin(): Promise<string | null> {
  const back = loginReturn(window.location.search)
  if (!back) return null
  let reason = back === 'code' || back === 'cancelled' ? null : back.error
  if (back === 'code') {
    const c = await client // 上面的 loadIfNeeded 在載入了；離線的話會等到連上網路
    const { error } = await c.auth.initialize()
    const { data } = await c.auth.getSession()
    if (!data.session) {
      // 沒有錯誤卻也沒登入：按登入時存在瀏覽器裡的驗證碼不在，表示是在別的瀏覽器按的
      reason = !error ? 'other_browser' : error.name === 'AuthRetryableFetchError' ? 'network' : (error.code ?? 'unknown')
    }
  }

  const url = new URL(window.location.href)
  for (const key of ['code', 'error', 'error_code', 'error_description']) url.searchParams.delete(key)
  if (url.hash.startsWith('#error=')) url.hash = ''
  window.history.replaceState(window.history.state, '', url)
  if (reason && reason !== 'network') reportError('error', new Error(`Google 登入失敗：${reason}`))
  return reason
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
  const supabase = await loadSignedIn()
  const { data } = await supabase.from('profiles').select('display_name').eq('id', userId).maybeSingle()
  return (data?.display_name as string | undefined) ?? null
}

export async function setDisplayName(userId: string, name: string) {
  const supabase = await loadSignedIn()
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

export async function fetchWeekly(): Promise<WeeklyRow[]> {
  const supabase = await loadSignedIn()
  const { data, error } = await supabase.rpc('leaderboard_weekly', { min_answers: WEEKLY_MIN_ANSWERS })
  if (error) throw new Error(error.message)
  return (data as WeeklyRow[]).map((r) => ({ ...r, accuracy: Number(r.accuracy) }))
}

export async function fetchStreaks(): Promise<StreakRow[]> {
  const supabase = await loadSignedIn()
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
  const supabase = await loadSignedIn()
  const { data, error } = await supabase.rpc('leaderboard_mock', { paper })
  if (error) throw new Error(error.message)
  return data as MockRow[]
}
