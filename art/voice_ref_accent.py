# 篩參考聲音的口音：捲舌輕但要有、聲調照台灣讀音、像不像原本 Roger 說可以的聲音（12/24）
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_ref_accent.py <角色> <候選開頭，例如 IJ> [--like G_s3] [--seeds 17-40]
# 讀 art/bakeoff/voice/<角色>/<候選>.wav，結果依推薦順序印出來，並寫進 accent.json（voice_ref_pick.py 之外的第二道篩選）
#
# 這裡是參考音檔本身的捲舌程度，Breeze 照著念台詞會再淡一點（12/24 量 21 個：平均剩七成，也有掉到兩成的），
# 所以挑出來的還要用 voice_line.py --accent 念幾次，再用 voice_line_pick.py compare 看照著念的程度
import argparse
import json
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

ART = Path(__file__).resolve().parent
sys.path.insert(0, str(ART))
from voice_design import OUT, text_of  # noqa: E402
from voice_export import misread, syllables  # noqa: E402
from voice_line_pick import expected  # noqa: E402
from voice_phone import CURL_BASE, Checker, curl_index, sibilant  # noqa: E402
from voice_ref_pick import dullness, pitch  # noqa: E402
from voice_tw import accept  # noqa: E402

CONTRAST = 0.7   # 捲舌程度（voice_phone.py 的 curl_index：1 和顏緋、溫芷薰一樣，0 完全不捲舌）
CURL = 4.6       # 捲舌的重心（kHz）低於這個是大陸腔的重捲舌


class Timbre:
    """音色像不像（微軟 WavLM 的語者辨識模型，MIT）。1 是同一個人"""

    def __init__(self, device):
        from transformers import AutoFeatureExtractor, WavLMForXVector
        self.fe = AutoFeatureExtractor.from_pretrained('microsoft/wavlm-base-plus-sv')
        self.model = WavLMForXVector.from_pretrained('microsoft/wavlm-base-plus-sv').eval().to(device)
        self.device = device

    def __call__(self, wav):
        import torch
        y, sr = sf.read(wav, dtype='float32')
        y = librosa.resample(y if y.ndim == 1 else y.mean(1), orig_sr=sr, target_sr=16000)
        with torch.inference_mode():
            x = {k: v.to(self.device) for k, v in self.fe(y, sampling_rate=16000, return_tensors='pt').items()}
            return torch.nn.functional.normalize(self.model(**x).embeddings[0], dim=0).cpu().numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('character')
    ap.add_argument('names')
    ap.add_argument('--like', help='和這個參考聲音比音色')
    ap.add_argument('--seeds', default='1-999')
    args = ap.parse_args()
    cid = args.character
    from voice_check import check, load_asr
    first, last = map(int, args.seeds.split('-'))
    wavs = [w for w in sorted((OUT / cid).glob('*_s*.wav')) if w.stem[0] in args.names and first <= int(w.stem.split('_s')[1]) <= last]
    path = OUT / 'accent.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    heard = {w.stem: h for w, _, _, _, h in check(load_asr(), [(w, text_of(cid, w.stem)) for w in wavs])}
    c = Checker()
    timbre = Timbre(c.device)
    like = timbre(OUT / cid / f'{args.like}.wav') if args.like else None
    rows = []
    for w in wavs:
        text = text_of(cid, w.stem)
        y, sr = sf.read(w, dtype='float32')
        r = c.check((y, sr), expected(text))
        up, flat = sibilant(y, sr, r['syl'])
        plain = text.replace('痠', '酸')  # 模型不會念「痠」，對照組念的是「酸」
        curl = curl_index(y, sr, r['syl'], plain) if plain in CURL_BASE else None
        bad = [f"{s['char']}{s['heard']}" for s, (ok, _) in zip(r['syl'], accept(expected(text))) if sum(s['tone'][k - 1] for k in ok) < 0.4]
        hz, spread = pitch(y, sr)
        row = {'ref': w.stem, 'up': curl[1] if curl else float(np.median(up)), 'curl': curl[0] if curl else None, 'bad': bad, 'hz': hz, 'spread': spread,
               'dull': dullness(y, sr), 'rate': len(syllables(text)) / (len(y) / sr), 'misread': misread(text, heard[w.stem]), 'heard': heard[w.stem],
               'like': float(timbre(w) @ like) if like is not None else None}
        row['ok'] = (row['curl'] or 0) >= CONTRAST and row['up'] >= CURL and row['misread'] <= 0.08
        rows.append(row)
        data[f'{cid}/{w.stem}'] = row
    rows.sort(key=lambda r: (not r['ok'], len(r['bad']) + 20 * r['misread'] + 0.15 * max(0, r['spread'] - 7)))
    for r in rows:
        print(f"{'*' if r['ok'] else ' '} {r['ref']:6} 捲舌 {format(r['curl'], '.2f') if r['curl'] is not None else '－'}（{r['up']:.1f} kHz） 念錯 {r['misread']:.0%} 調錯 {len(r['bad'])} {''.join(r['bad'])[:14]:14} {r['hz']:.0f} Hz 起伏 {r['spread']:.1f} "
              f"{r['rate']:.1f} 字/秒 高頻 {r['dull']:.0f}" + (f" 像 {r['like']:.2f}" if r['like'] is not None else '') + f"  {r['heard'][:60]}")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
