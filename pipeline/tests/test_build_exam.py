"""解析規則的測試，不需要原始 PDF，CI 每次都跑。需要 PDF 的比對在 test_exam_pdfs.py。

仿造的頁面照 PyMuPDF rawdict 的格式，字寬大致和考卷的字型一樣（中文等於字級，英數字一半，l 和 i 更窄）。
"""
import copy
import json
from pathlib import Path

import pytest

import build_exam as b
import list_exams

PIPELINE = Path(b.__file__).resolve().parent
QUESTIONS = b.ROOT / "data" / "questions"


# ---------- 仿造的 PDF ----------

def span(text, x, y, size=11):
    """(x, y) 是第一個字的基線起點。"""
    chars = []
    for c in text:
        width = size * (1 if ord(c) > 0x2000 else 0.22 if c in "il" else 0.5)
        chars.append({"c": c, "origin": (x, y), "bbox": (x, y - 0.8 * size, x + width, y + 0.2 * size)})
        x += width
    return {"size": size, "origin": chars[0]["origin"], "chars": chars,
            "bbox": (chars[0]["bbox"][0], y - 0.8 * size, x, y + 0.2 * size)}


def right_of(s):
    return s["bbox"][2]


class Page:
    """lines 的每一項是一行，由一個或多個 span 組成；順序就是 PDF 裡存放的順序。"""

    def __init__(self, *lines):
        self.lines = [l if isinstance(l, list) else [l] for l in lines]

    def get_text(self, kind="text"):
        if kind == "text":
            return "".join("".join(c["c"] for s in l for c in s["chars"]) + "\n" for l in self.lines)
        return {"blocks": [{"lines": [{"spans": copy.deepcopy(l), "bbox": (
            min(s["bbox"][0] for s in l), min(s["bbox"][1] for s in l),
            max(s["bbox"][2] for s in l), max(s["bbox"][3] for s in l))} for l in self.lines]}]}


def texts(*lines):
    return [text for _, text, _ in b.iter_lines([Page(*lines)])]


def text_page(*rows, x=60):
    """每列一個字串，由上往下排。"""
    return Page(*(span(row, x, 60 + 20 * i) for i, row in enumerate(rows)))


@pytest.fixture
def vocab(monkeypatch):
    """斷行要不要補空白是查 raw/ 全部考卷的字彙；這裡固定字彙，不讀 PDF。"""
    monkeypatch.setattr(b, "_vocab", {"total", "oxygen", "of", "pituitary", "gland", "glucose", "transporter", "cell"})


# ---------- 抽文字：上下標、假粗體、空隙、順序 ----------

def test_subscript_and_superscript():
    co = span("CO", 60, 100)
    two = span("2", right_of(co), 102, size=6)
    assert texts([co, two]) == ["CO₂"]
    na = span("Na", 60, 100)
    assert texts([na, span("+", right_of(na), 95, size=6)]) == ["Na⁺"]
    k = span("K", 60, 100)
    assert texts([k, span("cat", right_of(k), 102, size=6)]) == ["K_cat"]


def test_superscript_next_to_a_subscript():
    """HPO₄²⁻：²⁻ 緊貼的是 ₄，不是較大的字；上標在 PDF 裡是獨立的一行。位置照 108030_1 #66。"""
    hpo = span("HPO", 60, 100)
    four = span("4", right_of(hpo), 104, size=9)
    charge = span("2-", right_of(four), 96, size=9)
    assert "".join(texts([hpo, four], charge)) == "HPO₄²⁻"


def test_slightly_smaller_latin_text_is_not_a_script():
    """中英文混排時英文常小一號，但基線相同。"""
    cell = span("T", 60, 100)
    assert texts([cell, span("cell", right_of(cell), 100, size=9)]) == ["Tcell"]


def test_small_question_number_is_not_a_superscript():
    """106 年第二次的題號和選項字母比內文小，後面接英數字（81.AZT）時曾被當成上標，整份考卷切不出來。"""
    number = span("81.", 45, 97, size=9)
    assert "".join(texts(number, span("AZT", right_of(number), 100))) == "81.AZT"


