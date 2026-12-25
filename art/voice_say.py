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
    ('Xa 因子', 'ten A 因子'), ('CYP', 'C Y P'), ('ACE ', 'A C E '),
    ('β1', 'beta one'), ('β', 'beta'),
    ('100%', '百分之百'), ('第 25 天', '第二十五天'), ('第 28 天', '第二十八天'),
    ('3 個', '三個'), ('1 個', '一個'),
]

# 模型念錯的字換成同音、同調的字（字數不變，voice_phone.py 才對得上）
SOUND = [
    ('乾', '干'),  # 念成大陸音 qián（同顏緋的乾酪）：乾咳，12/25 加上「擦乾淨」（念成「差淺近」）
    ('唸', '念'),  # 模型不認得這個字，念成「驗」「嫩」「另」
    ('累積', '蕾積'), ('神經叢', '神經從'),  # 念成「離賊」「神經搓」。12/24 換過「壘積」，8 次都念成「水積」「睡肌」
    ('一階', '意階'), ('擊掌', '及掌'), ('芷薰', '紙薰'),  # 一階念成一屆、擊念成大陸音 jī、芷薰念成「質詢」
    ('痠', '酸'),  # 模型不認得這個字，念成「安」「挨」「壓」
    # 台灣和大陸讀音不同，模型照大陸念的字（12/25 原字和換字各念 4 次，原字幾乎每次都錯、換字幾乎都對）。
    ('菌', '郡'), ('東西', '東溪'), ('半衰期', '半衰其'), ('研究', '研就'), ('微免', '維免'), ('微生物', '維生物'),
    ('蛋白質', '蛋白直'), ('頭髮', '頭法'), ('髮飾', '法飾'), ('成績', '成機'), ('雌', '疵'), ('惜', '習'), ('休息', '休習'),
    ('解剖', '解叵'),  # 原字 40 次都念成一聲或四聲。試過掊、頗、pǒu、標注音都不行；叵（ㄆㄛˇ）8 次有 3 次念成三聲，辨識也聽成「解剖」
    ('識別證', '式別證'),  # 念成「師父證」「適配證」「吸附症」
    # 念糊、電腦聽不出原字的：週期念成「豬奇」、血中濃度念成「寒度」、黴菌「迷軍」、瘧「六位」、橈神經「朗」、緞帶「頂戴」、乙醯膽鹼「乙籤膽捐」
    ('週期', '州奇'), ('濃度', '農度'), ('黴', '梅'), ('瘧', '虐'), ('橈', '饒'), ('緞帶', '段帶'), ('醯', '西'), ('膽鹼', '膽減'),
    ('飲料', '引料'),  # 「飲」念成一聲（顏緋、夏以晴 8 次都是）
    ('醣', '糖'),  # 肝醣念成「肝炭」「乾蛋」
    ('桿', '敢'), ('膿', '農'),  # 大腸桿菌念成「改菌」、綠膿桿菌念成「綠楊寡菌」
]


# 葉縈的英文縮寫寫在一起。12/25 Roger：「英文講得太慢」——字母分開寫，她會一個一個慢慢念（一個字母是中文一個字的 1.4–1.5 倍久），
# 寫在一起大約 1.1–1.2 倍，和溫芷薰差不多。每種寫法各念 8 次比出來的：
# - CXCR 全部連起來會念錯（C7RC4），中間要留一個空格；數字不能寫阿拉伯數字，會念成中文（C3b 念成「C 三 b」）
CLOSE = [('H I V', 'HIV'), ('G P one twenty', 'GP one-twenty'), ('C D ', 'CD '), ('C C R five', 'CCR five'), ('C X C R four', 'CX CR four'),
         ('M H C', 'MHC'), ('I g G', 'IgG'), ('I g M', 'IgM')]


def closer(text):
    """英文縮寫的字母寫在一起，念快一點"""
    for a, b in CLOSE:
        text = text.replace(a, b)
    return text


def read_aloud(text, sound=True):
    """sound=False：只展開英文和數字，不換同音字（檢查發音時，注音要照原本的字）"""
    for a, b in READ + (SOUND if sound else []):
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
