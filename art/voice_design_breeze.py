# 用 Breeze TTS 2 的 Voice Design（只給文字描述、不給參考音檔）生成參考聲音
#
# 12/23 Roger 聽 Qwen3-TTS 生成的（voice_design.py）：沈靜澄「太像大陸腔，聲音太老」、夏以晴「有大舌頭，發音不標準，也不像台灣年輕人說話的口音」。
# Qwen 的底子是大陸口音，描述改不掉；Breeze 聽得懂 Taiwanese Mandarin（11/13 語氣指示加台灣腔時 Roger 說「太重了，鄉音很濃」），
# 所以描述寫「現在台北年輕人平常講話」，並註明不要太重。
#
# 在 WSL 執行：~/code/breeze-tts/.venv/bin/python art/voice_design_breeze.py jingcheng yiqing [--seeds 1-4] [--only G]
# 輸出和 voice_design.py 同一個地方（art/bakeoff/voice/<角色>/<描述>_s<seed>.wav），之後照樣用 voice_check.py、voice_ref_pick.py。
# 授權：Breeze 的輸出不能拿去改進其他語音模型；這裡只當它自己的參考音檔。
import argparse
import sys
from pathlib import Path

ART = Path(__file__).resolve().parent
sys.path.insert(0, str(ART))

from voice_design import OUT, VOICES, text_of  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='+')
    ap.add_argument('--only', help='只用這幾段描述，例如 GH')
    ap.add_argument('--seeds', default='1-4')
    ap.add_argument('--cfg-scale', type=float, default=4.0)  # 官方範例
    args = ap.parse_args()
    first, last = map(int, args.seeds.split('-'))

    import soundfile as sf
    from voice_line import Speaker
    speaker = Speaker()
    for cid in args.ids:
        for name, v in VOICES[cid].items():
            if not isinstance(v, dict) or 'breeze' not in v or (args.only and name not in args.only):
                continue
            todo = [k for k in range(first, last + 1) if not (OUT / cid / f'{name}_s{k}.wav').exists()]
            while todo:  # 一次生成 8 個（12/24 以前是一次一個）
                ks, todo = todo[:8], todo[8:]
                request = {'id': f'{cid}-{name}', 'text': text_of(cid, name), 'speaker': 'S0', 'instruction': v['breeze']}
                ys, cut = speaker.say([request] * len(ks), ks[0], args.cfg_scale, 25)
                for k, y, c in zip(ks, ys, cut):
                    if not c:
                        sf.write(OUT / cid / f'{name}_s{k}.wav', y, 24000, subtype='PCM_16')
                print(f"{cid} {name} {ks[0]}–{ks[-1]}：{'/'.join(f'{len(y) / 24000:.1f}' for y in ys)} 秒", flush=True)


if __name__ == '__main__':
    main()
