// 線上錯誤回報：哪些要送、遮掉什麼。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { browserLabel, entryKey, MESSAGE_MAX, pageOf, scrub, STACK_MAX, toEntry } from './errorRules.ts'

const ASSETS = 'https://example.test/nmle/assets/'
const fail = (message: string, stack = `Error: ${message}\n    at f (${ASSETS}index-abc.js:1:100)`, name = 'Error') => ({ name, message, stack })

test('自己的程式出錯：回報，網址縮短', () => {
  assert.deepEqual(toEntry('error', fail('x is undefined', `TypeError: x is undefined\n    at f (${ASSETS}index-abc.js:1:100)`, 'TypeError'), ASSETS), {
    kind: 'error',
    message: 'TypeError: x is undefined',
    stack: 'TypeError: x is undefined\n    at f (assets/index-abc.js:1:100)',
  })
})

test('Safari 的 stack 格式也認得出是自己的程式', () => {
  assert.equal(toEntry('error', fail('x', `f@${ASSETS}index-abc.js:1:100\n@${ASSETS}index-abc.js:1:200`), ASSETS)?.stack, 'f@assets/index-abc.js:1:100\n@assets/index-abc.js:1:200')
})

test('不是我們的程式：擴充功能、App 塞進頁面的 script、跨網域的 Script error 都不送', () => {
  assert.equal(toEntry('error', fail('x', 'Error: x\n    at chrome-extension://abc/content.js:1:1'), ASSETS), null)
  assert.equal(toEntry('error', fail('x', 'global code@https://example.test/nmle/:3:10'), ASSETS), null)
  assert.equal(toEntry('promise', fail('x', 'Error: x\n    at chrome-extension://abc/content.js:1:1'), ASSETS), null)
  assert.equal(toEntry('error', { message: 'Script error.' }, ASSETS), null)
  assert.equal(toEntry('promise', 'Object Not Found Matching Id:1', ASSETS), null)
  assert.equal(toEntry('promise', undefined, ASSETS), null)
})

test('連不上網路、取消的請求、不准自動播放聲音：不送', () => {
  for (const m of ['Failed to fetch', 'Failed to fetch (abc.supabase.co)', 'Load failed', 'NetworkError when attempting to fetch resource.', 'TypeError: Failed to fetch']) {
    assert.equal(toEntry('sync', fail(m), ASSETS), null, m)
  }
  assert.equal(toEntry('promise', fail('The user aborted a request.', undefined, 'AbortError'), ASSETS), null)
  assert.equal(toEntry('promise', fail('play() failed', undefined, 'NotAllowedError'), ASSETS), null)
  assert.equal(toEntry('sync', fail('登入權杖過期，連上線才能換新的', undefined, 'SessionPendingError'), ASSETS), null)
})

test('載入不了 supabase-js：載入時回報一次就好，同步時不重複', () => {
  for (const m of [`Failed to fetch dynamically imported module: ${ASSETS}a.js`, 'Importing a module script failed.', `error loading dynamically imported module: ${ASSETS}a.js`]) {
    assert.ok(toEntry('load', fail(m), ASSETS), m)
    assert.equal(toEntry('sync', fail(m), ASSETS), null, m)
  }
})

test('部署後找不到舊檔案、題庫檔案 404、資料庫拒絕：要送', () => {
  assert.ok(toEntry('promise', fail(`Failed to fetch dynamically imported module: ${ASSETS}a.js`), ASSETS))
  assert.equal(toEntry('load', fail('index.json 404'), ASSETS)?.message, 'index.json 404')
  assert.ok(toEntry('sync', fail('new row violates row-level security policy for table "answers"'), ASSETS))
  assert.ok(toEntry('promise', { code: '42501', message: 'permission denied' }, ASSETS)) // supabase 的錯誤物件沒有 stack
})

