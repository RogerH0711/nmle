# voice_line.py 每句念了好幾次：檢查發音、挑最好的一次、停頓不夠的補長（12/24）
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py <角色> <設定，例如 line-A_s3> [台詞 key ...]
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py compare <角色> <參考聲音,...>    # 挑參考聲音時比較
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_line_pick.py choose <角色> <設定>    # 只重挑，不載入模型（Roger 選完、評分改了）
# 輸出在同一個資料夾：check.json（每次的檢查結果，檔案沒變就沿用）、pick.json（每句選了哪次、為什麼）、final/<key>.wav（補過停頓）
#
# 每次念的扣分（越低越好）：
# - 念錯字：語音辨識（voice_check.py 的 Breeze-ASR-25）和原文比台灣讀音，不一樣的地方再用 voice_phone.py 只聽聲音判斷一次（辨識會照上下文猜字），
#   真的念錯的每個音節 1.5 分（比多停一下嚴重：芷薰念成「子薰」的不能贏過名字前面多停一下的）
# - 聲調：voice_phone.py 量的。台灣和大陸讀音不同的字（voice_tw.py 的 CHAR，如「菌」「期」「擊」）念錯扣 2 分，一般的字最多 1 分，
#   詞尾念成大陸的輕聲扣 0.5 分
# - 字念糊了：韻母或聲母聽起來是別的音（「拜託」的託念成 te），每個字最多 1.5 分。台灣人平常就會這樣念的（CASUAL、LOOSE）不算
# - 開頭被切掉：一開檔就是很大聲的母音，第一個字的聲母沒錄到（「草帽」變成「ㄠ帽」），扣 1.5 分
# - 停頓：該停沒停（停一點點、又還有尾音的也算）、詞中間多停（兩個詞之間稍微停一下是自然的換氣，超過 0.5 秒才算）
# - 捲舌、平舌分不清楚
# - 句子之間的音高、語速落差大（最多 0.5 分，都念對時才分得出高下）
# - 英文念得比中文慢很多（最多 0.8 分）
# Roger 在挑選頁選的（voice_picks.json）優先
import difflib
import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

ART = Path(__file__).resolve().parent
sys.path.insert(0, str(ART))
from voice_breeze2 import TAG_COUGH  # noqa: E402
from voice_export import BREEZY, PICKS_FILE, chinese_numbers, syllables  # noqa: E402
from voice_hush import HOP, hush, levels, segments, steady  # noqa: E402
from voice_phone import CURL_BASE, HAN, Checker, curl_index, sibilant, split_syllable, units  # noqa: E402
from voice_say import READ, read_aloud  # noqa: E402
from voice_tw import CHAR, _t2s, accept, reading  # noqa: E402

# 標點至少停幾秒，不夠的補到這麼長（11/12 Roger：「逗號、句號的停頓不夠」；數字沿用他聽過的 seg 版）；太長的縮到 LONG
END, DOTS, COMMA, LONG = 0.38, 0.58, 0.10, 1.10
JOINED = 0.05  # 停不到這麼久就是直接連過去，中間沒有安靜的地方可以補
QUIET = 40     # 停頓裡最安靜的地方要比說話小這麼多 dB，才算真的停下來
SPLIT, BREATH = 0.2, 0.5  # 沒有標點的地方停超過幾秒算多停：詞中間、兩個詞之間
SLOW = 1.2     # 英文每個音節超過中文每個字的這麼多倍就算太慢
DULL = 6       # 比這個人平常暗這麼多 dB 以上開始扣分（同樣念對時改用亮的那次）
MOST = 12      # 辨識和原文差超過這麼多處就不逐一比了，一定是念壞
OFF, OFF_CASUAL, OFF_HEAD, BLUR = 5, 8.5, 9, 8  # 比該念的音像多少（對數）才算念糊：韻母、CASUAL 的韻母（量到的都在 9 以下，念成 te 的「拜託」是 9–12）、聲母；超過 BLUR 就不算全對
ONSET, VOICED = 10, 0.25  # 開檔第一個 10 毫秒只比說話小不到 10 dB、高頻又不到兩成五：已經在念母音了
VERSION = 7    # examine() 的算法改了就加一：舊的結果只重算發音，不用重跑語音辨識


# 台灣人平常講話就會這樣念，不算念糊：韻母 → 聽起來的。12/25 量過 Roger 覺得可以的錄音（顏緋已上線的、溫芷薰、沈靜澄、葉縈）裡常有的
CASUAL = {'ong': 'eng', 'uo': 'e ou', 've': 'ie', 'u': 'ou', 'ui': 'ei', 'uan': 'an', 'uang': 'ang', 'ou': 'e', 'uai': 'ai', 'iao': 'ia', 'un': 'en',
          'in': 'ing', 'ing': 'in', 'en': 'eng', 'eng': 'en'}
# 語氣詞、常和後面的字連在一起念的字（「這樣」「不要」「那」念 nei、「可愛」），還有注音本來就有兩種的（「梗塞」、台灣也念 ㄏㄢˋ 的「和」），都不算
LOOSE = set('這那哪不了的呢啦喔耶欸囉嗯哎唉齁哦啊吧嘛呀喂可塞著和')
BOTH = {'酵': 'j x'}  # 兩種念法都可以的聲母（ㄐㄧㄠˋ、ㄒㄧㄠˋ）；其他的要抓（12/31 溫芷薰的「酵素」有一次像「尿素」）