def test_fake_bold_copies_are_removed():
    """同一段字錯開零點幾 pt 重畫四次；相鄰的同一個字（yellow 的 ll，只差 2.4 pt）不是重複，要留著。"""
    copies = [span("黃熱病yellow", 60.4 + 0.3 * i, 100) for i in range(4)]
    assert texts(*copies) == ["黃熱病yellow"]


@pytest.mark.parametrize("gap, expected", [(0, "第2天"), (2.8, "第 2天")], ids=["touching", "gap"])
def test_gap_between_cjk_and_latin_becomes_a_space(gap, expected):
    """有些考卷中文接英數字時只把字往右挪，PDF 裡沒有空白字元。"""
    first = span("第", 60, 100)
    two = span("2", right_of(first) + gap, 100)
    assert texts([first, two, span("天", right_of(two), 100)]) == [expected]


def test_lines_are_sorted_into_reading_order():
    """行尾的「）」有時被放在整頁最後。"""
    left = span("組織（tissue", 60, 100)
    below = span("第二列", 60, 130)
    assert texts(left, below, span("）", right_of(left), 100)) == ["組織（tissue", "）", "第二列"]


@pytest.mark.parametrize("text, table, marker, expected", [
    ("2-", b.SUP, "^", "²⁻"),
    ("2", b.SUB, "_", "₂"),
    ("A", b.SUB, "_", "_A"),
    ("fMet", b.SUP, "^", "^(fMet)"),
    ("+ ", b.SUP, "^", "⁺ "),
])
def test_script_text(text, table, marker, expected):
    assert b.script_text(text, table, marker) == expected


# ---------- 接回斷行、修正字型 ----------

@pytest.mark.parametrize("parts, expected", [
    (["tota", "l oxygen"], "total oxygen"),  # 在字中間斷
    (["of pituitary", "gland"], "of pituitary gland"),  # 在字和字之間斷
    (["glucose", "transporter-4"], "glucose transporter-4"),
    (["下列何者最不適", "當？"], "下列何者最不適當？"),
    (["CIK），是將T細胞（pro-", "inflammatory）"], "CIK），是將T細胞（pro-inflammatory）"),
    (["前面　 \n", "  後面"], "前面 後面"),
], ids=["inside-word", "between-words", "between-words-hyphen", "cjk", "hyphen", "spaces"])
def test_join_text(vocab, parts, expected):
    assert b.join_text(parts) == expected


@pytest.mark.parametrize("parts, expected", [
    (["網膜囊（omental", "bursa）"], ["omental|bursa"]),  # 兩個字黏在一起
    (["autoregu", "lation"], ["autoregu|lation"]),  # 沒見過的單字，本來就該接起來
    (["tota", "l oxygen of pituitary", "gland"], []),
], ids=["two-words", "one-word", "known"])
def test_join_text_reports_unknown_words(vocab, parts, expected):
    unsure = []
    b.join_text(parts, unsure)
    assert unsure == expected


def test_extra_words(monkeypatch, tmp_path):
    """words.txt 的字會進字彙，說明那幾行不會。"""
    monkeypatch.setattr(b, "_vocab", None)
    monkeypatch.setattr(b, "RAW_DIR", tmp_path)
    assert {"bursa", "autoregulation", "120"} <= b.vocab()
    assert all(b.WORD.fullmatch(w) and w == w.lower() for w in b.vocab())


@pytest.mark.parametrize("text, expected", [
    ("⾎⽔⼿", "血水手"),  # 康熙部首（108 年第一次）
    ("⻑⻄", "長西"),  # 部首補充沒有 NFKC 對應，另外列
    ("ћ犬蛔蟲 ќ班氏絲蟲", "①犬蛔蟲 ②班氏絲蟲"),  # 113 年第一次醫學(二) 的圈號
    ("①Ａ，HCO₃⁻（甲）", "①Ａ，HCO₃⁻（甲）"),  # 其他相容字元不能動
], ids=["radical", "radical-supplement", "circled-number", "others-untouched"])
def test_fix_cjk(text, expected):
    assert b.fix_cjk(text) == expected


# ---------- 切題 ----------

