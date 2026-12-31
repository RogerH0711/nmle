// 劇情資料的純函式（不依賴瀏覽器與 Vite，Node 的測試可以直接載入；stories.ts 會讀 import.meta.env）
import type { StoryLine } from './stories'

/** 這段劇情裡她用到的表情（含選項後的台詞；沒寫表情的台詞是 normal）：預載立繪、檢查立繪齊不齊都用這個 */
export function sceneExpressions(lines: StoryLine[], characterId: string): string[] {
  const out = new Set(['normal'])
  const walk = (ls: StoryLine[]) => {
    for (const l of ls) {
      if (l.speaker === characterId && l.expression) out.add(l.expression)
      for (const o of l.options ?? []) walk(o.lines)
    }
  }
  walk(lines)
  return [...out]
}

/**
 * 接下來會念到的台詞 id，讓配音先下載：她後面的幾句；後面不夠、停在還沒選的選項時，加上每個選項後她的第一句。
 * timeline 是 stories.ts 的 storyTimeline 攤平的順序，pos 是正在播的那一句
 */
export function upcomingVoices(timeline: StoryLine[], pos: number, characterId: string, count = 3): string[] {
  const hers = (lines: StoryLine[]) => lines.flatMap((l) => (l.speaker === characterId && l.id ? [l.id] : []))
  const next = hers(timeline.slice(pos + 1)).slice(0, count)
  if (next.length === count) return next
  return [...next, ...(timeline.at(-1)?.options ?? []).flatMap((o) => hers(o.lines).slice(0, 1))]
}
