# 逐字檢查發音：聲調、捲舌、標點處停多久（12/24）
#
# 語音辨識（voice_check.py）會照上下文把字補對，聽不出「擊」念成一聲、「飲」念成一聲這類大陸音（11/14、11/19 都只能靠 Roger 聽）。
# 這裡用 Charsiu 的中文音素模型（https://github.com/lingjzhu/charsiu，MIT）：每 10 毫秒輸出「現在是哪個聲母／韻母、第幾聲」，
# 把台詞的注音照順序對到聲音上，就知道每個字念第幾聲、zh/ch/sh 有沒有捲、每個標點停了幾秒。
#
# 環境：.venv-tts（transformers、torch、librosa、pypinyin）。模型第一次用會下載（1.3 GB）。
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_phone.py <角色> <設定> [台詞 id ...]    # 逐字列出，除錯用
# 其他程式用 Checker().check(wav, 念的文字) 或 check_many()
import json
import re
import sys
from pathlib import Path

import numpy as np

ART = Path(__file__).resolve().parent
sys.path.insert(0, str(ART))
from voice_tw import reading  # noqa: E402

MODEL = 'charsiu/zh_xlsr_fc_10ms'
HOP = 0.01  # 模型標稱 10 毫秒一格
HAN = re.compile(r'[㐀-鿿]')
# 念台詞時會停的標點。逗號、頓號只記錄長度，不要求
END, DOTS, COMMA = '。！？', '…', '，、；：—'
RETRO = {'zh': 'z', 'ch': 'c', 'sh': 's'}
FLAT = {v: k for k, v in RETRO.items()}
INITIALS = ['zh', 'ch', 'sh', 'b', 'p', 'm', 'f', 'd', 't', 'n', 'l', 'g', 'k', 'h', 'j', 'q', 'x', 'r', 'z', 'c', 's']
WHOLE = {'yi': 'i', 'ya': 'ia', 'yo': 'o', 'ye': 'ie', 'yao': 'iao', 'you': 'iou', 'yan': 'ian', 'yin': 'in', 'yang': 'iang', 'ying': 'ing',
         'yong': 'iong', 'yu': 'v', 'yue': 've', 'yuan': 'van', 'yun': 'vn', 'wu': 'u', 'wa': 'ua', 'wo': 'uo', 'wai': 'uai', 'wei': 'ui',
         'wan': 'uan', 'wen': 'un', 'wang': 'uang', 'weng': 'ong'}


def split_syllable(py):
    """'zhang3' → ('zh', 'ang', 3)；聲母可能是空字串。韻母用 Charsiu 的寫法（ii＝資、iii＝知、v＝ü）"""
    base, tone = py[:-1], int(py[-1])
    if base in WHOLE:
        return '', WHOLE[base], tone
    ini = next((i for i in INITIALS if base.startswith(i)), '')
    fin = base[len(ini):]
    if ini in 'jqx' and ini and fin.startswith('u'):
        fin = 'v' + fin[1:]
    fin = {'iu': 'iou'}.get(fin, fin)
    if fin == 'i':
        fin = 'iii' if ini in ('zh', 'ch', 'sh', 'r') else 'ii' if ini in ('z', 'c', 's') else 'i'
    return ini, fin, tone


def units(text):
    """台詞拆成要對齊的單位：('syl', 字, 注音)、('any', 英文或數字, None)、('punct', 標點, None)"""
    out = []
    pys = iter(reading(text))
    for m in re.finditer(r'[㐀-鿿]|[A-Za-z0-9α-ωΑ-Ω%₀-₉⁺\-]+(?:[ ]+[A-Za-z0-9α-ωΑ-Ω%₀-₉⁺\-]+)*|[^\s\w]+', text):
        s = m.group()
        if HAN.match(s):
            out.append(('syl', s, next(pys)))
        elif re.match(r'[^\s\w]', s) and not re.match(r'[%⁺]', s):
            out.append(('punct', s, None))
        else:
            out.append(('any', s, None))
    return out