def test_parse_questions(vocab):
    doc = [
        text_page("115年第二次專技高考", "代號：1301", "1.不是第一題的題號要在這裡開始", "A.甲", "B.乙，", "2.5 倍", "C.丙", "D.丁"),
        text_page("2.題幹在頁尾，最不適"),
        text_page("當的是？", "Ａ．tota", "l oxygen", "B.of pituitary", "gland", "C.", "選項在下一列", "D.cell"),
    ]
    first, second = b.parse_questions(doc)
    assert first["options"] == ["甲", "乙，2.5 倍", "丙", "丁"]  # D 之前的「2.」不是下一題
    assert first["stem"] == "不是第一題的題號要在這裡開始"  # 卷首的說明不算
    assert second["stem"] == "題幹在頁尾，最不適當的是？"
    assert second["options"] == ["total oxygen", "of pituitary gland", "選項在下一列", "cell"]
    assert [q["start"][0] for q in (first, second)] == [0, 1]


# ---------- 答案與更正 ----------

# 句子和斷行都照原始 PDF（節錄）
@pytest.mark.parametrize("note, expected", [
    pytest.param("第63題答Ｂ或Ｄ或BD者均給分，第66題一律給分",
                 {63: ("BD", "multiple"), 66: ("ABCD", "free")}, id="115090_1"),
    pytest.param("第34題答Ｂ或Ｄ或BD者均給分，第83題答Ｂ或Ｃ或Ｄ或BC或BD或CD或BCD者均給分",
                 {34: ("BD", "multiple"), 83: ("BCD", "multiple")}, id="113090_2"),
    pytest.param("第62題答Ｂ或Ｃ或BC者均給分，第65題除未作答者不給分\n外，其餘均給分，第92題一律給分",
                 {62: ("BC", "multiple"), 65: ("ABCD", "free"), 92: ("ABCD", "free")}, id="111100_1"),
    pytest.param("第23題答Ａ、Ｂ、Ｃ給分，第32題答Ｄ給分\n，第37題答Ａ、Ｃ給\n分。",
                 {23: ("ABC", "multiple"), 32: ("D", "corrected"), 37: ("AC", "multiple")}, id="107100_2"),
    pytest.param("第83題\n答Ａ、Ｂ、Ｃ、Ｄ給分，第93題一律給分。",
                 {83: ("ABCD", "free"), 93: ("ABCD", "free")}, id="105020_1"),
])
def test_parse_corrections(note, expected):
    got = b.parse_corrections(f"標準答案：答案標註＃者，表該題有更正答案，其更正內容詳備註。\n備　　註：{note}\n")
    assert {n: ("".join(c["answers"]), c["kind"]) for n, c in got.items()} == expected
    assert all(c["note"].startswith(f"第{n}題") and "\n" not in c["note"] for n, c in got.items())


class AnswerPdf(list):
    """答案 PDF：只會被抽純文字。"""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def answer_pdfs(monkeypatch, s, m=None):
    """s、m 是答案表的字母；m 可以接備註。"""
    pdfs = {"S": AnswerPdf([text_page(*(f"答案{l}" for l in s))])}
    if m:
        letters, note = m
        pdfs["M"] = AnswerPdf([text_page(*letters, f"備　　註：{note}")])
    monkeypatch.setattr(b.pymupdf, "open", lambda path: pdfs[path])
    return {t: t for t in pdfs}


def test_attach_answers(monkeypatch):
    questions = [{"number": n} for n in (1, 2, 3)]
    paths = answer_pdfs(monkeypatch, "ＡＢＣ", ("Ａ＃＃", "第2題答Ｂ或Ｄ或BD者均給分，第3題一律給分"))
    assert b.attach_answers(questions, paths) == 3
    assert [q["answers"] for q in questions] == [["A"], ["B", "D"], ["A", "B", "C", "D"]]
    assert [q["free_point"] for q in questions] == [False, False, True]
    assert [q["answer_note"] for q in questions] == [None, "第2題答Ｂ或Ｄ或BD者均給分", "第3題一律給分"]