test('畫面壞掉一定送，附上元件的位置；丟出來的不是 Error 也一樣', () => {
  const e = toEntry('render', fail('Failed to fetch'), ASSETS, `\n    at Story (${ASSETS}index-abc.js:1:5)\n    at App`)
  assert.match(e!.stack!, /\n--\n {0,4}at Story \(assets\/index-abc\.js:1:5\)/)
  assert.equal(toEntry('render', '壞掉了', ASSETS)?.message, '壞掉了')
  assert.equal(toEntry('render', '', ASSETS)?.message, '（沒有訊息）')
})

test('遮掉網址參數、Email、權杖、id', () => {
  assert.equal(scrub('at https://example.test/nmle/?code=abc-123:10:5'), 'at https://example.test/nmle/:10:5')
  assert.equal(scrub('at https://example.test/nmle/#access_token=abc'), 'at https://example.test/nmle/')
  assert.equal(scrub('user someone.name+tag@mail.example.com 找不到'), 'user [email] 找不到')
  assert.equal(scrub('jwt eyJhbGciOi.eyJzdWIi.abc_-1'), 'jwt [token]')
  assert.equal(scrub('id 11111111-1111-4111-8111-111111111111'), 'id [id]')
})

test('太長的截短，資料庫放得下', () => {
  const e = toEntry('error', fail('長'.repeat(999), `Error\n at ${ASSETS}${'a'.repeat(9999)}`), ASSETS)!
  assert.equal(e.message.length, MESSAGE_MAX)
  assert.equal(e.stack!.length, STACK_MAX)
})

test('送過沒有：stack 前三行一樣就是同一個', () => {
  const at = (last: string) => toEntry('error', fail('x', ['Error: x', `at ${ASSETS}a.js:1:1`, `at ${ASSETS}a.js:1:2`, last].join('\n')), ASSETS)!
  assert.equal(entryKey(at('at one')), entryKey(at('at two')))
  assert.notEqual(entryKey(at('at one')), entryKey({ ...at('at one'), message: 'y' }))
})

test('畫面只留路徑，不含使用者打的搜尋字', () => {
  assert.equal(pageOf('#/bank/115090_1/62?q=心臟'), '#/bank/115090_1/62')
  assert.equal(pageOf('#/bank?q=heart'), '#/bank')
  assert.equal(pageOf('#access_token=abc'), null)
  assert.equal(pageOf(''), null)
})

test('瀏覽器名稱', () => {
  const iphone = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)'
  const mac = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15'
  const win = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'
  const android = 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko)'
  assert.equal(browserLabel(`${iphone} Version/18.2 Mobile/15E148 Safari/604.1`), 'Safari 18 / iOS 18')
  assert.equal(browserLabel(`${iphone} CriOS/140.0.1 Mobile/15E148 Safari/604.1`), 'Chrome 140 / iOS 18')
  assert.equal(browserLabel(`${iphone} Mobile/15E148 Safari Line/14.20.0`), 'LINE 14 / iOS 18')
  assert.equal(browserLabel(`${iphone} Mobile/15E148`), 'WebView / iOS 18')
  assert.equal(browserLabel(mac), 'Safari 18 / macOS')
  assert.equal(browserLabel(mac, 5), 'Safari 18 / iPadOS')
  assert.equal(browserLabel(win), 'Chrome 140 / Windows')
  assert.equal(browserLabel(`${win} Edg/140.0.0.0`), 'Edge 140 / Windows')
  assert.equal(browserLabel(`${android} Chrome/140.0.0.0 Mobile Safari/537.36`), 'Chrome 140 / Android')
  assert.equal(browserLabel(`${android.replace('K)', 'K; wv)')} Version/4.0 Chrome/140.0.0.0 Mobile Safari/537.36`), 'WebView 140 / Android')
  assert.equal(browserLabel('Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0'), 'Firefox 140 / Linux')
  assert.equal(browserLabel(''), '其他 / 其他')
})
