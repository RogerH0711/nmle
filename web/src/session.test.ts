// 什麼時候要載入 supabase-js。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createClient } from '@supabase/supabase-js'
import { loginReturn, needsSupabase, SESSION_KEY, userOf } from './session.ts'
import { SUPABASE_KEY, SUPABASE_URL } from './supabaseConfig.ts'

test('沒登入、不是從登入頁轉回來：不載入 supabase-js', () => {
  assert.equal(needsSupabase(null, ''), false)
  assert.equal(needsSupabase(null, '?utm_source=dcard'), false)
  assert.equal(needsSupabase(null, '?error=access_denied&error_description=cancelled'), false) // 在 Google 按了取消
})

test('有登入紀錄，或從 Google 登入頁帶著 code 轉回來：載入', () => {
  assert.equal(needsSupabase('{"access_token":"…"}', ''), true)
  assert.equal(needsSupabase(null, '?code=3f0c1a5e'), true)
  assert.equal(needsSupabase(null, '?utm_source=line&code=3f0c1a5e'), true)
})

test('從 Google 登入頁轉回來：分得出要換登入狀態、自己按取消、被拒絕', () => {
  assert.equal(loginReturn(''), null)
  assert.equal(loginReturn('?utm_source=dcard'), null)
  assert.equal(loginReturn('?utm_source=line&code=3f0c1a5e'), 'code')
  assert.equal(loginReturn('?error=access_denied&error_description=The+user+denied'), 'cancelled')
  assert.deepEqual(loginReturn('?error=access_denied&error_code=signup_disabled'), { error: 'signup_disabled' })
  assert.deepEqual(loginReturn('?error=server_error&error_code=unexpected_failure'), { error: 'unexpected_failure' })
  assert.deepEqual(loginReturn('?error=server_error&error_description=x'), { error: 'server_error' })
  // 任何人都能做出這種網址，內容不要照抄到畫面上
  assert.deepEqual(loginReturn(`?error=${encodeURIComponent('帳號異常，請到 evil.example 登入')}`), { error: 'unknown' })
})

test('登入紀錄是誰的：權杖過期也算；沒有登入、內容壞掉或看不懂就是沒有', () => {
  const user = { id: '7b1f…', email: 'a@users.invalid' }
  assert.deepEqual(userOf(JSON.stringify({ access_token: '…', refresh_token: '…', expires_at: 1, user })), user)
  for (const bad of [null, '', 'null', '{', '[]', '"x"', '{"access_token":"…"}', '{"user":null}', '{"user":{}}']) {
    assert.equal(userOf(bad), null, String(bad))
  }
})

test('登入狀態的鍵和 supabase-js 的預設值一樣：換掉的話已經登入的人會被登出', () => {
  const { auth } = createClient(SUPABASE_URL, SUPABASE_KEY, { auth: { persistSession: false, autoRefreshToken: false } })
  assert.equal((auth as unknown as { storageKey: string }).storageKey, SESSION_KEY)
})