@pytest.mark.parametrize("m, message", [
    (("Ａ＃Ｃ", "本次考試無更正"), "備註解析不到"),
    (("ＡＤＣ", "無"), "對不上"),  # 沒標＃的答案和標準答案不同
    (("ＡＢ", "無"), "對不上"),
], ids=["flag-without-note", "different-answer", "different-count"])
def test_attach_answers_rejects_misaligned_pdfs(monkeypatch, m, message):
    paths = answer_pdfs(monkeypatch, "ＡＢＣ", m)
    with pytest.raises(ValueError, match=message):
        b.attach_answers([{"number": 1}], paths)


# ---------- 人工修正、學科、檢查 ----------

def test_apply_overrides():
    """105020_1 #98 只改選項 D（原卷字型把「療」對應到別的字）。"""
    questions = [{"number": n, "stem": f"題幹{n}", "options": ["甲", "乙", "丙", "丁"]} for n in range(1, 101)]
    b.apply_overrides(questions, "105020_1")
    fixed = questions[97]
    assert fixed["options"] == ["甲", "乙", "丙", "醫療照護之照顧概念主要為治療疾病"]
    assert fixed["stem"] == "題幹98"
    assert "人工補字" in fixed["override_reason"]
    assert all("override_reason" not in q for q in questions if q is not fixed)


@pytest.mark.parametrize("path", sorted((PIPELINE / "overrides").glob("*.json")), ids=lambda p: p.stem)
def test_overrides_are_in_the_question_bank(path):
    """改了 override 卻忘記重跑 pipeline 時，這裡會抓到。"""
    paper = {q["number"]: q for q in json.loads((QUESTIONS / path.name).read_text(encoding="utf-8"))["questions"]}
    for num, fix in json.loads(path.read_text(encoding="utf-8")).items():
        q = paper[int(num)]
        assert fix.keys() <= {"stem", "options", "reason", "withheld"} and fix["reason"], f"#{num} 的格式"
        assert q["valid"] is not fix.get("withheld", False)
        assert q["override_reason"] == fix["reason"]
        assert q["stem"] == fix.get("stem", q["stem"])
        assert all(q["options"][b.LETTERS.index(l)] == text for l, text in fix.get("options", {}).items())


@pytest.mark.parametrize("key, number, subject", [
    ("115090_1", 31, "anatomy"), ("115090_1", 32, "embryology"), ("115090_2", 100, "pathology"),
    ("105020_1", 42, "microbiology"),  # 105 年和 106 年第一次是舊的分科
    ("106100_1", 42, "histology"),
])
def test_assign_subjects(key, number, subject):
    questions = [{"number": number}]
    b.assign_subjects(questions, key)
    assert questions[0]["subject"] == subject


def test_subject_runs():
    questions = [{"number": n, "subject": s} for n, s in enumerate(["anatomy", "anatomy", None, "anatomy", "histology"], 1)]
    assert b.subject_runs(questions) == [[1, 2, "anatomy"], [4, 4, "anatomy"], [5, 5, "histology"]]


@pytest.mark.parametrize("change, issue", [
    ({}, None),
    ({"stem": ""}, "題幹為空"),
    ({"options": ["甲", "", "丙", "丁"]}, "選項 B 缺漏"),
    ({"answers": []}, "答案無效"),
    ({"options": ["甲", "乙", "丙", "丁 2.下一題的題幹"]}, "混入下一題"),
    ({"stem": "屈\ue000趾長肌"}, "私用區"),
    ({"inline_figures": ["第 9 頁 (100, 200)"]}, "行內公式圖片"),
    ({"inline_figures": ["第 9 頁 (100, 200)"], "override_reason": "已補字"}, None),
], ids=["ok", "no-stem", "no-option", "no-answer", "next-question", "private-use", "inline-figure", "inline-figure-fixed"])
def test_validate(change, issue):
    q = {"number": 1, "stem": "題幹", "options": ["甲", "乙", "丙", "丁"], "answers": ["A"], "inline_figures": [], **change}
    assert b.validate([q], 100) == ["試卷題數 1，應為 100"]
    assert q["valid"] == (issue is None)
    assert issue is None or issue in "；".join(q["issues"])


# ---------- 難解析的題目：repo 裡的題庫 ----------

