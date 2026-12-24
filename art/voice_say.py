# 念法：送進 Breeze TTS 2 的文字怎麼改寫（畫面上的台詞不變）。英文縮寫逐字母念、數字照台灣醫學生的念法（12/23 試念溫芷薰的 12 句，12/24 修正）。
# voice_breeze2.py 的 --say 會用到；顏緋的在 voice_breeze2.py 的 LINE_SAY（已定案，不搬）
#
# 依序替換，長的放前面（「CD8」要在「C」之前）。沒列的英文藥名原樣送進去，試念後念錯的再補
import re

READ = [
    ('（acetaminophen）', ' acetaminophen '), ('（bradykinin）', ''),
    ('N-acetylcysteine', 'N acetylcysteine'),
    ('aquaporin-2', 'aquaporin two'),
    ('Na⁺/K⁺-ATPase', '鈉鉀 A T P ase'),
    ('HMG-CoA', 'H M G Co A'),
    ('FADH₂', 'F A D H two'), ('NADH', 'N A D H'), ('GTP', 'G T P'),
    ('2,3-BPG', '二三 B P G'), ('CO₂', 'C O two'), ('pH', 'P H'),
    ('葡萄糖-1-磷酸', '葡萄糖一磷酸'), ('葡萄糖-6-磷酸', '葡萄糖六磷酸'),
    ('CXCR4', 'C X C R four'), ('CCR5', 'C C R five'), ('gp120', 'G P one twenty'),
    ('CD8', 'C D eight'), ('CD4', 'C D four'), ('MHC', 'M H C'), ('HIV', 'H I V'),
    ('IgM', 'I g M'), ('IgG', 'I g G'), ('C3b', 'C three b'), ('C5a', 'C five a'),
    ('C5 到 T1', 'C five 到 T one'),
    ('乾咳', '干咳'),  # 「乾」念成大陸音 qián（同顏緋的乾酪）
    ('Xa 因子', 'ten A 因子'), ('CYP', 'C Y P'), ('ACE ', 'A C E '),
    ('β1', 'beta one'), ('β', 'beta'),
    ('100%', '百分之百'), ('第 25 天', '第二十五天'), ('第 28 天', '第二十八天'),
    ('3 個', '三個'), ('1 個', '一個'),
]


def read_aloud(text):
    for a, b in READ:
        text = text.replace(a, b)
    # 「產生 3 個」換成「產生 三個」會留下空格，念的時候多停一下
    return re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])', '', text)


if __name__ == '__main__':  # 列出改寫後還有數字或特殊符號的台詞，確認沒有漏
    import json
    from pathlib import Path
    data = Path(__file__).parent.parent / 'data'
    for cid in ('jingcheng', 'yiqing', 'ying', 'zhixun'):
        texts = re.findall(r'"id": "([^"]+)".*?"text": "([^"]+)"', (data / 'lines' / f'{cid}.json').read_text(encoding='utf-8'), re.S)
        texts += re.findall(r'"id": "([^"]+)".*?"text": "([^"]+)"', (data / 'stories' / f'{cid}.json').read_text(encoding='utf-8'), re.S)
        for i, t in texts:
            s = read_aloud(t)
            if '-msg' not in i and s != t or re.search(r'[0-9₀-₉⁺%/]', s):
                print('漏' if re.search(r'[0-9₀-₉⁺%/]', s) else '  ', i, s)