def expected(raw):
    """檢查發音用的文字：英文、數字展開成念的樣子，國字照原文（不換同音字），清喉嚨當成雜音"""
    return read_aloud(TAG_COUGH.sub(' X，', raw), sound=False)


# 辨識會把念出來的英文寫成符號或數字（beta→β、ten A→10A），比對前寫成一樣的
SAME = [('beta', 'β'), ('alpha', 'α'), ('alfa', 'α'), ('t[ae]n ?a', 'xa'), ('10 ?a', 'xa'), ('one twenty', '120'), ('100%', '百分之百'), ('100', '一百'),
        ('one', '1'), ('two', '2'), ('three', '3'), ('four', '4'), ('five', '5'), ('eight', '8'), (r'na\+/k\+', '鈉鉀')]


def sound(w):
    """英文字大致的讀音，只用來比兩個拼法像不像：母音不分，同音的子音寫成一樣"""
    w = re.sub('[^a-z]', '', w)
    for a, b in [('ph', 'f'), ('ck', 'k'), ('qu', 'kw'), ('x', 'ks'), ('c(?=[eiy])', 's'), ('c', 'k'), ('z', 's'), ('[aeiouy]+', 'a'), (r'(.)\1', r'\1')]:
        w = re.sub(a, b, w)
    return w


def spelled(raw, heard):
    """辨識寫藥名時拼法常差一點（apixaban→epixaban、rivaroxaban→river rock saban）：讀音八成以上一樣就換回原文的拼法"""
    for w in re.findall('[a-z]{5,}', raw):
        toks = list(re.finditer('[a-z]+', heard))
        best = (0, 0, 0)
        for i, a in enumerate(toks):
            for b in toks[i:i + 4]:
                span = heard[a.start():b.end()]
                if not re.fullmatch('[a-z -]+', span):
                    break
                best = max(best, (difflib.SequenceMatcher(None, sound(w), sound(span), False).ratio(), a.start(), b.end()))
        if best[0] >= 0.8:
            heard = f'{heard[:best[1]]} {w} {heard[best[2]:]}'
    return heard


def same(t):
    t = re.sub('2[,、 ]?3(?=[ -]*b ?p ?g)', '二三', unicodedata.normalize('NFKC', t).lower())
    for a, b in SAME:
        t = re.sub(rf'(?<![a-z0-9]){a}(?![a-z])', b, t)
    return re.sub('[耶誒ㄟ]', '欸', t)  # 句尾的「欸」辨識都寫成「耶」


def base(py):
    """比對用的音節，不含聲調。ㄣㄥ、ㄧㄣㄧㄥ 台灣人常不分，ㄓㄔㄕ 念輕了辨識會寫成 ㄗㄘㄙ，都當成一樣（捲舌另外量）"""
    return re.sub('(?<=[ei])ng$', 'n', re.sub('^([zcs])h', r'\1', py[:-1]))


def letters(text):
    """文字 → [(字, 注音)]，英文、數字的注音就是那個字元。兩個三聲相連，前一個當成二聲（「筆組」辨識成同音的「鼻祖」不算錯）"""
    text = chinese_numbers(text)
    pys = iter(reading(text))
    return third([(c, next(pys) if HAN.match(c) else c) for c in text if c.isalnum()])


def third(pairs):
    py = [p for _, p in pairs]
    return [(c, p[:-1] + '2' if len(p) > 1 and p[-1] == '3' == n[-1:] and len(n) > 1 else p) for (c, p), n in zip(pairs, [*py[1:], ''])]


@lru_cache(None)
def readings(c):
    """一個字所有的讀音。辨識只是拿同音的字來寫（「酚」寫成「安分」的「分」），不能照它在那句話裡的讀音算"""
    from pypinyin import Style, pinyin
    return {p if p[-1:].isdigit() else p + '5' for p in pinyin(c, style=Style.TONE3, heteronym=True, neutral_tone_with_five=True)[0]} if HAN.match(c) else set()


@lru_cache(4096)
def diffs(raw, heard):
    """(原文幾個音節, 哪裡不一樣 [(種類, units() 的序號, 該念的字, 該念, 聽到, 聽成的字)])。種類：換、少、多。國字用台灣讀音比；
    原文裡不念的（清喉嚨、括號裡的 bradykinin）不算，英文、數字的寫法不同也不算。英文、數字的序號是 None"""
    text = expected(raw)
    at, a = [], []
    for n, (kind, s, py) in enumerate(units(text)):
        new = [(s, 'ei5' if s in '耶誒' else py)] if kind == 'syl' else letters(same(s).replace(' ', '')) if kind == 'any' else []
        at += [n if kind == 'syl' else None] * len(new)
        a += new
    a, b = third(a), letters(spelled(same(text), same(heard)))

    def cost(x, y):
        (c, p), (h, q) = x, y
        if c == h or p == q or p in readings(h):
            return 0
        if min(len(p), len(q)) < 2 or base(p) != base(q):
            return 1
        return 0 if p[-1] == q[-1] or '5' in p[-1] + q[-1] else 0.6
    d = np.zeros((len(a) + 1, len(b) + 1))
    d[:, 0], d[0] = np.arange(len(a) + 1), np.arange(len(b) + 1)
    for i, x in enumerate(a, 1):
        for j, y in enumerate(b, 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + cost(x, y))
    out, i, j = [], len(a), len(b)
    while i or j:
        if i and j and abs(d[i, j] - d[i - 1, j - 1] - cost(a[i - 1], b[j - 1])) < 1e-6:
            i, j = i - 1, j - 1
            if cost(a[i], b[j]):
                out.append(('換', at[i], *a[i], b[j][1], b[j][0]))
        elif i and abs(d[i, j] - d[i - 1, j] - 1) < 1e-6:
            i -= 1
            out.append(('少', at[i], *a[i], '', ''))
        else:
            j -= 1
            out.append(('多', at[i - 1] if i else -1, '', '', b[j][1], b[j][0]))
    return len(a), tuple(out[::-1])