HARD = json.loads((Path(__file__).parent / "hard_questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("qid", HARD)
def test_hard_question_in_the_question_bank(qid):
    """CI 上沒有 PDF，至少確認 commit 進來的題庫沒有被改壞。"""
    paper = json.loads((QUESTIONS / f"{qid[:-4]}.json").read_text(encoding="utf-8"))
    q = paper["questions"][int(qid[-3:]) - 1]
    expected = {k: v for k, v in HARD[qid].items() if k != "why"}
    assert {k: q[k] for k in expected} == expected, HARD[qid]["why"]


# ---------- 原始 PDF 的雜湊 ----------

def test_every_exam_has_recorded_hashes():
    for e in json.loads(b.EXAMS_FILE.read_text(encoding="utf-8")):
        name = f"{e['exam']} {e['paper']}"
        assert list(e["sha256"]) == (["Q", "S", "M"] if e["corrected"] else ["Q", "S"]), name
        assert all(len(h) == 64 and set(h) <= set("0123456789abcdef") for h in e["sha256"].values()), name


@pytest.fixture
def pdfs(tmp_path, monkeypatch):
    """一份考卷的三個檔案和 exams.json，都在暫存資料夾。"""
    monkeypatch.setattr(b, "EXAMS_FILE", tmp_path / "exams.json")
    paths = {t: tmp_path / f"301_0101_{t}.pdf" for t in "QSM"}
    for t, path in paths.items():
        path.write_bytes(f"%PDF {t}".encode())
    exams = [{"exam": "115090", "subject": "0101", "paper": "醫學(一)"}, {"exam": "115090", "subject": "0102", "paper": "醫學(二)"}]
    return exams, paths


def verify(exams, paths):
    return b.verify_pdfs(exams, {("115090", "0101"): paths})


def test_new_pdfs_are_recorded(pdfs, capsys):
    exams, paths = pdfs
    m = paths.pop("M")
    assert verify(exams, paths) == set()
    saved = json.loads(b.EXAMS_FILE.read_text(encoding="utf-8"))
    assert list(saved[0]["sha256"]) == ["Q", "S"] and "sha256" not in saved[1]

    # 更正答案通常晚幾週才公布：之後才出現的檔案一樣記下來，原本記的不動
    before = saved[0]["sha256"]
    assert verify(exams, {**paths, "M": m}) == set()
    assert "記下更正答案 PDF 的雜湊" in capsys.readouterr().out
    saved = json.loads(b.EXAMS_FILE.read_text(encoding="utf-8"))[0]["sha256"]
    assert list(saved) == ["Q", "S", "M"] and {t: saved[t] for t in "QS"} == before


def test_changed_pdf_is_reported(pdfs, capsys):
    exams, paths = pdfs
    verify(exams, paths)
    before = b.EXAMS_FILE.read_text(encoding="utf-8")
    paths["M"].write_bytes(b"%PDF M (2)")
    assert verify(exams, paths) == {("115090", "0101")}
    out = capsys.readouterr().out
    assert f"[PDF 不一致] 115090 醫學(一)：更正答案 PDF 和 exams.json 記的不是同一份：{paths['M']}" in out
    assert "試題 PDF 和" not in out
    assert b.EXAMS_FILE.read_text(encoding="utf-8") == before  # 不會自己改成新的雜湊


def test_missing_pdf_is_reported(pdfs, capsys):
    """更正答案沒下載到時不能當成「沒有更正」。"""
    exams, paths = pdfs
    verify(exams, paths)
    del paths["M"]
    assert verify(exams, paths) == {("115090", "0101")}
    assert "更正答案 PDF 以前有，這次卻下載不到" in capsys.readouterr().out


def test_list_exams_keeps_hashes():
    row = {"exam": "115090", "class": "301", "subject": "0101", "corrected": False}
    old = [{**row, "sha256": {"Q": "q"}}, {**row, "exam": "115020", "sha256": {"Q": "other"}}]
    new = {**row, "corrected": True}
    assert list_exams.keep_hashes([new, {**row, "exam": "116020"}], old) == [
        {**row, "corrected": True, "sha256": {"Q": "q"}}, {**row, "exam": "116020"}]
