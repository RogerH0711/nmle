# 五位學姊的候選聲音：Qwen3-TTS VoiceDesign 用文字描述生成聲音，給 Roger 挑一個當參考音檔
#
# 環境：.venv-tts-fast（faster-qwen3-tts 0.5.4 + transformers 5.15.1，5.20 載入會出錯），3070 上約 0.5 倍即時。
#   .venv-tts-fast/Scripts/python.exe -X utf8 art/voice_design.py [角色 id ...] [--only B] [--seeds 7-18]
# 已經有的檔案不重做。
# 輸出：art/bakeoff/voice/<角色>/<描述>_s<seed>.wav（不進 repo）
#
# VoiceDesign 每次生成都會抽一個新的聲音，同一段描述換 seed 就是不同的人，所以每段描述跑幾個 seed。
# 描述 A 直接寫「台灣口音」；描述 B 改寫成具體的發音特徵（捲舌輕、沒有兒化音），看哪種比較像台灣人。
import argparse
from pathlib import Path

OUT = Path(__file__).parent / 'bakeoff' / 'voice'
SEEDS = range(1, 7)  # 3 個常常全部念錯同一個詞（夏以晴的「配速」），多抽幾個再用 voice_check.py 篩
TAIWAN = '台灣人說的國語：捲舌音輕、不帶兒化音，語尾助詞自然。'
# Qwen3-TTS 照大陸讀音，「姊」念成 zǐ（台灣念 jiě），送進模型前換成同音的字
SAY = str.maketrans({'姊': '姐'})

NAMES = {'jingcheng': '沈靜澄', 'yiqing': '夏以晴', 'ying': '葉縈', 'zhixun': '溫芷薰', 'fei': '顏緋'}

