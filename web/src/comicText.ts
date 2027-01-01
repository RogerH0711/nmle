// 漫畫版「怎麼玩」（GuideComic.tsx）的文字。台詞照 characters.md「台詞寫法」：這時還是初識，也還不知道要叫學弟還是學妹。
// \n 是對話框裡換行的地方（照語氣斷，不要斷在詞中間）。
// 對白用漫畫字型 fonts/comic.woff2，檔案裡只有用得到的字：改了字要重跑 art/comic_font.py，comicText.test.ts 會檢查有沒有漏。

export const COMIC = {
  open: {
    note: (from: number, to: number, total: number) => `${from}–${to} 年的歷屆試題，共 ${total.toLocaleString('en-US')} 題。\n免費，不用登入。`,
    say: '你來啦！\n一階考古題，\n我們五個陪你刷！',
  },
  map: {
    note: (n: number) => `點一位學姊，\n一次一起讀 ${n} 題。`,
    say: '想讀哪一科，\n就去找誰。\n解剖找我。',
  },
  answer: {
    note: '點選項，馬上知道對錯。',
    say: '錯了就看詳解，\n不准直接\n跳下一題。',
  },
  review: {
    note: '答錯的題目，隔幾天會再回來考你。',
    days: (n: number) => `${n} 天`,
    say: '你答錯的每一題，\n我都會記得。\n到期那天，\n圖書館見喔。',
  },
  close: {
    note: '答對題目、複習錯題，好感度就會升，\n看得到新劇情，也能換新衣服。',
    say: '常來的話，\n慢慢就熟了。\n有些事，\n熟了我才會說喔。',
  },
  end: {
    say: '所以，今天先找誰？',
    aside: '看我幹嘛，選啊。',
  },
}

/** 第三格的示範題：真的考古題，字最少的一題。內容和正解由 comicText.test.ts 對照題庫 */
export const SAMPLE = {
  id: '112020_2_077',
  source: '112 年第一次 醫學(二) 第 77 題',
  stem: '下列何項器官或組織的再生能力最強？',
  options: ['肺', '肌肉', '胰', '肝'],
  answer: 3,
  picked: 1, // 示範答錯
}

/** 第二格的學姊標在地圖上的位置（直式地圖的百分比）。和 data/map.json 的 tall 一樣，comicText.test.ts 會檢查 */
export const PINS: Record<string, [number, number]> = {
  anatomy_lab: [10, 53],
  lab: [88, 26],
  hospital: [63, 19],
  cafe: [56, 75],
  track: [50, 51],
}
