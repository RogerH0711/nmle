# 台灣讀音：台詞每個字該念什麼音、第幾聲（給 voice_phone.py 檢查錄音用，12/24）
#
# pypinyin 是大陸讀音。先轉簡體讓它查得到詞（還沒、覺得、留著），再換成台灣讀音。
# 讀音不同的字是拿五位的全部台詞去比 CC-CEDICT 標的「Taiwan pr.」，再刪掉年輕人不會那樣念的（酵素念ㄒㄧㄠˋ、便秘念ㄅㄧˋ、步驟念ㄗㄡˋ）。
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_tw.py    # 列出每句的注音，看多音字有沒有標錯
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HAN = re.compile(r'[㐀-鿿]')

# 這些字在台灣一律念這個（大陸念法在後面）
CHAR = {
    '息': 'xi2',    # 休息、消息、訊息：大陸 xī
    '期': 'qi2',    # 週期、半衰期、長期：qī
    '究': 'jiu4',   # 研究：jiū（11/14 Roger）
    '微': 'wei2',   # 微免、顯微鏡、微生物：wēi
    '識': 'shi4',   # 認識、識別證：shí
    '質': 'zhi2',   # 蛋白質、細胞質：zhì
    '惜': 'xi2',    # 可惜、珍惜：xī
    '突': 'tu2',    # 突然、突觸：tū
    '擊': 'ji2',    # 擊掌：jī
    '髮': 'fa3',    # 頭髮：fà
    '危': 'wei2',   # 危險：wēi
    '績': 'ji1',    # 成績：jì
    '蟯': 'rao2',   # 蟯蟲：náo
    '雌': 'ci1',    # 雌性：cí
    '菌': 'jun4',   # 細菌、菌落：jūn（11/19 Roger）
    '剖': 'pou3',   # 解剖：pōu
    '胺': 'an1',    # 乙醯胺酚：àn
    '夾': 'jia2',   # 夾了兩頁：jiā
    '咽': 'yan1',   # 咽弓、咽喉：pypinyin 標 yàn（吞咽才是四聲）
    '姊': 'jie3',   # pypinyin 標 zǐ
    '差': 'cha1',   # 差不多、變差、差點：chà（12/31；出差另外列在 WORD）
    '得': 'de5', '都': 'dou1',
    '唷': 'yo5', '喔': 'o5', '欸': 'ei5', '耶': 'ye5', '齁': 'hou5', '嘛': 'ma5', '啦': 'la5', '呀': 'ya5', '啊': 'a5', '呢': 'ne5', '吧': 'ba5', '嗎': 'ma5',
    '嗯': 'en5', '哼': 'heng1', '哎': 'ai1', '咦': 'yi2',
}
# 整個詞的讀音。後半大陸念輕聲、台灣念本調的放這裡（11/18 Roger：「東西的西台灣會說一聲，不會說輕聲」）
WORD = {
    '時候': 'shi2 hou4', '關係': 'guan1 xi4', '東西': 'dong1 xi1', '回來': 'hui2 lai2', '起來': 'qi3 lai2', '下來': 'xia4 lai2', '過來': 'guo4 lai2',
    '出來': 'chu1 lai2', '上來': 'shang4 lai2', '進來': 'jin4 lai2', '回去': 'hui2 qu4', '過去': 'guo4 qu4', '出去': 'chu1 qu4', '下去': 'xia4 qu4',
    '進去': 'jin4 qu4', '厲害': 'li4 hai4', '清楚': 'qing1 chu3', '還是': 'hai2 shi4', '不是': 'bu2 shi4', '那是': 'na4 shi4', '要是': 'yao4 shi4',
    '喜歡': 'xi3 huan1', '剛剛': 'gang1 gang1', '別人': 'bie2 ren2', '路上': 'lu4 shang4', '晚上': 'wan3 shang4', '早上': 'zao3 shang4', '身上': 'shen1 shang4',
    '當上': 'dang1 shang4', '地方': 'di4 fang1', '休息': 'xiu1 xi2', '葡萄': 'pu2 tao2', '認識': 'ren4 shi4', '名字': 'ming2 zi4', '漂亮': 'piao4 liang4',
    '眼睛': 'yan3 jing1', '多少': 'duo1 shao3', '部分': 'bu4 fen4', '精神': 'jing1 shen2', '頭髮': 'tou2 fa3', '衣服': 'yi1 fu2', '點心': 'dian3 xin1',
    '告訴': 'gao4 su4', '聰明': 'cong1 ming2', '照顧': 'zhao4 gu4', '客氣': 'ke4 qi4', '心裡': 'xin1 li3', '眼裡': 'yan3 li3', '那裡': 'na4 li3',
    '這裡': 'zhe4 li3', '哪裡': 'na3 li3', '位置': 'wei4 zhi4', '抽屜': 'chou1 ti4', '骨頭': 'gu2 tou2', '左邊': 'zuo3 bian1', '右邊': 'you4 bian1',
    '那邊': 'na4 bian1', '旁邊': 'pang2 bian1', '後面': 'hou4 mian4', '前面': 'qian2 mian4', '外面': 'wai4 mian4', '裡面': 'li3 mian4', '地下': 'di4 xia4',
    '記住': 'ji4 zhu4', '知道': 'zhi1 dao4', '坐下': 'zuo4 xia4', '看不清': 'kan4 bu4 qing1', '一階': 'yi4 jie1', '姊姊': 'jie3 jie5', '學姊': 'xue2 jie3',
    '好好': 'hao3 hao3', '這種': 'zhe4 zhong3', '很長': 'hen3 chang2', '長距離': 'chang2 ju4 li2', '長裙': 'chang2 qun2', '最長': 'zui4 chang2', '記得': 'ji4 de2', '覺得': 'jue2 de2',
    '第一': 'di4 yi1', '唯一': 'wei2 yi1', '十一': 'shi2 yi1', '一百': 'yi4 bai3', '長大': 'zhang3 da4', '生長': 'sheng1 zhang3', '長出': 'zhang3 chu1',
    '照片': 'zhao4 pian4',  # pypinyin 標一聲；12/31 沈靜澄那句就是因此挑到念一聲的
    '切成': 'qie1 cheng2', '切開': 'qie1 kai1', '切片': 'qie1 pian4',  # 切東西的切念一聲（pypinyin 標四聲），親切、一切才是四聲
    '出差': 'chu1 chai1', '一場': 'yi4 chang3',  # 最後一場、下一場比賽：大陸 cháng
    '曲線': 'qu3 xian4',  # 字典是一聲，12/25 Roger：念三聲
    '橈神經': 'rao2 shen2 jing1', '乾咳': 'gan1 ke2', '乾酪': 'gan1 lao4', '乾淨': 'gan1 jing4',
    # 教人的教念一聲，助教、請教、指教的教念四聲（後面三個要放在「教的、教你」之後，「助教的」才不會被改掉）
    '教得': 'jiao1 de5', '教的': 'jiao1 de5', '教你': 'jiao1 ni3', '教我': 'jiao1 wo3', '教過': 'jiao1 guo4', '教給': 'jiao1 gei3',
    '助教': 'zhu4 jiao4', '請教': 'qing3 jiao4', '指教': 'zhi3 jiao4',
}
# 可以念本調、也可以念輕聲的詞尾（年輕人兩種都有人念），念輕聲只扣一點分，不當成念錯
SOFT = {'時候', '關係', '厲害', '清楚', '喜歡', '剛剛', '別人', '路上', '晚上', '早上', '身上', '地方', '休息', '葡萄', '認識', '名字', '漂亮', '眼睛',
        '多少', '部分', '精神', '頭髮', '衣服', '點心', '告訴', '聰明', '照顧', '客氣', '知道', '回來', '起來', '下來', '過來', '出來', '骨頭'}