def swap(us, op):
    """把原文換成辨識聽到的樣子（voice_phone.py 的 check() 拿來比哪個像）"""
    kind, n, _, _, py, _ = op
    return us[:n] + us[n + 1:] if kind == '少' else us[:n] + [('syl', '', py)] + us[n + 1:] if kind == '換' else us[:n + 1] + [('syl', '', py)] + us[n + 1:]


@lru_cache(None)
def blind(raw):
    """不判聲調的字（units() 的序號）：緊接著英文的字，對齊時會把後面的字母一起算進來（「輔酶 A」的「酶」25/28 次被當成一聲，量音高其實是二聲）；
    英文後面、沒有聲母的字也一樣（「ACE 抑制劑」的「抑」）"""
    text = expected(raw)
    us = units(text)
    at = [n for n, u in enumerate(us) if u[0] == 'syl']
    return {n for n, (_, why) in zip(at, accept(text)) if why != '台' and (
        n + 1 < len(us) and us[n + 1][0] == 'any' or n and us[n - 1][0] == 'any' and not split_syllable(us[n][2])[0])}


def real(op, t, raw):
    """辨識聽到的和原文不一樣，是不是真的念錯。辨識會照上下文猜（「值完大夜班」聽成「吃完」、句首的「嗯」不寫），所以讓只聽聲音的 Charsiu 再判斷一次：
    聲母韻母比較像原文、聲調也對，就當成辨識聽錯"""
    kind, n, char, py, got, _ = op
    if kind == '少' and char == '嘶':  # 痛的時候倒吸一口氣，只有氣音沒有聲調，辨識不會寫（夏以晴 24 個錄音的句尾都有 0.15–0.4 秒的嘶聲）
        return False
    if n is None or t is None or 'lead' not in t or got and not re.search('[1-5]$', got):
        return True
    if kind != '多' and any(b[4] == n for b in t['bad']):  # 聲調不對
        return True
    if kind == '換' and base(py) == base(got):  # 只有聲調不同：我們自己判過聲調的不管辨識怎麼寫；沒判的（英文旁邊）就看它（「補體 C3b」聽成「不提」）
        return n in blind(raw)
    return t['lead'].get(f'{kind}{n}{got}', -1) <= 0


def mistakes(raw, t):
    """真的念錯的地方，連在一起的合併：[('識別', '師父'), ('', '了')]"""
    out, last = [], None
    for op in diffs(raw, t['heard'])[1]:
        if not real(op, t, raw):
            continue
        if out and op[1] is not None and last is not None and op[1] - last in (0, 1):
            out[-1] = (out[-1][0] + op[2], out[-1][1] + op[5])
        else:
            out.append((op[2], op[5]))
        last = op[1]
    return out


def wrong(raw, heard, t=None):
    """念錯率。t 是 check.json 的檢查結果，有的話扣掉辨識自己聽錯的"""
    n, ops = diffs(raw, heard)
    return sum(real(op, t, raw) for op in ops) / max(n, 1)


# jieba 的詞庫沒有的詞
WORDS = ['神經叢', '臂神經叢', '頸神經', '橈神經', '尺神經', '瘧原蟲', '綠膿桿菌', '大腸桿菌', '黴菌', '芷薰', '擊掌', '乾咳', '輔酶', '受體', '半衰期', '微免', '緞帶',
         '看圖題', '識別證', '小學弟', '小學妹']


@lru_cache(None)
def _cut():
    import logging
    import warnings
    warnings.filterwarnings('ignore', category=SyntaxWarning)
    import jieba
    jieba.setLogLevel(logging.ERROR)
    for w in WORDS:
        jieba.add_word(_t2s().convert(w))
    return lambda t: jieba.cut(t, HMM=False)


@lru_cache(None)
def inside(text):
    """台詞裡哪些字和下一個字在同一個詞裡（units() 的序號）。先轉簡體，詞庫是簡體的"""
    simple = _t2s().convert(text)
    if len(simple) != len(text):
        simple = text
    word, at = set(), 0
    for w in _cut()(simple):
        word |= set(range(at, at + len(w) - 1))
        at += len(w)
    han = [i for i, c in enumerate(text) if HAN.match(c)]
    syl = [n for n, u in enumerate(units(text)) if u[0] == 'syl']
    return {n for n, i in zip(syl, han, strict=True) if i in word}


def need(mark, last):
    return 0 if last else DOTS if '…' in mark else END if re.search('[。！？]', mark) else COMMA


