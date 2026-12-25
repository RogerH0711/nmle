import { splitScripts, type Piece } from './scriptText'

/** 一小段文字，有上下標就照著顯示 */
export function Script({ piece }: { piece: Piece }) {
  if (piece.script === 'sub') return <sub>{piece.text}</sub>
  if (piece.script === 'sup') return <sup>{piece.text}</sup>
  return <>{piece.text}</>
}

/** 題幹、選項、詳解的文字：V_max 顯示成 V 加下標 max */
export function RichText({ text }: { text: string }) {
  return (
    <>
      {splitScripts(text).map((p, i) => (
        <Script key={i} piece={p} />
      ))}
    </>
  )
}
