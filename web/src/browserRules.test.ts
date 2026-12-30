// 分辨 App 內建的瀏覽器和 Safari（browserRules.ts）。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { hasSilentMode, inAppBrowser, isSafari } from './browserRules.ts'

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)'
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko)' // iPad 預設也裝成 Mac
const ANDROID = 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko)'
const WEBVIEW = 'Mozilla/5.0 (Linux; Android 15; Pixel 9; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/140.0.0.0 Mobile Safari/537.36'

test('App 內建的瀏覽器：認得出是哪個 App', () => {
  assert.equal(inAppBrowser(`${IPHONE} Mobile/15E148 Safari Line/14.20.0`), 'LINE')
  assert.equal(inAppBrowser(`${WEBVIEW} Line/14.20.0/IAB`), 'LINE')
  assert.equal(inAppBrowser(`${IPHONE} Mobile/15E148 [FBAN/FBIOS;FBAV/500.0.0.0.0;FBBV/1]`), 'Facebook')
  assert.equal(inAppBrowser(`${WEBVIEW} [FB_IAB/FB4A;FBAV/500.0.0.0;]`), 'Facebook')
  assert.equal(inAppBrowser(`${IPHONE} Mobile/15E148 Instagram 350.0.0.0 (iPhone16,1; iOS 18_2)`), 'Instagram')
  assert.equal(inAppBrowser(WEBVIEW), 'App') // Android 上沒有特別標名字的 App
  assert.equal(inAppBrowser(`${IPHONE} Mobile/15E148`), 'App') // iPhone 上沒有特別標名字的 App
  assert.equal(inAppBrowser(MAC), 'App') // iPad
})

test('平常的瀏覽器不是', () => {
  for (const ua of [
    `${IPHONE} Version/18.2 Mobile/15E148 Safari/604.1`,
    `${IPHONE} CriOS/140.0.1 Mobile/15E148 Safari/604.1`,
    `${IPHONE} FxiOS/140.0 Mobile/15E148 Safari/605.1.15`,
    `${IPHONE} EdgiOS/140.0 Version/18.0 Mobile/15E148 Safari/604.1`,
    `${IPHONE} GSA/350.0 Mobile/15E148 Safari/604.1`,
    `${MAC} Version/18.2 Safari/605.1.15`,
    `${ANDROID} Chrome/140.0.0.0 Mobile Safari/537.36`,
    `${ANDROID} SamsungBrowser/28.0 Chrome/130.0.0.0 Mobile Safari/537.36`,
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0',
    'Mozilla/5.0 (Android 15; Mobile; rv:140.0) Gecko/140.0 Firefox/140.0',
    '',
  ]) assert.equal(inAppBrowser(ua), null, ua)
  assert.equal(inAppBrowser(`${IPHONE} Mobile/15E148`, true), null, '從主畫面打開的')
})

test('靜音模式的提醒：只給 iPhone 和 iPad；iPad 裝成 Mac 也認得出來', () => {
  assert.equal(hasSilentMode(`${IPHONE} Version/18.2 Mobile/15E148 Safari/604.1`, 5), true)
  assert.equal(hasSilentMode(`${IPHONE} CriOS/140.0.1 Mobile/15E148 Safari/604.1`, 5), true)
  assert.equal(hasSilentMode(`${MAC} Version/18.2 Safari/605.1.15`, 5), true, 'iPad')
  assert.equal(hasSilentMode(`${MAC} Version/18.2 Safari/605.1.15`, 0), false, 'Mac')
  assert.equal(hasSilentMode(`${ANDROID} Chrome/140.0.0.0 Mobile Safari/537.36`, 5), false)
})

test('Safari：iPhone、iPad、Mac 都算；別家瀏覽器、App 裡的、從主畫面打開的不算', () => {
  assert.equal(isSafari(`${IPHONE} Version/18.2 Mobile/15E148 Safari/604.1`), true)
  assert.equal(isSafari(`${MAC} Version/18.2 Safari/605.1.15`), true)
  assert.equal(isSafari(`${IPHONE} Version/18.2 Mobile/15E148 Safari/604.1`, true), false)
  assert.equal(isSafari(`${IPHONE} CriOS/140.0.1 Mobile/15E148 Safari/604.1`), false)
  assert.equal(isSafari(`${IPHONE} Mobile/15E148 Safari Line/14.20.0`), false)
  assert.equal(isSafari(`${ANDROID} Chrome/140.0.0.0 Mobile Safari/537.36`), false)
  assert.equal(isSafari(WEBVIEW), false)
})