class Checker:
    def __init__(self, device=None, model=MODEL):
        import torch
        from huggingface_hub import hf_hub_download
        from transformers import Wav2Vec2ForCTC
        self.torch = torch
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        vocab = json.loads(Path(hf_hub_download('charsiu/tokenizer_zh_pinyin', 'vocab.json')).read_text(encoding='utf-8'))
        self.id = vocab
        self.name = {i: p for p, i in vocab.items()}
        # Charsiu 的 Wav2Vec2ForFrameClassification 結構和 Wav2Vec2ForCTC 一樣，只有損失函數不同
        self.model = Wav2Vec2ForCTC.from_pretrained(model).eval().to(self.device)
        self.tones = {}
        for p, i in vocab.items():
            if re.fullmatch(r'[a-z]+[1-5]', p):
                self.tones.setdefault(p[:-1], {})[int(p[-1])] = i
        self.sil = vocab['[SIL]']
        self.special = [vocab['[PAD]'], vocab['[UNK]'], self.sil]

    def logprobs(self, y16):
        """16 kHz 單聲道 → (格數, 音素數) 的 log 機率"""
        torch = self.torch
        x = (y16 - y16.mean()) / (y16.std() + 1e-7)
        with torch.inference_mode():
            z = self.model(torch.from_numpy(x.astype(np.float32))[None].to(self.device)).logits[0]
            return torch.log_softmax(z.float(), -1).cpu().numpy()

    def closest(self, w, groups, own):
        """這幾格最像哪個聲母（或韻母），比該念的像多少：(該念的, 最像的, 差多少)；最像的就是該念的時候差是 0"""
        s = {k: float(np.logaddexp.reduce(w[:, ids], axis=1).mean()) for k, ids in groups.items()}
        mine = max(s[k] for k in own if k in s)
        best = max(s, key=s.get)
        return (own[0], best, round(s[best] - mine, 1)) if best not in own else (own[0], own[0], 0.0)

    def states(self, us):
        """每個單位變成 1–2 個狀態：(單位序號, 種類, 音素 id 清單)。字和字之間可以有靜音（可跳過）"""
        st = [(-1, 'sil', None)]
        for n, (kind, s, py) in enumerate(us):
            if kind == 'syl':
                ini, fin, tone = split_syllable(py)
                if ini:
                    ids = [self.id[ini]]
                    if ini in RETRO:  # 對齊時捲舌、平舌都接受，之後再分
                        ids.append(self.id[RETRO[ini]])
                    elif ini in RETRO.values():
                        ids.append(self.id[{v: k for k, v in RETRO.items()}[ini]])
                    st.append((n, 'ini', ids))
                fins = [fin] + ({'iii': ['ii'], 'ii': ['iii']}.get(fin, []))
                if fin == 'er':
                    st.append((n, 'fin', [i for f in ('er', 'e') for i in self.tones[f].values()] + [self.id['rr']]))
                else:
                    st.append((n, 'fin', [i for f in fins for i in self.tones[f].values()]))
            elif kind == 'any':
                st.append((n, 'any', None))
            else:
                continue
            st.append((n, 'sil', None))
        return st

    def align(self, lp, us):
        """Viterbi：每一格對到一個狀態。回傳 [(單位序號, 種類, 起格, 迄格)]；self.fits 是整段像不像（對數，拿同一段聲音的兩種念法來比）"""
        st = self.states(us)
        T, S = len(lp), len(st)
        em = np.empty((T, S), np.float32)
        voiced = np.delete(lp, self.special, axis=1).max(1)
        for j, (_, kind, ids) in enumerate(st):
            em[:, j] = lp[:, self.sil] if kind == 'sil' else voiced - 1.5 if kind == 'any' else np.logaddexp.reduce(lp[:, ids], axis=1)
        skip = [k == 'sil' for _, k, _ in st]
        score = np.full(S, -np.inf, np.float32)
        score[0] = em[0, 0]
        if S > 1:
            score[1] = em[0, 1]
        back = np.zeros((T, S), np.int8)
        for t in range(1, T):
            one = np.concatenate([[-np.inf], score[:-1]])
            two = np.concatenate([[-np.inf, -np.inf], score[:-2]])
            two[~np.array([j >= 2 and skip[j - 1] for j in range(S)])] = -np.inf
            c = np.stack([score, one, two])
            b = c.argmax(0)
            back[t] = b
            score = c[b, np.arange(S)] + em[t]
        j = S - 1 if score[S - 1] >= score[S - 2] else S - 2
        self.fits = float(score[j])
        path = [j]
        for t in range(T - 1, 0, -1):
            j -= int(back[t, j])
            path.append(j)
        path.reverse()
        out, a = [], 0
        for t in range(1, T + 1):
            if t == T or path[t] != path[a]:
                out.append((st[path[a]][0], st[path[a]][1], a, t))
                a = t
        return out

    def check(self, wav, text, others=()):
        """回傳 {'syl': [每個字], 'gap': [每個標點], 'lead': [每種別的念法], 'any': [每段英文 (文字, 開始, 結束)]}
        others：別的念法（units() 的格式，例如把「值」換成辨識聽到的「吃」）；lead 是照原文念比那種念法像多少，正的表示原文比較像。只看聲母韻母，不看聲調
        字：char、py（該念的注音）、a、b（秒）、tone（五個聲調的機率，1–5）、heard（最像第幾聲）、fit（聽起來像不像這個音，0 最好）、
            retro（捲舌的機率；只有 zh/ch/sh 開頭的字有）
        標點：mark、at（停頓開始的秒數）、secs（停幾秒，0 表示直接連過去）"""
        import librosa
        import soundfile as sf
        y, sr = sf.read(wav, dtype='float32') if not isinstance(wav, tuple) else wav
        if y.ndim > 1:
            y = y.mean(1)
        y16 = librosa.resample(y, orig_sr=sr, target_sr=16000) if sr != 16000 else y
        us = units(text)
        lp = self.logprobs(y16)
        hop = len(y16) / 16000 / len(lp)
        seg = self.align(lp, us)
        own = self.fits
        lead = []
        for o in others:
            self.align(lp, o)
            lead.append(own - self.fits)
        span = {}
        sils = {}
        for n, kind, a, b in seg:
            if kind == 'sil':
                sils[n] = (a, b)
            else:
                span.setdefault(n, {})[kind] = (a, b)
        syl, gap = [], []
        last = -1
        for n, (kind, s, py) in enumerate(us):
            if kind == 'punct':
                a, b = sils.get(last, (None, None))
                if a is None:
                    a = b = max([x[1] for x in span.get(last, {}).values()], default=0)
                gap.append({'mark': s, 'after': last, 'at': a * hop, 'secs': (b - a) * hop})
                continue
            last = n
            if kind != 'syl' or n not in span:
                continue
            ini, fin, tone = split_syllable(py)
            sp = span[n]
            a, b = min(x[0] for x in sp.values()), max(x[1] for x in sp.values())
            row = {'char': s, 'n': n, 'py': py, 'a': a * hop, 'b': b * hop}
            if 'fin' in sp:
                f0, f1 = sp['fin']
                m = max(1, (f1 - f0) // 5)  # 頭尾各去掉一點，避開前後字的影響
                w = lp[f0 + m:f1 - m] if f1 - f0 > 2 * m else lp[f0:f1]
                fams = ['er', 'e'] if fin == 'er' else [fin] + {'iii': ['ii'], 'ii': ['iii']}.get(fin, [])
                score = np.array([np.logaddexp.reduce([w[:, self.tones[f][k]] for f in fams], axis=0).mean() for k in range(1, 6)])
                p = np.exp(score - np.logaddexp.reduce(score))
                row['tone'] = [round(float(v), 3) for v in p]
                row['heard'] = int(p.argmax()) + 1
                row['fit'] = round(float(np.logaddexp.reduce(score) - w.max(1).mean()), 2)
                row['fin'] = self.closest(w, {f: list(t.values()) for f, t in self.tones.items()}, fams)
            if ini and 'ini' in sp:
                row['head'] = self.closest(lp[sp['ini'][0]:sp['ini'][1]], {i: [self.id[i]] for i in INITIALS}, [ini, RETRO.get(ini, ini), FLAT.get(ini, ini)])
            if ini in RETRO and 'ini' in sp:
                i0, i1 = sp['ini']
                r, z = lp[i0:i1, self.id[ini]].mean(), lp[i0:i1, self.id[RETRO[ini]]].mean()
                row['retro'] = round(float(1 / (1 + np.exp(z - r))), 3)
                row['ini'] = (i0 * hop, i1 * hop)
            elif ini and 'ini' in sp:
                row['ini'] = (sp['ini'][0] * hop, sp['ini'][1] * hop)
            syl.append(row)
        english = [(us[n][1], a * hop, b * hop) for n, kind, a, b in seg if kind == 'any']
        return {'syl': syl, 'gap': gap, 'lead': lead, 'any': english}


def sibilant(y, sr, syl):
    """捲舌（ㄓㄔㄕ）和平舌（ㄗㄘㄙ）的擦音重心，kHz，各回傳一串。模型的 retro 會看前後文猜，幾乎都說是捲舌，所以直接量聲音。
    12/24 量的（兩者的中位數相差）：Roger 覺得可以的顏緋 B_s1 +2.8、溫芷薰 A_s3 +3.1；沈靜澄 G_s3 +1.0、夏以晴 G_s2 -0.2
    （「完全不捲舌，不像年輕人說話」）。捲舌的重心低於 4.5 是大陸腔的重捲舌（Roger 說「太像大陸腔」的 B_s16 是 4.3）"""
    up, flat = [], []
    for s in syl:
        ini = split_syllable(s['py'])[0]
        if 'ini' not in s or ini not in ('zh', 'ch', 'sh', 'z', 'c', 's'):
            continue
        a, b = int(s['ini'][0] * sr), int(s['ini'][1] * sr)
        n = int(0.02 * sr)
        if b - a < 1.5 * n:
            continue
        p = np.abs(np.fft.rfft(np.stack([y[i:i + n] * np.hanning(n) for i in range(a, b - n + 1, n // 2)]))) ** 2
        f = np.fft.rfftfreq(n, 1 / sr)
        band = (f > 1500) & (f < 11000)
        loud = p[:, band].sum(1)
        p = p[loud >= np.median(loud)][:, band].mean(0)  # 摩擦最強的一半
        (up if ini[-1] == 'h' else flat).append(float((p * f[band]).sum() / p.sum()) / 1000)
    return up, flat


# 捲舌程度的對照：口音沒問題的顏緋 B_s1、溫芷薰 A_s3 念這三段，每個捲舌／平舌字的擦音重心（各 8 次的中位數，再平均）。
# 圓唇的「走、從、錯」本來就低，不同句子不能直接比，所以逐字對照。0／1 是要不要算（平舌字只算兩位都高於 6.7 的）
CURL_BASE = {
    '這張圖是上肢的神經，從這裡開始看。手指會酸、會麻，就先查是哪一條。次序記住了，做題的時候才不會錯。':
        ('這5.6 張5.0 是5.3 上5.6 肢5.5 神5.4 從7.0 這5.7 始5.4 手5.1 指5.4 酸7.5 查4.7 是5.4 次8.6 住5.0 做6.5 時5.3 才5.0 錯7.2', '11111111111111110101'),
    '這次真的很順耶！剛剛那十題，你只錯了三題。走，先去操場走走，順便吃早餐。等一下再從這裡開始，我們一起衝！':
        ('這6.0 次8.9 真6.3 順6.0 十5.9 只6.4 錯7.2 三8.5 走5.6 操6.5 場5.3 走7.6 走6.5 順5.2 吃5.7 早4.6 餐5.9 再4.8 從7.6 這5.0 始5.6 衝4.9', '1111111100110110001111'),
    '這是我自己整理的，從第一章到最後一章都在這裡。有三題你上次寫錯，我用紫色的筆圈起來了。慢慢做就好，我會在這裡等你。':
        ('這5.4 是5.3 自8.8 整5.3 從7.5 章5.4 最7.5 章5.1 在6.6 這5.5 三8.4 上5.5 次9.0 錯7.0 紫9.1 色8.3 做6.8 在5.2 這5.2', '1111111101111111001'),
}


def curl_index(y, sr, syl, text):
    """捲舌程度：1 和顏緋、溫芷薰一樣，0 是捲舌、平舌完全分不出來。只能用在 CURL_BASE 的三段文字，回傳 (指標, 捲舌重心, 平舌重心)"""
    base, keep = CURL_BASE[text]
    base = [float(re.search(r'[\d.]+$', t).group()) for t in base.split()]
    mine = [s for s in syl if split_syllable(s['py'])[0] in ('zh', 'ch', 'sh', 'z', 'c', 's')]
    got = {'up': [], 'flat': []}
    for s, b, k in zip(mine, base, keep, strict=True):
        up, flat = sibilant(y, sr, [s])
        if k == '1' and (up or flat):
            got['up' if up else 'flat'].append(((up or flat)[0], b))
    if len(got['flat']) < 3 or len(got['up']) < 5:
        return None
    (u, bu), (f, bf) = (np.median(np.array(got[k]), axis=0) for k in ('up', 'flat'))
    return float((f - u) / (bf - bu)), float(u), float(f)


def main():
    cid, cfg, *ids = sys.argv[1:]
    folder = ART / 'bakeoff' / 'voice' / 'breezy' / cid / cfg
    sent = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))
    c = Checker()
    for key, v in sent.items():
        if ids and key not in ids:
            continue
        for wav in sorted(folder.glob(f'{key}_t*.wav')):
            r = c.check(wav, v['text'])
            print(wav.stem)
            print('   ', ' '.join(f"{s['char']}{s['py'][-1]}" + ('' if s['heard'] == int(s['py'][-1]) else f"→{s['heard']}({s['tone'][s['heard'] - 1]:.2f})")
                                  + (f"捲{s['retro']:.1f}" if 'retro' in s else '') for s in r['syl']))
            print('   ', ' '.join(f"{g['mark']}{g['secs']:.2f}" for g in r['gap']))


if __name__ == '__main__':
    main()
