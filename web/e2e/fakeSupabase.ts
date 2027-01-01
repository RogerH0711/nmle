// 假的 Supabase 與 Turnstile，測登入和同步用：不碰線上資料庫，也不用真的帳號。
// 攔下瀏覽器送往 Supabase 的請求，資料放在記憶體。只做網站用得到的部分，規則照線上的來：
// 登入身分看 Authorization 的權杖、每個人只讀得到自己的紀錄、Google 登入會核對 PKCE。
// 沒準備的請求記在 unexpected，測試最後要是空的。
import { createHash, randomUUID } from 'node:crypto'
import type { BrowserContext, Route } from 'playwright'

type Row = Record<string, unknown>

interface User {
  id: string
  email: string
  password: string | null // Google 帳號沒有密碼
  displayName: string
}

export interface Call {
  method: string
  path: string // 不含網址參數，例：/rest/v1/answers
  query: Record<string, string>
  body: unknown
  userId: string | null // 帶著誰的登入權杖；沒登入是 null
  headers: Record<string, string>
}

const OWNED = ['answers', 'mock_exams', 'gifts', 'question_marks'] // 每個人只讀得到自己的
const CORS = { 'access-control-allow-origin': '*' }
const dbTime = () => new Date().toISOString().replace('Z', '+00:00') // 資料庫回傳的時間格式

export const SESSION_KEY = 'sb-gppcwxkhkzfogdfudebu-auth-token' // supabase-js 存登入狀態的鍵

export class FakeSupabase {
  /** 排行榜上的其他人 */
  readonly board: { weekly: Row[]; streaks: Row[]; mock: Row[] } = { weekly: [], streaks: [], mock: [] }
  readonly tables: Record<string, Row[]> = { answers: [], mock_exams: [], gifts: [], question_marks: [], reports: [], question_stats: [] }
  readonly calls: Call[] = []
  readonly unexpected: string[] = []
  users: User[] = []
  offline = false // 斷線：Playwright 攔下的請求在離線模式也會被回應，要自己拒絕
  private tokens = new Map<string, string>() // 登入權杖和更新權杖 → user id
  private pairs = new Map<string, string>() // 登入權杖 → 同一次登入的更新權杖
  private codes = new Map<string, { userId: string; challenge: string }>() // Google 登入回來的一次性 code

  addUser(email: string, password: string | null, displayName = '同學test'): User {
    const user = { id: randomUUID(), email, password, displayName }
    this.users.push(user)
    return user
  }

  async install(ctx: BrowserContext) {
    await ctx.route(/supabase\.co/, (r) => this.handle(r))
    // Turnstile 真人驗證：直接通過；登入失敗後 reset，也會再通過一次
    await ctx.route(/challenges\.cloudflare\.com/, (r) =>
      this.offline
        ? r.abort('internetdisconnected')
        : r.fulfill({
            contentType: 'text/javascript',
            body: `let pass; window.turnstile = { render: (el, o) => { (pass = () => setTimeout(() => o.callback('captcha-ok'), 0))(); return 'w' }, reset: () => pass(), remove() {} }`,
          }),
    )
  }

  /** 讓這個瀏覽器一打開就是登入的：直接放好登入狀態，不走登入畫面。expiresIn 是權杖還有幾秒過期 */
  async signIn(ctx: BrowserContext, user: User, expiresIn = 3600) {
    await ctx.addInitScript(
      ([key, session]) => {
        if (location.protocol === 'about:' || sessionStorage.getItem('e2e.seeded')) return
        sessionStorage.setItem('e2e.seeded', '1') // 只放一次：之後登出、更新權杖的結果要留著
        localStorage.setItem(key, session)
      },
      [SESSION_KEY, JSON.stringify(this.session(user, expiresIn))] as const,
    )
  }

  /** 送到某個路徑的請求 */
  to(path: string, method?: string) {
    return this.calls.filter((c) => c.path === path && (!method || c.method === method))
  }

  /** 讓所有權杖失效：登入被撤銷 */
  revokeAll() {
    this.tokens.clear()
  }

  /** 登入成功的回應，也是 supabase-js 存進 localStorage 的內容。expiresIn 給負數就是已經過期的 */
  session(user: User, expiresIn = 3600) {
    const now = Math.floor(Date.now() / 1000)
    const part = (o: object) => Buffer.from(JSON.stringify(o)).toString('base64url')
    const access_token = `${part({ alg: 'HS256', typ: 'JWT' })}.${part({ sub: user.id, exp: now + expiresIn, jti: randomUUID() })}.c2ln`
    const refresh_token = randomUUID()
    this.tokens.set(access_token, user.id)
    this.tokens.set(refresh_token, user.id)
    this.pairs.set(access_token, refresh_token)
    return {
      access_token,
      token_type: 'bearer',
      expires_in: expiresIn,
      expires_at: now + expiresIn,
      refresh_token,
      user: { id: user.id, aud: 'authenticated', role: 'authenticated', email: user.email, app_metadata: {}, user_metadata: {}, created_at: dbTime() },
    }
  }

  private async handle(route: Route) {
    if (this.offline) return route.abort('internetdisconnected')
    const req = route.request()
    const url = new URL(req.url())
    const headers = await req.allHeaders()
    const call: Call = {
      method: req.method(),
      path: url.pathname,
      query: Object.fromEntries(url.searchParams),
      body: req.postData() ? req.postDataJSON() : null,
      userId: this.tokens.get((headers.authorization ?? '').replace('Bearer ', '')) ?? null,
      headers,
    }
    this.calls.push(call)
    const [status, body] = this.respond(call)
    if (typeof body === 'string') return route.fulfill({ status, contentType: 'text/html', body })
    return route.fulfill({ status, headers: CORS, ...(body === undefined ? {} : { json: body }) })
  }