# 試聽的句子取自 characters.md 的台詞範例，{player} 代入「學弟」
VOICES = {
    'jingcheng': {
        'person': '26歲的女研究生，解剖學助教，寡言冷靜。',
        'voice': '中低音，音色清冷乾淨，語速慢，句子之間常有停頓，語調平穩、起伏很小，帶一點知性的距離感，但不兇。',
        'text': '……正確。手的位置，記住了就不要忘。三天沒來。……我把你的位子留著。只是剛好沒人坐而已。',
        # 12/23 Roger：A、B「太像大陸腔，聲音太老」。G、H 改用 Breeze 自己生成（voice_design_breeze.py）
        'G': {
            'breeze': 'A 24-year-old Taiwanese woman, a graduate student, speaking everyday Taiwanese Mandarin the way educated young people in Taipei talk today: natural, modern and casual, light and soft pronunciation, not a news broadcaster, and not a heavy rural accent. '
                      'Cool, calm and composed, a clear youthful medium-low voice, quiet and gentle, unhurried, clear articulation.',
            'text': '你來了。今天先看上肢，骨頭、肌肉、神經寫在一起，比較好記。錯的地方我都有幫你畫起來。謝謝你每天都來，明天我也在這裡。',
        },
        'H': {
            'breeze': '一位24歲的台灣女生，研究生，說話是現在台北年輕人平常聊天的台灣口音，自然不做作，不是播音腔，也沒有很重的鄉音。'
                      '聲音年輕、清冷乾淨，中音偏低，冷靜溫和，語速從容，咬字清楚。',
            'text': '你來了。今天先看上肢，骨頭、肌肉、神經寫在一起，比較好記。錯的地方我都有幫你畫起來。謝謝你每天都來，明天我也在這裡。',
        },
        # 12/24 Roger：「台灣口音雖然捲舌音不多，但不至於到完全不捲舌」。G、H 寫了 light and soft pronunciation，量出來捲舌、平舌幾乎一樣
        #（voice_phone.py sibilant）。I、J 改寫成輕捲舌但分得出來，念捲舌、平舌字多的句子；R 是原本的聲音重念、挑分得比較清楚的
        'I': {
            'breeze': 'A 24-year-old Taiwanese woman, a graduate student, '
                      'speaking the modern Taiwanese Mandarin of educated young people in Taipei: natural and relaxed, clear consonants, zh, ch and sh pronounced with a light but audible curl of the tongue and kept distinct from z, c and s; no erhua, no Beijing accent, no rural accent. '
                      'Cool, calm and composed, a clear youthful medium-low voice, quiet and gentle, unhurried.',
            'text': '這張圖是上肢的神經，從這裡開始看。手指會痠、會麻，就先查是哪一條。次序記住了，做題的時候才不會錯。',
        },
        'J': {
            'breeze': '一位24歲的台灣女生，研究生，'
                      '說話是現在台北年輕人的台灣口音，自然不做作，咬字清楚，ㄓㄔㄕ輕輕捲舌、和ㄗㄘㄙ分得出來，沒有兒化音，不是北京腔，也沒有鄉音。'
                      '聲音年輕、清冷乾淨，中音偏低，冷靜溫和，語速從容。',
            'text': '這張圖是上肢的神經，從這裡開始看。手指會痠、會麻，就先查是哪一條。次序記住了，做題的時候才不會錯。',
        },
        'R': {'text': '這張圖是上肢的神經，從這裡開始看。手指會痠、會麻，就先查是哪一條。次序記住了，做題的時候才不會錯。'},
    },
    'yiqing': {
        'person': '24歲的醫學系女學生，田徑隊，開朗有活力。',
        'voice': '明亮的中高音，語速偏快，語調上揚，笑著說話，充滿元氣，像剛跑完步一樣有精神。',
        'text': '漂亮！這題的配速完美！學弟——！你跑去哪了啦！我一個人讀書好無聊，以後不准偷跑！',
        # 12/23：A、B 的 24 個只有 1 個念錯率 6% 以下（「配速」「學弟——」），音高中位數多在 400 Hz 以上，像小孩。改成成年女性的中音、換一段念得順的
        'C': {
            'voice': '成年女性的中音，音色明亮有朝氣，笑著說話，語速稍快，語氣自然像在跟朋友聊天，音高不要太高，不要像小孩子。',
            'text': '答對了！這題很快耶，我就說你可以的嘛。這幾天沒看到你，我一個人讀書好無聊喔。謝謝你陪我，明天也要來，說好了喔！',
        },
        # 12/23：C 有 324–387 Hz，Breeze 照著念會更高（到 475 Hz），醫學句念成胡言亂語；最低的 C_s6 錯最少，再壓低
        'D': {
            'voice': '成年女性自然的中音，聲音稍微偏低、清爽俐落，像田徑隊學姊在跟學弟聊天，語速稍快，咬字清楚，有精神但不尖、不撒嬌。',
            'text': '答對了！這題很快耶，我就說你可以的嘛。這幾天沒看到你，我一個人讀書好無聊喔。謝謝你陪我，明天也要來，說好了喔！',
        },
        # 12/23：D 壓低了還是念糊。A–D 的 48 個參考音檔咬字都不夠清楚（念錯率最低 4%，其他三位都有 0–2% 的），
        # 換掉「女學生、開朗有活力」，改強調咬字
        'E': {
            'person': '25歲的女性。',
            'voice': '爽朗的中音，帶著笑意，語氣親切直率，咬字非常清楚，每個字都念完整，語速適中。',
            'text': '答對了！你看，你明明就會嘛。今天的狀態很好，我們再多寫一回合。謝謝你等我練完跑，明天也要一起讀書喔！',
        },
        'F': {
            'person': '27歲的女教練。',
            'voice': '聲音健康有力，爽朗大方，說話帶著笑意，咬字俐落清晰，語速適中，語氣像在鼓勵隊員。',
            'text': '答對了！你看，你明明就會嘛。今天的狀態很好，我們再多寫一回合。謝謝你等我練完跑，明天也要一起讀書喔！',
        },
        # 12/23 Roger 聽 E_s9：「有大舌頭，發音不標準，也不像台灣年輕人說話的口音」。同沈靜澄改用 Breeze 生成
        'G': {
            'breeze': 'A 23-year-old Taiwanese woman, a university student on the track team, speaking everyday Taiwanese Mandarin the way educated young people in Taipei talk today: natural, modern and casual, light and soft pronunciation, not a news broadcaster, and not a heavy rural accent. '
                      'Bright, friendly and energetic, a clear medium-pitched voice, smiling as she talks to a friend, clear articulation.',
            'text': '答對了！你看，你明明就會嘛。今天的狀態很好，我們再多寫一回合。謝謝你等我練完跑，明天也要一起讀書喔！',
        },
        'H': {
            'breeze': '一位23歲的台灣女生，大學田徑隊，說話是現在台北年輕人平常聊天的台灣口音，自然不做作，不是播音腔，也沒有很重的鄉音。'
                      '聲音明亮、爽朗，中音，笑著跟朋友說話，咬字清楚。',
            'text': '答對了！你看，你明明就會嘛。今天的狀態很好，我們再多寫一回合。謝謝你等我練完跑，明天也要一起讀書喔！',
        },
        # 12/24 Roger：「台灣口音雖然捲舌音不多，但不至於到完全不捲舌」。G、H 寫了 light and soft pronunciation，量出來捲舌、平舌幾乎一樣
        #（voice_phone.py sibilant）。I、J 改寫成輕捲舌但分得出來，念捲舌、平舌字多的句子；R 是原本的聲音重念、挑分得比較清楚的
        'I': {
            'breeze': 'A 23-year-old Taiwanese woman, a university student on the track team, '
                      'speaking the modern Taiwanese Mandarin of educated young people in Taipei: natural and relaxed, clear consonants, zh, ch and sh pronounced with a light but audible curl of the tongue and kept distinct from z, c and s; no erhua, no Beijing accent, no rural accent. '
                      'Bright, friendly and energetic, a clear medium-pitched voice, smiling as she talks to a friend.',
            'text': '這次真的很順耶！剛剛那十題，你只錯了三題。走，先去操場走走，順便吃早餐。等一下再從這裡開始，我們一起衝！',
        },
        'J': {
            'breeze': '一位23歲的台灣女生，大學田徑隊，'
                      '說話是現在台北年輕人的台灣口音，自然不做作，咬字清楚，ㄓㄔㄕ輕輕捲舌、和ㄗㄘㄙ分得出來，沒有兒化音，不是北京腔，也沒有鄉音。'
                      '聲音明亮、爽朗，中音，笑著跟朋友說話。',
            'text': '這次真的很順耶！剛剛那十題，你只錯了三題。走，先去操場走走，順便吃早餐。等一下再從這裡開始，我們一起衝！',
        },
        'R': {'text': '這次真的很順耶！剛剛那十題，你只錯了三題。走，先去操場走走，順便吃早餐。等一下再從這裡開始，我們一起衝！'},
    },
    'ying': {
        'person': '25歲的女研究助理，輕聲細語、溫柔，但愛得有點太重。',
        # 原本寫「語速慢，語尾稍微拖長」，念出來每秒不到 2 個字，一句台詞要 20 秒
        'voice': '偏高的輕柔女聲，帶一點氣音，語速適中，偶爾把語尾輕輕拖長、上揚，甜甜的，卻讓人有點發毛。',
        'text': '答對了呢。我就知道，你最聰明了。錯了也沒關係喔。錯的題目，我都幫你記下來了。全部、都記下來了。',
        # 12/23：A、B 念得對，但每秒只有 2 個字、聲音悶，Breeze 會連節奏一起學，念出來是糊的。改成正常音量、不要氣音
        'C': {
            'voice': '成年女性溫柔的中音，用正常音量說話，聲音清楚明亮，不要氣音、不要耳語，語速適中偏快，咬字清楚，語氣甜甜的、很平靜。',
            'text': '答對了呢，我就知道你最聰明了。錯了也沒關係喔，錯的題目我都幫你記下來了。謝謝你今天也來陪我，明天也要來喔。',
        },
        # 12/23 Roger 先選 C_s9（念 9 次都清楚），想再多幾個比較。用 Breeze 生成，同沈靜澄、夏以晴
        'G': {
            'breeze': 'A 25-year-old Taiwanese woman, a research assistant, speaking everyday Taiwanese Mandarin the way educated young people in Taipei talk today: '
                      'natural, modern and casual, light and soft pronunciation, not a news broadcaster, and not a heavy rural accent. '
                      'Sweet, gentle and very calm, a clear youthful medium-high voice at normal volume, not whispering, clear articulation.',
            'text': '答對了呢，我就知道你最聰明了。錯了也沒關係喔，錯的題目我都幫你記下來了。謝謝你今天也來陪我，明天也要來喔。',
        },
        'H': {
            'breeze': '一位25歲的台灣女生，研究助理，說話是現在台北年輕人平常聊天的台灣口音，自然不做作，不是播音腔，也沒有很重的鄉音。'
                      '聲音甜美溫柔、很平靜，中音偏高，用正常音量說話，不要氣音，咬字清楚。',
            'text': '答對了呢，我就知道你最聰明了。錯了也沒關係喔，錯的題目我都幫你記下來了。謝謝你今天也來陪我，明天也要來喔。',
        },
        # 12/24 Roger：「台灣口音雖然捲舌音不多，但不至於到完全不捲舌」。G、H 寫了 light and soft pronunciation，量出來捲舌、平舌幾乎一樣
        #（voice_phone.py sibilant）。I、J 改寫成輕捲舌但分得出來，念捲舌、平舌字多的句子；R 是原本的聲音重念、挑分得比較清楚的
        'I': {
            'breeze': 'A 25-year-old Taiwanese woman, a research assistant, '
                      'speaking the modern Taiwanese Mandarin of educated young people in Taipei: natural and relaxed, clear consonants, zh, ch and sh pronounced with a light but audible curl of the tongue and kept distinct from z, c and s; no erhua, no Beijing accent, no rural accent. '
                      'Sweet, gentle and very calm, a clear youthful medium-high voice at normal volume, not whispering.',
            'text': '這是我自己整理的，從第一章到最後一章都在這裡。有三題你上次寫錯，我用紫色的筆圈起來了。慢慢做就好，我會在這裡等你。',
        },
        'J': {
            'breeze': '一位25歲的台灣女生，研究助理，'
                      '說話是現在台北年輕人的台灣口音，自然不做作，咬字清楚，ㄓㄔㄕ輕輕捲舌、和ㄗㄘㄙ分得出來，沒有兒化音，不是北京腔，也沒有鄉音。'
                      '聲音甜美溫柔、很平靜，中音偏高，用正常音量說話，不要氣音。',
            'text': '這是我自己整理的，從第一章到最後一章都在這裡。有三題你上次寫錯，我用紫色的筆圈起來了。慢慢做就好，我會在這裡等你。',
        },
        'R': {'text': '這是我自己整理的，從第一章到最後一章都在這裡。有三題你上次寫錯，我用紫色的筆圈起來了。慢慢做就好，我會在這裡等你。'},
    },
    'zhixun': {
        'person': '27歲的女臨床藥師，溫柔包容、成熟的大姊姊，喜歡逗學弟。',
        'voice': '溫暖的中低音，音色柔和成熟，語速慢，帶著笑意，有點慵懶，像在哄人。',
        'text': '好棒好棒，小學弟今天的吸收率很好呢。好久不見了呢。藥要按時吃，書也要按時讀喔。姊姊有點寂寞了。',
    },
    'fei': {
        'person': '28歲的女住院醫師，嘴硬心軟、好勝的傲嬌。',
        'voice': '清亮的中高音，語速偏快，咬字俐落，語氣有點不耐煩、帶刺，說到在意的地方會突然結巴、變小聲。',
        'text': '哼，算你還有點腦袋。不是在誇你喔！你、你這幾天跑去哪了？我才沒有在等你！只是考古題印好了沒人拿而已！',
    },
}