def sentences(y, sr, r):
    """照句號、「……」分段，每段 [音高中位數（半音，200 Hz 是 0）, 每秒幾個字]。看句子之間接得順不順（分段生成的最差差 7.5 個半音、2.7 倍語速）"""
    import librosa
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    f = librosa.yin(y16, fmin=110, fmax=500, sr=16000, frame_length=1024, hop_length=160)
    parts, cur = [], []
    ends = {g['after'] for g in r['gap'] if need(g['mark'], False) >= END}
    for s in r['syl']:
        cur.append(s)
        if s['n'] in ends or s is r['syl'][-1]:
            hz = np.concatenate([f[int(x['a'] * 100) + 2:max(int(x['b'] * 100) - 1, int(x['a'] * 100) + 3)] for x in cur])
            parts.append([round(float(np.median(12 * np.log2(hz / 200))), 1) if len(hz) else 0.0,
                          round(len(cur) / max(cur[-1]['b'] - cur[0]['a'], 0.1), 1)])
            cur = []
    return parts


def jumps(parts):
    """相鄰兩段最大的 (音高差, 語速差幾倍)"""
    pairs = list(zip(parts, parts[1:]))
    return (max((abs(a[0] - b[0]) for a, b in pairs), default=0.0), max((max(a[1], b[1]) / max(min(a[1], b[1]), 0.1) for a, b in pairs), default=1.0))


def talking(y, sr):
    """說話的音量：每 20 毫秒的均方根，取第 90 百分位"""
    n = 2 * int(0.01 * sr)
    return float(np.percentile([np.sqrt((y[i:i + n] ** 2).mean()) for i in range(0, len(y) - n, n)], 90))


def rest(y, sr, g, talk):
    """一段停頓裡最安靜的地方：(位置, 前後 20 毫秒的底噪, 比說話小幾 dB)。停頓短到沒得量就是 None"""
    n = int(0.01 * sr)
    a, b = int(g['at'] * sr), min(int((g['at'] + g['secs']) * sr), len(y))
    if b - a < 4 * n:
        return None
    rms = [np.sqrt((y[i:i + n] ** 2).mean()) for i in range(a, b - n, n)]
    mid = a + (int(np.argmin(np.convolve(rms, np.ones(3) / 3, 'same')[1:-1])) + 1) * n + n // 2 if len(rms) > 4 else (a + b) // 2
    bed = y[max(mid - 2 * n, a):min(mid + 2 * n, b)]
    return mid, bed, round(20 * float(np.log10(max(talk, 1e-7) / max(np.sqrt((bed ** 2).mean()), 1e-7))), 1)


def blurred(us, r):
    """韻母或聲母聽起來是別的音的字：[[字, 該念的, 聽起來的, 差多少, units() 的序號]]。要不要扣分由 mumbled() 決定。緊接著英文的字對齊不準，不看"""
    out = []
    for s in r['syl']:
        n = s['n']
        if s['b'] - s['a'] < 0.06 or any(0 <= m < len(us) and us[m][0] == 'any' for m in (n - 1, n + 1)):
            continue
        if s.get('fin', ('', '', 0))[2] > OFF:
            out.append([s['char'], *s['fin'], n])
        elif s.get('head', ('', '', 0))[2] > OFF_HEAD:
            out.append([s['char'], *s['head'], n])
    return out


def mumbled(t):
    """念糊的字。台灣人平常就會那樣念的（CASUAL、LOOSE）不算"""
    return [o for o in t.get('off', []) if o[0] not in LOOSE and o[2] not in BOTH.get(o[0], '').split() and (o[3] > OFF_CASUAL or o[2] not in CASUAL.get(o[1], '').split())]


def spoken_syllables(text):
    """英文念幾個音節。字母一個一個念的算一個（W 三個）"""
    n = 0
    for w in text.split():
        if re.fullmatch('[A-Za-z]', w):
            n += 3 if w in 'Ww' else 1
        else:
            n += max(1, len(re.findall('[aeiouy]+', re.sub('(?<=[^aeiouy])e$', '', w.lower()))))
    return n


def english(r):
    """每段英文 [文字, 幾秒, 每個音節是中文每個字的幾倍, 第幾秒開始]。12/25 Roger：葉縈「英文講得太慢」（1.4–1.5 倍，溫芷薰、夏以晴大約 1–1.1 倍）"""
    han = [s['b'] - s['a'] for s in r['syl']]
    each = np.mean(han) if han else 0.25
    return [[w, round(b - a, 2), round((b - a) / spoken_syllables(w) / each, 2), round(a, 2)] for w, a, b in r['any'] if b > a]


