// 分辨兩種會讓人登入不了、或紀錄不見的瀏覽器。不依賴瀏覽器環境，方便測試；提醒畫在 BrowserNotice.tsx。

/**
 * App 內建的瀏覽器：在 LINE、Instagram、Dcard 裡點連結開的那種。Google 不准在裡面登入（403 disallowed_useragent），
 * 紀錄也和 Safari、Chrome 分開存。回傳 App 的名稱，認不出是哪個時是「App」；平常的瀏覽器是 null。
 * standalone：從主畫面打開的。iPhone 上它的 user agent 和內建瀏覽器一樣沒有 Safari/，但不是。
 */
export function inAppBrowser(ua: string, standalone = false): string | null {
  if (standalone) return null
  if (/\bLine\//.test(ua)) return 'LINE'
  if (/\bFBA[NV]\/|\bFB_IAB\//.test(ua)) return 'Facebook'
  if (/\bInstagram\b/.test(ua)) return 'Instagram'
  // Android 的 WebView 會標 wv；蘋果裝置上的瀏覽器（Safari、Chrome、Firefox……）都寫著 Safari/，只有 App 裡的沒有
  return /; wv\)/.test(ua) || (/AppleWebKit\//.test(ua) && !/Safari\//.test(ua)) ? 'App' : null
}

/** iPhone、iPad：靜音模式開著時，網頁的聲音也會一起關掉。iPad 的 user agent 和 Mac 一樣，用觸控分辨 */
export function hasSilentMode(ua: string, touchPoints: number): boolean {
  return /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touchPoints > 1)
}

/**
 * 蘋果的 Safari。有用 Safari 的日子累積七天都沒在這個網站點過東西，網站存的資料（作答紀錄也在裡面）會被整個刪掉
 * （webkit.org/blog/10218）。從主畫面打開的不算，那裡的資料不會這樣刪。
 */
export function isSafari(ua: string, standalone = false): boolean {
  return !standalone && /Version\/[\d.]+ .*Safari\//.test(ua) && !/Chrome\/|Android/.test(ua) && inAppBrowser(ua) === null
}