# 詞尾一定要念本調的，念輕聲當成念錯（Roger 特別說過）
FULL = {'東西'}
# 另外也可以的聲調：血（ㄒㄧㄝˇ、ㄒㄩㄝˋ 都有人念）、什麼的什（講快了常念低、念輕）
EITHER = {'血': {3, 4}, '什': {3, 5}}


@lru_cache(None)
def _t2s():
    from opencc import OpenCC
    return OpenCC('t2s')


def _base(run):
    """一串連續的國字 → 注音（不含變調）"""
    from pypinyin import Style, lazy_pinyin
    s = _t2s().convert(run).replace('著', '着')  # 看著、等著（OpenCC 不轉「著」）
    if len(s) != len(run):
        s = run
    out = lazy_pinyin(s, style=Style.TONE3, neutral_tone_with_five=True, errors=lambda x: ['?'] * len(x))
    assert len(out) == len(run), (run, out)
    out = [p if re.search(r'[1-5]$', p) else p + '5' for p in out]
    for i, c in enumerate(run):
        if c in CHAR:
            out[i] = CHAR[c]
    for w, py in WORD.items():
        for m in re.finditer(re.escape(w), run):
            out[m.start():m.end()] = py.split()
    return out


def _sandhi(run, py):
    """一、不的變調。連續三聲不在這裡改（前一個字念二聲或三聲都算對，見 accept）"""
    out = list(py)
    for i, c in enumerate(run):
        nxt = py[i + 1][-1] if i + 1 < len(run) else ''
        if c == '不' and py[i].startswith('bu') and nxt == '4':
            out[i] = 'bu2'
        elif c == '一' and nxt and not any(run[max(0, i - 1):i + 2].startswith(w) or run[i - 1:i + 1] == w for w in ('第一', '唯一', '十一', '專一', '之一')):
            out[i] = 'yi2' if nxt == '4' or run[i + 1] == '個' else 'yi4'
    return out


