import { reload } from './backStack'

// 重新整理成最新的版本。網站更新過、舊版要的檔案已經不在伺服器上時用（LoginDialog.tsx）。
// 只重新整理沒有用：新版的 service worker 還沒下載好之前，重新整理拿到的還是快取裡的舊版。

const WAIT_MS = 8000 // 等新版下載好、接手的上限，超過就直接重新整理

export async function reloadToLatest() {
  await Promise.race([newVersion().catch(() => {}), new Promise((resolve) => setTimeout(resolve, WAIT_MS))])
  reload()
}

/** 等新版的 service worker 接手（下載好就會自己接手，見 vite.config.ts）；沒有 service worker 或已經是最新版就不等 */
async function newVersion() {
  const reg = await (navigator.serviceWorker as ServiceWorkerContainer | undefined)?.getRegistration()
  await reg?.update() // 問伺服器有沒有更新的版本
  const next = reg?.installing ?? reg?.waiting
  if (!next) return
  await new Promise<void>((resolve) => {
    const check = () => {
      if (next.state === 'activated') resolve()
    }
    next.addEventListener('statechange', check)
    check()
  })
}