def examine(checker, wav, raw, heard):
    text = expected(raw)
    y, sr = sf.read(wav, dtype='float32')
    ops = [op for op in diffs(raw, heard)[1] if op[1] is not None]
    ops = [op for op in ops if op[0] == '少' or re.search('[a-z][1-5]$', op[4])][:MOST]
    r = checker.check((y, sr), text, [swap(units(text), op) for op in ops])
    bad = []
    tone = 0.0
    skip = blind(raw)
    for s, (ok, why) in zip(r['syl'], accept(text)):
        if s['n'] in skip:
            continue
        p = sum(s['tone'][k - 1] for k in ok)
        if p < 0.5:
            tone += (2 if why == '台' else 1) * (1 - 2 * p)
            bad.append([s['char'], s['heard'], round(p, 2), why, s['n']])
        elif why == '輕' and s['tone'][4] > 0.5:
            tone += 0.5
            bad.append([s['char'], 5, round(s['tone'][4], 2), '輕', s['n']])
    marks = [{'mark': g['mark'], 'at': round(g['at'], 3), 'secs': round(g['secs'], 3), 'need': need(g['mark'], i == len(r['gap']) - 1)}
             for i, g in enumerate(r['gap']) if g['after'] >= 0]
    talk = talking(y, sr)
    for g in marks:  # 停頓裡最安靜的地方比說話小幾 dB
        g['low'] = (rest(y, sr, g, talk) or (0, 0, 0))[2]
    # 沒有標點卻停下來：前一個字結束到下一個字開始太久。兩個詞之間的短停（換氣）另外記在 breath
    where, word = [g['at'] for g in marks], inside(text)
    stops = [(a['char'] + b['char'], b['a'] - a['b'], SPLIT if a['n'] in word else BREATH) for a, b in zip(r['syl'], r['syl'][1:])
             if b['n'] == a['n'] + 1 and b['a'] - a['b'] > SPLIT and not any(a['b'] - 0.05 <= w <= b['a'] for w in where)]
    up, flat = sibilant(y, sr, r['syl'])
    return {'secs': round(len(y) / sr, 2), 'tone': round(tone, 2), 'bad': bad, 'gaps': marks,
            'lead': {f'{k}{n}{got}': round(v, 1) for (k, n, _, _, got, _), v in zip(ops, r['lead'])},
            'extra': [c for c, d, most in stops if d > most], 'breath': [c for c, d, most in stops if d <= most],
            'english': english(r), 'off': blurred(units(text), r),
            'up': [round(v, 2) for v in up], 'flat': [round(v, 2) for v in flat], 'parts': sentences(y, sr, r),
            **({'curl': [round(v, 2) for v in curl_index(y, sr, r['syl'], raw) or []]} if raw in CURL_BASE else {})}


@lru_cache(None)
def opening(raw):
    """第一個字，有聲母才算；沒有聲母、英文或數字開頭是空字串"""
    first = next((u for u in units(expected(raw)) if u[0] != 'punct'), ('any',))
    return first[1] if first[0] == 'syl' and split_syllable(first[2])[0] else ''


def clipped(wav, raw):
    """開頭被切掉的字，沒有就是空字串。模型偶爾一開檔就是很大聲的母音，第一個字的聲母沒錄到。沒有聲母的字（哎、一）、英文開頭不算。
    辨識常常直接漏掉句首的「正確。」「對。」，所以不能只看有沒有聽到（12/25：五個人 4,140 個錄音裡有 99 個是這樣）"""
    first = opening(raw)
    if not first:
        return ''
    sr = sf.info(wav).samplerate
    n = int(0.01 * sr)
    y, _ = sf.read(wav, frames=n, dtype='float32')
    power = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
    if power[np.fft.rfftfreq(len(y), 1 / sr) > 3000].sum() > VOICED * power.sum():
        return ''  # 擦音、塞擦音的噪音還在
    loud = talking(sf.read(wav, dtype='float32')[0], sr)
    return first if 20 * np.log10((np.sqrt((y ** 2).mean()) + 1e-7) / loud) > -ONSET else ''


def brightness(folder, names):
    """{錄音: 6–11 kHz 比 0.5–4 kHz 小幾 dB}，記在 bright.json。12/25 Roger 說「最近很忙喔？」後面有雜音，那一次整句像隔著東西講話，比她平常暗 16 dB"""
    path = folder / 'bright.json'
    memo = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    fresh = [(n, round((folder / f'{n}.wav').stat().st_mtime, 1)) for n in names]
    fresh = [(n, mt) for n, mt in fresh if memo.get(n, [0])[0] != mt]
    for n, mt in fresh:
        y, sr = sf.read(folder / f'{n}.wav', dtype='float32')
        power = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        f = np.fft.rfftfreq(len(y), 1 / sr)
        memo[n] = [mt, round(10 * float(np.log10((power[(f > 6000) & (f < 11000)].sum() + 1e-9) / (power[(f > 500) & (f < 4000)].sum() + 1e-9))), 1)]
    if fresh:
        path.write_text(json.dumps(memo), encoding='utf-8')
    return {n: v for n, (_, v) in memo.items()}


def skipped(g):
    """句號、「……」沒有停下來：直接連過去，或只停一點點、最安靜的地方還有尾音（set_pauses() 不會接長）。舊的結果沒有量 low，只看長短"""
    return g['need'] >= END and (g['secs'] < JOINED or g['secs'] < g['need'] / 2 and g.get('low', QUIET) < QUIET)


def score(raw, t):
    blur = max(0.0, 1.5 - (np.median(t['flat']) - np.median(t['up']))) * 0.4 if len(t['up']) >= 3 and len(t['flat']) >= 3 else 0.0
    lost = 1.5 * t['misread'] * diffs(raw, t['heard'])[0]
    # 12/24 Roger：「句跟句之間的連接有很大的落差」。整句一次念完也會有（平均 1.9 半音、1.4 倍語速），所以優先挑接得順的那次
    pitch, rate = jumps(t['parts'])
    rough = min(0.5, 0.08 * max(0.0, pitch - 1) + 0.3 * max(0.0, rate - 1.2))
    # 英文念得比中文慢很多（舊的結果沒有量，不扣）
    slow = min(0.8, 2 * max([e[2] - SLOW for e in t.get('english', [])] + [0.0]))
    vague = sum(min(1.5, 0.15 * o[3]) for o in mumbled(t))
    dull = min(1.2, 0.1 * max(0.0, t.get('dull', 0) - DULL))
    return round(float(lost + slow + vague + dull + t['tone'] + 1.5 * sum(map(skipped, t['gaps'])) + 1.5 * bool(t.get('cut')) + len(t['extra']) + 0.3 * len(t.get('breath', [])) + min(blur, 1.0) + rough), 2)


