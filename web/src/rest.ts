import { SUPABASE_KEY, SUPABASE_URL } from './supabaseConfig'

/**
 * 不帶登入身分，直接呼叫 Supabase 的 REST API：使用統計、全站正確率、匿名回報。
 * 沒登入的人也會用到這些，不必為了它們下載 supabase-js（supabase.ts）。
 *
 * 給 body 就是 POST，沒有是 GET。失敗時丟出錯誤，code 是資料庫的錯誤代碼（連不上網路時沒有）。
 */
export async function anonRequest<T>(path: string, body?: object): Promise<T | null> {
  const res = await fetch(`${SUPABASE_URL}/rest/v1/${path}`, {
    method: body ? 'POST' : 'GET',
    headers: { apikey: SUPABASE_KEY, ...(body && { 'Content-Type': 'application/json' }) },
    body: body && JSON.stringify(body),
    keepalive: !!body, // 使用統計會在關掉分頁時送，讓請求送完
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) throw Object.assign(new Error(data?.message ?? `HTTP ${res.status}`), { code: data?.code as string | undefined })
  return data
}
