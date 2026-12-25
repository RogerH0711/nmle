"""漫畫版「怎麼玩」的字型：從 jf open 粉圓裁出用得到的字，做成 web/src/fonts/comic.woff2。

    pip install fonttools brotli
    python art/comic_font.py <jf-openhuninn-2.1.ttf 的路徑>

原字型：https://github.com/justfont/open-huninn-font（justfont，SIL OFL 1.1）。
OFL 規定改過的字型不能沿用保留名稱（open huninn、huninn），所以裁好後把字型改名；著作權和授權條款留在字型的 name table，
全文放在 web/src/fonts/comic-LICENSE.txt。

用到的字：comicText.ts 的字串、學姊的名字（data/characters.json）、學科簡稱（subjectNames.ts）、好感度階段（affection.ts），
加上英數和標點。清單另存成 comic-chars.txt，web/src/comicText.test.ts 用它檢查有沒有漏字。
"""
import json
import re
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "web" / "src"
OUT = SRC / "fonts"
NAME = "NMLE Comic"

ASCII = "".join(chr(c) for c in range(0x20, 0x7F))
MARKS = "，。！？、：；「」『』（）…—–～・✓✕♥"


def strings(path: Path) -> str:
    """TypeScript 檔裡的字串內容（去掉註解）"""
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S)
    return "".join(a or b for a, b in re.findall(r"'([^']*)'|`([^`]*)`", code))


def wanted() -> str:
    stage = re.search(r"STAGE_NAMES = \[([^\]]*)\]", (SRC / "affection.ts").read_text(encoding="utf-8")).group(1)
    names = "".join(c["name"] for c in json.loads((ROOT / "data" / "characters.json").read_text(encoding="utf-8"))["characters"])
    text = strings(SRC / "comicText.ts") + strings(SRC / "subjectNames.ts") + names + stage + ASCII + MARKS
    return "".join(sorted(set(text) - {"\n"}))


def main() -> None:
    font = TTFont(sys.argv[1])
    chars = wanted()
    missing = [c for c in chars if ord(c) not in font.getBestCmap()]
    if missing:
        print("原字型沒有這些字，會用系統字型顯示：", " ".join(missing))
    options = subset.Options()
    options.flavor = "woff2"
    options.name_IDs = ["*"]  # 留著著作權、授權條款
    options.layout_features = ["kern", "palt", "liga"]
    options.notdef_outline = True
    s = subset.Subsetter(options)
    s.populate(text=chars)
    s.subset(font)
    # 1 字型家族、3 識別碼、4 全名、6 PostScript 名、16 排版用的家族名、21 WWS 家族名、25 變體前綴
    for record in list(font["name"].names):
        if record.nameID in (1, 4, 16, 21):
            record.string = NAME
        elif record.nameID in (3, 6, 25):
            record.string = NAME.replace(" ", "")
    OUT.mkdir(exist_ok=True)
    font.flavor = "woff2"
    font.save(OUT / "comic.woff2")
    (OUT / "comic-chars.txt").write_text("".join(c for c in chars if c not in missing) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(chars) - len(missing)} 個字，{(OUT / 'comic.woff2').stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
