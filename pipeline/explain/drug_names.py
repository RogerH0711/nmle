"""藥名只留英文：阿德福韋（Adefovir）→ adefovir。export_web.py 匯出詳解時使用。

中文音譯大多查不到出處，同一種藥常有兩三種譯法，國考也多半直接寫英文（docs/design.md「專有名詞以英文為準」）。
對照表是 drug_names.json：
- drugs：英文藥名 → 詳解裡出現過的中文譯名
- classes：英文類別名 → 中文音譯（他汀 → statin）。意譯的類別（雙胍、碳青黴烯）不在表裡，維持中文
- keep：考題在兩題以上用過，或一般人都認得的中文名，一律保留（青黴素、阿斯匹靈、嗎啡）
- paired_only：中文指的不只一種東西，後面附了英文才換
那一題的題目或選項自己用的中文名也保留，詳解和題目才對得起來。
同一個中文對到兩種藥時，以括號裡的英文為準；沒附英文的，用同一題前面換過的，再來才是表裡先出現的。
"""
import json
import re
from pathlib import Path

TABLE = Path(__file__).with_name("drug_names.json")
HAN = "一-鿿"
# 換好的藥名先用這兩個字元包起來，免得換過的又被換一次
OPEN, CLOSE = "\ue000", "\ue001"
# 藥名和括號之間可以夾的字：西妥昔單株抗體（cetuximab）、他汀類藥物（statins）
TAIL = re.compile("類|抗體|單株|藥|鈉|鹽|注射|製劑|口服|吸入")


def one_of(names):
    return "|".join(map(re.escape, sorted(names, key=len, reverse=True)))


class DrugNames:
    def __init__(self, table, normalize=lambda name: name):
        """normalize：詳解會先統一用語，對照表的中文名也要做同樣的事才對得上。"""
        def names(part):
            return {z for name in part for z in (name, normalize(name))}

        self.keep = names(table["keep"])
        self.paired_only = names(table["paired_only"])
        self.shown = {en.lower(): en for en in table["drugs"]}  # 括號裡的英文（小寫）→ 顯示的寫法
        for en in table["classes"]:
            for form in (en, en + "s"):
                for tail in ("", " diuretic", " diuretics", " antibiotic", " antibiotics"):
                    self.shown[form.lower() + tail] = en
        self.default = {}
        for part in ("classes", "drugs"):
            for en, zhs in table[part].items():
                for z in names(zhs):
                    self.default.setdefault(z, en)
        zh, en = one_of(set(self.default) | self.keep), one_of(self.shown)
        word = rf"(?<![A-Za-z0-9\-])(?:{en})(?![A-Za-z0-9\-])"
        self.zh_en = re.compile(
            rf"({zh})([{HAN}]{{0,6}}?)\s*[（(]\s*({en})(?:\s*[,，/]\s*([A-Za-z0-9/\- ]{{2,10}}))?\s*[)）]", re.I)
        self.en_zh = re.compile(rf"({word})\s*[（(]\s*({zh})\s*[)）]", re.I)
        self.zh = re.compile(f"{OPEN}[^{CLOSE}]*{CLOSE}|{zh}")
        self.again = re.compile(rf"({word})((?: ?[{HAN}]{{1,6}})?)\s*[（(]\s*({en})\s*[)）]", re.I)
        self.english = re.compile(word, re.I)

    def convert(self, text, question=""):
        """question：那一題的題目和選項，裡面用到的中文藥名不換。"""
        def kept(z):
            return z in self.keep or z in question

        used = {}  # 這一題裡，這個中文名附的是哪個英文

        def zh_en(m):
            z, tail, en, short = m.groups()
            if kept(z) or (tail and not TAIL.match(tail)):
                return m[0]
            name = self.shown[en.lower()]
            used.setdefault(z, name)
            return f"{OPEN}{name}{CLOSE}{tail}" + (f"（{short}）" if short else "")

        def en_zh(m):
            return m[0] if kept(m[2]) else f"{OPEN}{self.shown[m[1].lower()]}{CLOSE}"

        def zh(m):
            z = m[0]
            if z[0] == OPEN or kept(z) or (z in self.paired_only and z not in used):
                return z
            return f"{OPEN}{used.get(z) or self.default[z]}{CLOSE}"

        def again(m):
            """thiazide 類利尿劑（thiazide diuretics）：括號裡是同一個名稱，拿掉"""
            return m[1] + m[2] if self.shown[m[1].lower()] == self.shown[m[3].lower()] else m[0]

        text = self.zh.sub(zh, self.en_zh.sub(en_zh, self.zh_en.sub(zh_en, text)))
        text = re.sub(rf"(?<=[A-Za-z0-9]){OPEN}", " ", text)
        text = re.sub(rf"{CLOSE}(?=[A-Za-z0-9])", " ", text).replace(OPEN, "").replace(CLOSE, "")
        return self.again.sub(again, text)

    def space(self, text):
        """英文藥名和前後的中文隔一個空格，標點後面不用空。"""
        name = self.english.pattern
        text = re.sub(rf"(?<=[，。；：、（]) +(?={name})", "", text, flags=re.I)
        text = re.sub(rf"(?<=[{HAN}])(?={name})", " ", text, flags=re.I)
        return re.sub(rf"({name})(?=[{HAN}])", r"\1 ", text, flags=re.I)


def load(normalize=lambda name: name):
    return DrugNames(json.loads(TABLE.read_text(encoding="utf-8")), normalize)
