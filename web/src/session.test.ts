// 什麼時候要載入 supabase-js。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createClient } from '@supabase/supabase-js'
import { needsSupabase, SESSION_KEY } from './session.ts'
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

test('登入狀態的鍵和 supabase-js 的預設值一樣：換掉的話已經登入的人會被登出', () => {
  const { auth } = createClient(SUPABASE_URL, SUPABASE_KEY, { auth: { persistSession: false, autoRefreshToken: false } })
  assert.equal((auth as unknown as { storageKey: string }).storageKey, SESSION_KEY)
})
