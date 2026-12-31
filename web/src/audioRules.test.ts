// 聲音的規則。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chooseBgm, clockMoves, DEFAULT_AUDIO, keepRecent, namedVoiceId, normalizeAudio, voiceKeys } from './audioRules.ts'

test('設定：預設靜音；壞掉或超出範圍的值改回預設或夾在 0–1', () => {
  assert.equal(DEFAULT_AUDIO.enabled, false)
  assert.deepEqual(normalizeAudio(null), DEFAULT_AUDIO)
  assert.deepEqual(normalizeAudio({ enabled: true, bgm: 2, sfx: -1, voice: 'x' }), { enabled: true, bgm: 1, sfx: 0, voice: DEFAULT_AUDIO.voice })
})

const base = { characterMode: true, mockRunning: false, story: null, onMap: false, runKind: null, runCharacter: null }

test('BGM：一般模式、模擬考作答中不放', () => {
  assert.equal(chooseBgm({ ...base, characterMode: false, onMap: true }), null)
  assert.equal(chooseBgm({ ...base, mockRunning: true, onMap: true }), null)
})

test('BGM：地圖、和學姊讀書、錯題複習、劇情各有曲目', () => {
  assert.equal(chooseBgm({ ...base, onMap: true }), 'map')
  assert.equal(chooseBgm({ ...base, runKind: 'character', runCharacter: 'fei' }), 'theme_fei')
  assert.equal(chooseBgm({ ...base, runKind: 'review' }), 'library')
  assert.equal(chooseBgm({ ...base, runKind: 'paper' }), 'map')
  assert.equal(chooseBgm({ ...base, onMap: true, story: { character: 'ying' } }), 'theme_ying')
  assert.equal(chooseBgm({ ...base, story: { character: 'ying', bgm: 'festival' } }), 'festival')
})

test('語音：先找學弟／學妹的版本，再找共用的', () => {
  assert.deepEqual(voiceKeys('fei-correct-001', '學妹'), ['fei-correct-001.f', 'fei-correct-001'])
})

test('會念出名字的台詞（{gift} 禮物、{rival} 吃醋的對象），每個名字各一個語音檔；沒有的用台詞 id', () => {
  assert.equal(namedVoiceId({ id: 'fei-gift-001', text: '{gift}？……喔，謝謝。' }, 'gift', 'latte'), 'fei-gift-001.latte')
  assert.equal(namedVoiceId({ id: 'fei-gift-002', text: '送我的？' }, 'gift', 'latte'), 'fei-gift-002')
  assert.deepEqual(voiceKeys('fei-gift-001.latte', '學弟'), ['fei-gift-001.latte.m', 'fei-gift-001.latte'])
  assert.equal(namedVoiceId({ id: 'ying-jealous-003', text: '{rival}教得好嗎？' }, 'rival', 'zhixun'), 'ying-jealous-003.zhixun')
  assert.equal(namedVoiceId({ id: 'ying-jealous-002', text: '身上有別人的咖啡味呢。' }, 'rival', 'zhixun'), 'ying-jealous-002')
})

test('解碼後的音檔只留最近用過的幾個：用到的移到最後，超過就丟最舊的', () => {
  const cache = new Map<string, string>()
  const made: string[] = []
  const get = (k: string) => keepRecent(cache, k, 2, () => (made.push(k), `buf-${k}`))
  assert.equal(get('map'), 'buf-map')
  get('library')
  assert.equal(get('map'), 'buf-map') // 還在：不重新載入
  get('story') // 超過兩個：丟掉最久沒用的 library
  assert.deepEqual([...cache.keys()], ['map', 'story'])
  get('library')
  assert.deepEqual(made, ['map', 'library', 'story', 'library'])
})

test('時間有沒有在走：卡住的裝置會跳 0.01 秒，不算有走；正常播放、慢半拍才開始的都算', () => {
  assert.equal(clockMoves(0, 0, 800), false)
  assert.equal(clockMoves(0, 0.01, 800), false)
  assert.equal(clockMoves(0.02, 0.03, 3000), false)
  assert.equal(clockMoves(1.2, 2, 800), true)
  assert.equal(clockMoves(0, 0.3, 800), true) // 藍牙耳機剛接上，慢了半秒才開始
})