def set_pauses(y, sr, gaps):
    """停頓補到 need 秒：在那段停頓最安靜的地方，用前後 20 毫秒的底噪接長。太長的從安靜處剪掉。
    最安靜的地方還有尾音就不補：把尾音重複接半秒，聽起來是嗡嗡的雜音（12/25 Roger 聽顏緋收禮台詞：
    「禮物跟下一句話之間偶爾會出現雜音」，89 個候選有 8 個是這樣）"""
    out, last = [], 0
    n = int(0.01 * sr)
    talk = talking(y, sr)
    hop, db = int(HOP * sr), levels(y, sr)
    for g in gaps:
        a, b = int(g['at'] * sr), min(int((g['at'] + g['secs']) * sr), len(y))
        quiet = rest(y, sr, g, talk)
        if not g['need'] or g['secs'] < JOINED or quiet is None:
            continue
        mid, bed, low = quiet
        want = g['keep'] if 'keep' in g else min(max(g['secs'], g['need']), LONG)
        diff = int((want - g['secs']) * sr)
        if abs(diff) < n:
            continue
        fade = np.linspace(0, 1, n // 2, dtype=np.float32)
        if diff > 0:
            if low < QUIET:
                continue
            at, half = mid // hop, len(bed) // hop // 2
            even = steady(db[max(at - half, 0):at + half])
            tile = np.concatenate([bed, bed[::-1]] * (diff // (2 * len(bed)) + 2))[:diff + n] if even else np.zeros(diff + n, np.float32)
            left = y[last:mid].copy()
            k = len(fade)
            tile[:k] = tile[:k] * fade + left[-k:] * (1 - fade)
            out += [left[:-k], tile[:diff + k]]
            last = mid
        else:
            cut = min(-diff, b - a - 4 * n)
            s = max(a + 2 * n, min(mid - cut // 2, b - 2 * n - cut))
            k = len(fade)
            left = y[last:s].copy()
            left[-k:] = left[-k:] * (1 - fade) + y[s + cut - k:s + cut] * fade
            out.append(left)
            last = s + cut
    return np.concatenate([*out, y[last:]])


def only_quiet(y, sr, at, secs, wav=''):
    """trim.json 要剪的那段只能是安靜的，裡面有說話的聲音就停下來。
    12/31 Roger：「乙醯輔酶A的A不見了」：安靜的只有 0.23 秒，寫成 0.45 秒，後面的「A」整個被剪掉"""
    n = int(0.02 * sr)
    level = np.array([np.sqrt(np.mean(y[i:i + n] ** 2)) for i in range(0, len(y) - n, n)])
    db = 20 * np.log10(level / np.percentile(level, 95) + 1e-9)
    inside = db[round((at + 0.04) / 0.02):round((at + secs - 0.04) / 0.02)]  # 頭尾可以碰到前後的字
    if (inside > -18).sum() >= 2:
        raise ValueError(f'{wav}：{at} 秒起的 {secs} 秒裡有說話的聲音，不能剪（trim.json）')


def finish(wav, t):
    """錄音 → 成品：停頓、句首、句尾裡不是說話的聲音改成安靜（voice_hush.py），再把停頓補到夠長。回傳 (聲音, 取樣率)
    <設定>/trim.json：{<key>_t<第幾次>: [[開始, 停幾秒, 留幾秒]]}，沒有標點卻停下來的地方剪短
    （12/26 Roger：「乙醯輔酶跟 A 的空格太長」）"""
    y, sr = sf.read(wav, dtype='float32')
    trim = Path(wav).parent / 'trim.json'
    cuts = json.loads(trim.read_text(encoding='utf-8')).get(Path(wav).stem, []) if trim.exists() else []
    for a, n, _ in cuts:
        only_quiet(y, sr, a, n, wav)
    gaps = t['gaps'] + [{'at': a, 'secs': n, 'need': keep, 'keep': keep} for a, n, keep in cuts]
    return set_pauses(hush(y, sr, t)[0], sr, sorted(gaps, key=lambda g: g['at'])), sr


def pending(cid, cfg, keys=()):
    """(每句的原文, check.json 現有的結果, 還沒檢查的 [(音檔, 原文, 修改時間)])"""
    folder = BREEZY / cid / cfg
    sent = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))
    path = folder / 'check.json'
    old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    todo = []
    for w in sorted(folder.glob('*_t*.wav')):
        key = w.stem.rsplit('_t', 1)[0]
        if key in sent and (not keys or key in keys):
            mt = round(w.stat().st_mtime, 1)
            if old.get(w.stem, {}).get('mtime') != mt or old[w.stem].get('v') != VERSION:
                todo.append((w, sent[key]['raw'], mt))
    return sent, old, todo


def listen(jobs):
    """先把還沒辨識的都辨識完，聽到的字存進 check.json，再放掉辨識模型。
    辨識和量發音的模型不要同時開著：12/25 Roger 在用電腦做別的事，主記憶體要留給他。jobs：[(角色, 設定, 台詞 key)]"""
    import gc
    asr = None
    for cid, cfg, keys in jobs:
        _, old, todo = pending(cid, cfg, keys)
        fresh = [(w, raw, mt) for w, raw, mt in todo if old.get(w.stem, {}).get('mtime') != mt]
        if not fresh:
            continue
        import torch
        from voice_check import check, load_asr
        asr = asr or load_asr()
        for r, (w, _, mt) in zip(check(asr, [(w, raw) for w, raw, _ in fresh]), fresh):
            old[w.stem] = {'heard': r[4], 'mtime': mt}
        (BREEZY / cid / cfg / 'check.json').write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding='utf-8')
    if asr:
        del asr
        gc.collect()
        torch.cuda.empty_cache()


def run(cid, cfg, keys=(), checker=None):
    listen([(cid, cfg, keys)])
    folder = BREEZY / cid / cfg
    sent, old, todo = pending(cid, cfg, keys)
    if todo:
        checker = checker or Checker()
        for w, raw, mt in todo:
            h = old[w.stem]['heard']
            old[w.stem] = {**examine(checker, w, raw, h), 'heard': h, 'mtime': mt, 'v': VERSION}
            old[w.stem]['misread'] = round(wrong(raw, h, old[w.stem]), 3)
        (folder / 'check.json').write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding='utf-8')
    return choose(cid, cfg, keys)


def foreign(b):
    """聲調念成大陸音（或別的）。該念二聲、聽起來像三聲的不算：台灣的二聲在句尾常常低低的才往上，大陸讀的是一聲、四聲或輕聲"""
    return b[3] == '台' and not (b[1] == 3 and CHAR.get(b[0], '')[-1:] == '2')


def stray(wav, t):
    """念完、安靜了一陣子又冒出一聲：多念的半個音，和說話差不多大聲，hush() 會當成字留下來。
    12/31 Roger 標了沈靜澄的「嗯。」：念完安靜 1 秒，1.3 秒處又有 0.3 秒的聲音"""
    y, sr = sf.read(wav, dtype='float32')
    if not t['gaps']:
        return False
    last = t['gaps'][-1]

    def more(y):
        parts = [(a * HOP, b * HOP) for a, b in segments(levels(y, sr) > -34, 12)]
        return any(a >= last['at'] and a - q >= 0.25 and b - a >= 0.05 for (_, q), (a, b) in zip(parts, parts[1:]))

    return more(y) and more(hush(y, sr, t)[0])  # 清得掉的不算；hush() 慢，有可疑的才跑


def clean(t):
    """這次全對：字、台灣讀音都對，沒有念糊、沒有多停、開頭沒有被切掉"""
    return not t['misread'] and not t['extra'] and not t.get('cut') and not t.get('stray') and not any(map(foreign, t['bad'])) and not any(o[3] > BLUR for o in mumbled(t))


def explain(raw, t):
    """哪裡不對，寫給人看的：['「識別」聽成「師父」', '「剖」不像台灣讀音']"""
    out = [f'沒聽到「{a}」' if not b else f'多了「{b}」' if not a else f'「{a}」聽成「{b}」' for a, b in mistakes(raw, t)]
    tw = [b[0] for b in t['bad'] if foreign(b)]
    vague = [o[0] for o in mumbled(t) if o[3] > BLUR]
    return out + ([f'「{"、".join(dict.fromkeys(tw))}」不像台灣讀音'] if tw else []) + ([f'「{"、".join(dict.fromkeys(vague))}」念糊了'] if vague else []) + ([f'開頭的「{t["cut"]}」被切掉了'] if t.get('cut') else []) + (['念完又多一聲'] if t.get('stray') else []) + [f'「{e}」中間停了一下' for e in t['extra']]


def render(cid, cfg, take, key):
    """把某一次補好停頓，寫到 final/<key>_t<第幾次>.wav，回傳 (路徑, 檢查結果)"""
    folder = BREEZY / cid / cfg
    t = json.loads((folder / 'check.json').read_text(encoding='utf-8'))[f'{key}_t{take}']
    raw = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))[key]['raw']
    y, sr = finish(folder / f'{key}_t{take}.wav', t)
    (folder / 'final').mkdir(exist_ok=True)
    out = folder / 'final' / f'{key}_t{take}.wav'
    sf.write(out, y, sr, subtype='PCM_16')
    return out, {**t, 'raw': raw, 'take': int(take), 'by': 'roger', 'n': 0}


