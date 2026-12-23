// 這台裝置的隨機代碼（存在瀏覽器）。只是亂數，不含任何個人資料；清掉瀏覽器資料就會換一個。
// 使用統計（算有幾台裝置在用）和回報疑義（限制頻率）各用各的：登入時的回報會連到帳號，
// 共用同一個代碼的話，對照兩張表就知道使用統計的那台裝置是誰。
const KEYS = { usage: 'nmle.device.v1', report: 'nmle.device.report.v1' }
const cached: Partial<Record<keyof typeof KEYS, string>> = {}

export function deviceId(purpose: keyof typeof KEYS): string {
  let id = cached[purpose]
  if (id) return id
  try {
    id = localStorage.getItem(KEYS[purpose]) ?? undefined
    if (!id) {
      id = crypto.randomUUID()
      localStorage.setItem(KEYS[purpose], id)
    }
  } catch {
    id ??= crypto.randomUUID() // 無痕模式等存不了的情況：這次瀏覽用同一個
  }
  return (cached[purpose] = id)
}
