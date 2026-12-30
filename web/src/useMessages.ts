// 學姊傳訊息：依作答紀錄判斷該不該傳（messages.ts），同一件事只傳一次。訊息存在這台裝置
import { useEffect, useState } from 'react'
import type { Affection, SubjectMap } from './affection'
import type { useAnswers } from './answers'
import { sfx } from './audio'
import { COMEBACK_DAYS, fillPlayer, pickLine, type Character, type Line } from './characters'
import { fillVars, loadMessages, MESSAGE_SITUATION, messageEvents, saveMessages, type Message } from './messages'
import type { PlayerTitle } from './player'
import { unseenScene, type Scene } from './stories'

interface Options {
  characterMode: boolean // 只在角色模式傳
  characters: Character[]
  lines: Record<string, Line[]>
  stories: Record<string, Scene[]>
  seen: Set<string> // 看過的劇情
  affections: Map<string, Affection>
  subjects: SubjectMap | null
  answers: ReturnType<typeof useAnswers>
  dueIds: string[] // 今天到期的錯題
  player: PlayerTitle
}

export function useMessages({ characterMode, characters, lines, stories, seen, affections, subjects, answers, dueIds, player }: Options) {
  const [messages, setMessages] = useState<Message[]>(() => loadMessages())
  const [toast, setToast] = useState<Message | null>(null) // 剛收到的訊息，在畫面下方通知

  useEffect(() => {
    if (!characterMode || !characters.length || !subjects || !Object.keys(lines).length || !Object.keys(stories).length) return
    if (answers.status === 'syncing') return // 登入時等雲端的紀錄同步完，不然會誤判「久沒上線」
    const stageOf = (c: Character) => affections.get(c.id)?.stage ?? 0
    const events = messageEvents({
      characters,
      records: answers.records,
      dueIds,
      subjects,
      newScenes: characters.flatMap((c) => {
        const scene = unseenScene(c.id, stories[c.id] ?? [], stageOf(c), seen)
        return scene ? [{ character: c.id, stage: scene.stage }] : []
      }),
      comebackDays: COMEBACK_DAYS,
    })
    const known = new Set(messages.map((m) => m.key))
    const fresh = events.flatMap((e): Message[] => {
      const c = characters.find((x) => x.id === e.character)
      const line = c && !known.has(e.key) ? pickLine(lines[c.id] ?? [], MESSAGE_SITUATION[e.kind], stageOf(c)) : null
      if (!c || !line) return []
      const text = fillVars(fillPlayer(line.text, player), e.vars)
      return [{ key: e.key, kind: e.kind, character: c.id, text, expression: line.expression, at: new Date().toISOString(), read: false }]
    })
    if (!fresh.length) return
    const next = [...messages, ...fresh]
    setMessages(next)
    saveMessages(next)
    setToast(fresh[fresh.length - 1])
    sfx('message')
  }, [characterMode, characters, subjects, lines, stories, answers.status, answers.records, dueIds, seen, affections, messages, player])

  const readThread = (characterId: string) => {
    if (!messages.some((m) => m.character === characterId && !m.read)) return
    const next = messages.map((m) => (m.character === characterId ? { ...m, read: true } : m))
    setMessages(next)
    saveMessages(next)
  }

  return { messages, toast, dismissToast: () => setToast(null), readThread }
}