def choose(cid, cfg, keys=(), quiet=False):
    """用 check.json 的結果挑最好的一次（先挑全對的，再比扣分），寫 pick.json 和 final/（不用模型，Roger 選了或評分改了就重跑）。
    pick.json 每句多記：good 有幾次全對、n 檢查過幾次、by 誰選的（roger、prefer 或 auto）、verdict（Roger 說都不行是 false）。
    <設定>/prefer.json（{key: 第幾次}）是同樣全對的幾次裡想用哪一次，例如吃醋要慢一點；那次不是全對就不理它，Roger 選過的優先"""
    folder = BREEZY / cid / cfg
    sent, old, _ = pending(cid, cfg, keys)
    chosen = json.loads(PICKS_FILE.read_text(encoding='utf-8')).get(cid, {}).get(cfg, {}) if PICKS_FILE.exists() else {}
    prefer = json.loads((folder / 'prefer.json').read_text(encoding='utf-8')) if (folder / 'prefer.json').exists() else {}
    for k, t in old.items():  # 念錯率每次重算：wrong() 的規則改了不用重跑模型
        if k.rsplit('_t', 1)[0] in sent and 'v' in t:
            raw = sent[k.rsplit('_t', 1)[0]]['raw']
            t['misread'] = round(wrong(raw, t['heard'], t), 3)
            t['cut'] = clipped(folder / f'{k}.wav', raw)  # 只看波形，很快，不存進 check.json
            t['stray'] = stray(folder / f'{k}.wav', t)
    light = brightness(folder, [k for k, t in old.items() if 'cut' in t])
    usual = float(np.median(list(light.values()))) if light else 0.0
    for k, t in old.items():
        if 'cut' in t:
            t['dull'] = round(usual - light[k], 1)  # 比這個人平常暗幾 dB
    pick_path = folder / 'pick.json'
    picks = json.loads(pick_path.read_text(encoding='utf-8')) if pick_path.exists() else {}
    (folder / 'final').mkdir(exist_ok=True)
    for key, v in sent.items():
        takes = {int(k.rsplit('_t', 1)[1]): t for k, t in old.items() if k.rsplit('_t', 1)[0] == key and 'v' in t}
        if not takes or keys and key not in keys:
            continue
        rank = sorted(takes, key=lambda k: (not clean(takes[k]), score(v['raw'], takes[k])))  # 全對的一定排前面
        pick = chosen.get(key, {}).get('take', 0)  # 0 是沒選過，None 是 Roger 說都不行
        like = prefer.get(key)
        like = like if like in takes and clean(takes[like]) else None
        best = pick if pick in takes else like or rank[0]
        t = takes[best]
        y, sr = finish(folder / f'{key}_t{best}.wav', t)
        sf.write(folder / 'final' / f'{key}.wav', y, sr, subtype='PCM_16')
        picks[key] = {'raw': v['raw'], 'take': best, 'score': score(v['raw'], t), 'rank': rank, 'good': sum(map(clean, takes.values())), 'n': len(takes),
                      'by': 'roger' if pick in takes else 'prefer' if like else 'auto', **({'verdict': False} if pick is None else {}), **t}
        quiet or print(f"{key} 第 {best} 次 扣 {picks[key]['score']}（其他 {'/'.join(str(score(v['raw'], takes[k])) for k in rank[1:4])}）"
              f" 念錯 {t['misread']:.0%} 聲調 {' '.join(f'{c}{h}{w}' for c, h, _, w, *_ in t['bad']) or '都對'}"
              f" 停 {' '.join(g['mark'] + format(g['secs'], '.2f') for g in t['gaps'][:-1])}{' 多停 ' + ' '.join(t['extra']) if t['extra'] else ''}\n    {t['heard']}", flush=True)
    pick_path.write_text(json.dumps(picks, ensure_ascii=False, indent=1), encoding='utf-8')
    return picks