def reading(text):
    """每個國字一個注音，例如 ['zheng4', 'que4', ...]；標點、英文、數字略過"""
    out = []
    for m in re.finditer(r'[㐀-鿿]+', text):
        out += _sandhi(m.group(), _base(m.group()))
    return out


def accept(text):
    """每個國字 (可以接受的聲調, 特別要看的原因)。原因：'台' 大陸和台灣聲調不同；'輕' 台灣多念本調的詞尾；'' 一般"""
    han = ''.join(HAN.findall(text))
    py = reading(text)
    why = ['台' if c in CHAR and c not in '姊哼哎咦都' and CHAR[c][-1] != '5' else '' for c in han]
    ok = [{int(p[-1])} for p in py]
    pos = [m.start() for m in HAN.finditer(text)]
    index = {p: i for i, p in enumerate(pos)}
    for w in SOFT:
        for m in re.finditer(w, text):
            i = index[m.start() + 1]
            ok[i].add(5)
            why[i] = why[i] or '輕'
    for w in FULL:
        for m in re.finditer(w, text):
            why[index[m.start() + 1]] = '台'
    for i, c in enumerate(han):
        ok[i] |= EITHER.get(c, set())
    for i, p in enumerate(py):
        near = i + 1 < len(py) and pos[i + 1] == pos[i] + 1
        if p[-1] == '3' and near and py[i + 1][-1] == '3':
            ok[i].add(2)
        if p[-1] == '5':  # 本來就輕聲的：語尾助詞拉長音、「的」「了」念什麼調都不管
            ok[i] = {1, 2, 3, 4, 5}
    return list(zip(ok, why))


def all_lines(cid):
    """一位角色所有會配音的台詞 {id: 原文}"""
    out = {}
    for f in (ROOT / 'data' / 'lines' / f'{cid}.json', ROOT / 'data' / 'stories' / f'{cid}.json'):
        stack = [json.loads(f.read_text(encoding='utf-8'))]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if str(x.get('id', '')).startswith(cid) and 'text' in x and '-msg' not in x['id'] and x.get('speaker', cid) == cid:
                    out[x['id']] = x['text']
                stack += x.values()
            elif isinstance(x, list):
                stack += x
    return dict(sorted(out.items()))


if __name__ == '__main__':
    for cid in ('jingcheng', 'yiqing', 'ying', 'zhixun', 'fei'):
        for key, text in all_lines(cid).items():
            it = iter(reading(text))
            print(key, ''.join(c + next(it) + ' ' if HAN.match(c) else c for c in text))