def instructs(v):
    out = {
        'A': f"{v['person']}台灣口音。{v['voice']}",
        'B': f"{v['person']}{TAIWAN}{v['voice']}",
    }
    for k in ('C', 'D', 'E', 'F'):
        if k in v:
            out[k] = f"{v[k].get('person', v['person'])}{TAIWAN}{v[k]['voice']}"
    return out


def text_of(cid, ref):
    """候選（例如 B_s3）念的句子：描述 C 以後的有自己的句子"""
    v = VOICES[cid]
    return v.get(ref[0], v)['text']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*', default=list(VOICES))
    ap.add_argument('--only', help='只用這段描述（A、B，有的角色還有 C 到 F）')
    ap.add_argument('--seeds', default=f'{SEEDS[0]}-{SEEDS[-1]}', help='例如 7-18')
    args = ap.parse_args()
    first, last = map(int, args.seeds.split('-'))

    # 只在 .venv-tts-fast 有；voice_check.py 只讀上面的 VOICES
    import soundfile as sf
    import torch
    from faster_qwen3_tts import FasterQwen3TTS

    model = FasterQwen3TTS.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign', local_files_only=True)
    for cid in args.ids:
        v = VOICES[cid]
        (OUT / cid).mkdir(parents=True, exist_ok=True)
        for name, instruct in instructs(v).items():
            if args.only and name != args.only:
                continue
            (OUT / cid / f'{name}.txt').write_text(instruct, encoding='utf-8')
            for seed in range(first, last + 1):
                path = OUT / cid / f'{name}_s{seed}.wav'
                if path.exists():
                    continue
                torch.manual_seed(seed)
                wavs, sr = model.generate_voice_design(text=text_of(cid, name).translate(SAY), instruct=instruct, language='Chinese')
                sf.write(path, wavs[0], sr)
                print(f'{path.relative_to(OUT)} {len(wavs[0]) / sr:.1f} 秒', flush=True)


if __name__ == '__main__':
    main()