  private respond({ method, path, query, body, userId, headers }: Call): [status: number, body?: unknown] {
    const [, area, , name, fn] = path.split('/') // /auth/v1/token、/rest/v1/answers、/rest/v1/rpc/ping_usage
    const b = (body ?? {}) as Row

    if (area === 'auth') {
      if (name === 'authorize') {
        // Google 的登入頁：選好帳號就帶著 code 轉回網站
        const user = this.users.find((u) => u.password === null)
        const code = randomUUID()
        this.codes.set(code, { userId: user?.id ?? '', challenge: query.code_challenge })
        const back = new URL(query.redirect_to)
        back.searchParams.set('code', code)
        return [200, `<script>location.replace(${JSON.stringify(back.href)})</script>`]
      }
      if (name === 'token' || name === 'signup') {
        const user = name === 'signup' ? this.signUp(b) : this.authenticate(query.grant_type, b)
        return typeof user === 'string' ? [400, { code: 400, error_code: user, msg: user }] : [200, this.session(user)]
      }
      if (name === 'logout') {
        const token = (headers.authorization ?? '').replace('Bearer ', '')
        const mine = [token, this.pairs.get(token)] // scope=local 只撤銷這次登入，不然這個帳號全部撤銷
        for (const [t, id] of this.tokens) if (query.scope === 'local' ? mine.includes(t) : id === userId) this.tokens.delete(t)
        return [204]
      }
    }

    if (area === 'rest' && name === 'rpc') {
      if (fn === 'ping_usage' || fn === 'report_error') return [204]
      if (fn === 'leaderboard_weekly') {
        const me = this.users.find((u) => u.id === userId)
        const mine = { display_name: me?.displayName, answered: 60, correct: 45, accuracy: 75, qualified: true, is_me: true }
        return [200, me ? [mine, ...this.board.weekly] : []]
      }
      if (fn === 'leaderboard_streaks') return [200, this.board.streaks]
      if (fn === 'leaderboard_mock') return [200, this.board.mock]
      if (fn === 'delete_my_account' && userId) {
        for (const t of OWNED) this.tables[t] = this.tables[t].filter((r) => r.user_id !== userId)
        this.users = this.users.filter((u) => u.id !== userId)
        for (const [token, id] of this.tokens) if (id === userId) this.tokens.delete(token)
        return [204]
      }
    }

    if (area === 'rest' && name === 'profiles') {
      const user = this.users.find((u) => u.id === userId && query.id === `eq.${u.id}`)
      if (method === 'PATCH' && user) user.displayName = String(b.display_name)
      return method === 'PATCH' ? [204] : [200, user ? [{ display_name: user.displayName }] : []]
    }

    if (area === 'rest' && name in this.tables) {
      const rows = this.tables[name]
      if (method === 'GET') {
        const since = query.synced_at?.replace('gt.', '')
        const like = query.question_id?.replace('like.', '').replace(/[%*]$/, '')
        const found = rows
          .filter((r) => !OWNED.includes(name) || r.user_id === userId)
          .filter((r) => !since || Date.parse(String(r.synced_at)) > Date.parse(since))
          .filter((r) => !like || String(r.question_id).startsWith(like))
        const from = Number(query.offset ?? 0)
        return [200, found.slice(from, from + Number(query.limit ?? 1000))]
      }
      // 只能用自己的身分寫；回報可以匿名（user_id 是 null）
      const added = (Array.isArray(body) ? body : [body]) as Row[]
      if (OWNED.includes(name) ? !userId : added.some((r) => r.user_id && r.user_id !== userId)) {
        return [403, { code: '42501', message: 'new row violates row-level security policy' }]
      }
      for (const r of added) {
        const row = { synced_at: dbTime(), ...(OWNED.includes(name) && { user_id: userId }), ...r }
        const same = rows.findIndex((x) => (name === 'question_marks' ? x.user_id === userId && x.question_id === r.question_id : x.id === r.id))
        if (same < 0) rows.push(row)
        else if (name === 'question_marks') rows[same] = row // 其他的紀錄只增不改，重送的略過
      }
      return [201]
    }

    this.unexpected.push(`${method} ${path}`)
    return [404, { code: 'PGRST202', message: 'not found' }]
  }

  /** 找到人就回傳，不行就回傳錯誤代碼 */
  private authenticate(grant: string | undefined, b: Row): User | string {
    if (grant === 'password') {
      if ((b.gotrue_meta_security as Row | undefined)?.captcha_token !== 'captcha-ok') return 'captcha_failed'
      return this.users.find((u) => u.email === b.email && u.password === b.password) ?? 'invalid_credentials'
    }
    if (grant === 'pkce') {
      const flow = this.codes.get(String(b.auth_code))
      this.codes.delete(String(b.auth_code))
      const challenge = createHash('sha256').update(String(b.code_verifier)).digest('base64url')
      return this.users.find((u) => u.id === flow?.userId && flow.challenge === challenge) ?? 'flow_state_not_found'
    }
    const id = this.tokens.get(String(b.refresh_token))
    this.tokens.delete(String(b.refresh_token)) // 更新權杖只能用一次
    return this.users.find((u) => u.id === id) ?? 'refresh_token_not_found'
  }

  private signUp(b: Row): User | string {
    if (this.users.some((u) => u.email === b.email)) return 'user_already_exists'
    return this.addUser(String(b.email), String(b.password))
  }
}
