import { test } from 'node:test'
import assert from 'node:assert/strict'
import { upcomingVoices } from './storyRules.ts'
import type { StoryLine } from './stories.ts'

const her = (id: string): StoryLine => ({ speaker: 'fei', id, text: id })
const other = (speaker: string): StoryLine => ({ speaker, text: '……' })

test('劇情先下載的語音：她後面的幾句，跳過旁白、玩家和正在念的這句', () => {
  const lines = [her('1'), other('narration'), her('2'), other('player'), her('3'), her('4'), her('5')]
  assert.deepEqual(upcomingVoices(lines, 0, 'fei'), ['2', '3', '4'])
  assert.deepEqual(upcomingVoices(lines, 0, 'fei', 1), ['2'])
  assert.deepEqual(upcomingVoices(lines, 5, 'fei'), ['5'])
  assert.deepEqual(upcomingVoices(lines, 6, 'fei'), [])
})

test('劇情先下載的語音：快到選項時，每個選項後她的第一句也算；後面還夠就先不用', () => {
  const choice: StoryLine = {
    speaker: 'choice',
    options: [
      { text: '好', lines: [other('narration'), her('a1'), her('a2')] },
      { text: '不好', lines: [her('b1')] },
      { text: '……', lines: [other('narration')] },
    ],
  }
  assert.deepEqual(upcomingVoices([her('1'), her('2'), choice], 0, 'fei'), ['2', 'a1', 'b1'])
  assert.deepEqual(upcomingVoices([her('1'), choice], 1, 'fei'), ['a1', 'b1'], '停在選項時')
  assert.deepEqual(upcomingVoices([her('1'), her('2'), her('3'), her('4'), choice], 0, 'fei'), ['2', '3', '4'])
})
