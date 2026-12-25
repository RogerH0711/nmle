// 題目和詳解的上下標。執行：npm test
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { plainScripts, splitScripts } from './scriptText.ts'
import type { ExamFile } from './types.ts'

/** 用 HTML 的寫法表示結果，比較好讀 */
const html = (text: string) => splitScripts(text).map((p) => (p.script ? `<${p.script}>${p.text}</${p.script}>` : p.text)).join('')

test('題庫裡的各種記號都轉成上下標', () => {
  for (const [text, expected] of [
    ['K_M 不變、V_max 下降', 'K<sub>M</sub> 不變、V<sub>max</sub> 下降'],
    ['GABA_A 受體', 'GABA<sub>A</sub> 受體'],
    ['G_(i/o)', 'G<sub>i/o</sub>'],
    ['PrP^SC', 'PrP<sup>SC</sup>'],
    ['V_{max}', 'V<sub>max</sub>'], // AI 詳解的寫法
    ['T_H17、T_R1', 'T<sub>H</sub>17、T<sub>R</sub>1'], // 原卷只有字母是下標
    ['T_H cell', 'T<sub>H</sub> cell'],
    ['10^-3', '10<sup>-3</sup>'],
    ['CO₂ 和 Ca²⁺', 'CO₂ 和 Ca²⁺'], // 本來就是 Unicode 上下標的不動
    ['snake_case_name', 'snake_case_name'], // 後面還接著英數字的不是記號
    ['沒有記號', '沒有記號'],
  ])
    assert.equal(html(text), expected, text)
  assert.equal(plainScripts('K_M 與 V_max'), 'KM 與 Vmax')
})

test('真實題庫：題目和詳解沒有剩下沒轉的記號', () => {
  const data = new URL('../../data/', import.meta.url)
  const texts = readdirSync(new URL('questions/', data)).flatMap((f) => {
    const { questions } = JSON.parse(readFileSync(new URL(`questions/${f}`, data), 'utf-8')) as ExamFile
    return questions.flatMap((q) => [q.stem, ...q.options].map((text) => [q.id, text]))
  })
  for (const f of readdirSync(new URL('explanations/', data)))
    for (const [n, { text }] of Object.entries((JSON.parse(readFileSync(new URL(`explanations/${f}`, data), 'utf-8')) as { questions: Record<string, { text: string }> }).questions))
      texts.push([`詳解 ${f} ${n}`, text])
  const left = texts.filter(([, text]) => /[A-Za-z0-9)][_^][A-Za-z0-9({+-]/.test(plainScripts(text)))
  assert.deepEqual(left.map(([id]) => id), [])
})