def compare(cid, refs):
    """挑參考聲音用：每個聲音平均的捲舌程度、念錯率、聲調、語速，照 voice_line.py 念好的算"""
    listen([(cid, f'line-{ref}', ()) for ref in refs])
    checker = Checker()
    print(f'{cid}：捲舌 1＝顏緋、溫芷薰的程度，0＝完全不捲舌')
    for ref in refs:
        folder = BREEZY / cid / f'line-{ref}'
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            run(cid, f'line-{ref}', checker=checker)
        sent = json.loads((folder / 'sent.json').read_text(encoding='utf-8'))
        rows = [(k.rsplit('_t', 1)[0], t) for k, t in json.loads((folder / 'check.json').read_text(encoding='utf-8')).items()]
        curl = [t['curl'][0] for _, t in rows if t.get('curl')]
        lines = [(k, t) for k, t in rows if 'accent' not in k]
        syl = lambda ts: sum(len(syllables(sent[k]['raw'])) for k, _ in ts)
        first = [p[0] for _, t in rows for p in t['parts']]
        rate = [p[1] for _, t in rows for p in t['parts']]
        bad = [c for _, t in rows for c in t['bad']]
        best = {k: min(score(sent[k]['raw'], t) for kk, t in lines if kk == k) for k in {k for k, _ in lines}}
        print(f"{ref:6} 捲舌 {np.mean(curl) if curl else float('nan'):.2f}（{'/'.join(f'{c:.1f}' for c in curl)}） 念錯 {np.mean([t['misread'] for _, t in lines]) if lines else 0:.0%}"
              f" 聲調錯 {len(bad) / max(syl(rows), 1):.0%}（台灣音 {''.join(b[0] for b in bad if b[3] == '台')[:12]}） 音高 {200 * 2 ** (np.median(first) / 12):.0f} Hz {np.median(rate):.1f} 字/秒"
              f" 句間落差 {np.mean([jumps(t['parts'])[0] for _, t in rows]):.1f} 半音 每句最好的扣 {' '.join(f'{v:.1f}' for v in best.values())}", flush=True)


if __name__ == '__main__':
    if sys.argv[1] == 'compare':  # voice_line_pick.py compare <角色> <參考聲音,參考聲音,...>
        compare(sys.argv[2], sys.argv[3].split(','))
    elif sys.argv[1] == 'choose':
        choose(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        run(sys.argv[1], sys.argv[2], sys.argv[3:])
