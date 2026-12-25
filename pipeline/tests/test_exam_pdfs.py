"""用考選部的原始 PDF 重新解析，和固定的期望值比對。在本機跑，全部約 30 秒。

原始 PDF 沒進 repo，CI 上沒有，找不到時整個檔案略過。PDF 放在別的地方（例如在另一個 git worktree）時
用環境變數 NMLE_RAW_DIR 指定。只讀 PDF，不會下載；解析結果寫到暫存資料夾，不會動到 data/。
"""
import json
from pathlib import Path

import pytest

import build_exam as b

EXAMS = json.loads(b.EXAMS_FILE.read_text(encoding="utf-8"))
HARD = json.loads((Path(__file__).parent / "hard_questions.json").read_text(encoding="utf-8"))


def local_pdfs(e):
    """exams.json 記過的 PDF：{類型: 路徑}。"""
    return {t: b.RAW_DIR / e["exam"] / f"{b.CLASS_CODE}_{e['subject']}_{t}.pdf" for t in e["sha256"]}


# 斷行的字彙要查全部考卷，缺一份結果就可能不同，所以要全部都在才跑
MISSING = [p for e in EXAMS for p in local_pdfs(e).values() if not p.exists()]
if MISSING:
    pytest.skip(f"{b.RAW_DIR} 缺 {len(MISSING)} 份原始 PDF（沒進 repo）；跑一次 build_exam.py --years 105 115 會下載，"
                "放在別的地方就用環境變數 NMLE_RAW_DIR 指定", allow_module_level=True)


def test_pdfs_match_recorded_hashes():
    """這項不過時，下面的比對不同是因為 PDF 換了，不是解析規則改了。"""
    problems = [f"{e['exam']} {e['paper']}：{p}" for e in EXAMS for p in b.check_pdfs(e, local_pdfs(e))[0]]
    assert not problems, "\n".join(problems)


@pytest.fixture(scope="module")
def rebuilt(tmp_path_factory):
    """重新解析全部考卷，回傳輸出的資料夾。每一份都不能有需要處理的地方（題目不完整、換行處接成沒見過的字）。"""
    out = tmp_path_factory.mktemp("data")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(b, "DATA_DIR", out)
        failed = [f"{e['exam']} {e['paper']}" for e in EXAMS if not b.build(e["exam"], e["subject"], local_pdfs(e))]
        assert not failed, f"需要處理：{failed}"
        b.write_index()
    return out


def load(path):
    return {q["id"]: q for q in json.loads(path.read_text(encoding="utf-8"))["questions"]}


@pytest.mark.parametrize("qid", HARD)
def test_hard_question(rebuilt, qid):
    """期望值都人工對過原卷。"""
    q = load(rebuilt / "questions" / f"{qid[:-4]}.json")[qid]
    expected = {k: v for k, v in HARD[qid].items() if k != "why"}
    assert {k: q[k] for k in expected} == expected, HARD[qid]["why"]


def test_question_bank_is_up_to_date(rebuilt):
    """重新解析的結果和 repo 的 data/ 完全一致。

    有意改規則時這項會失敗，並列出哪些題目變了：看過都符合預期，再重跑 build_exam.py 更新 data/。
    """
    data = b.ROOT / "data"
    changed = []
    for new_path in sorted((rebuilt / "questions").glob("*.json")):
        new, old = load(new_path), load(data / "questions" / new_path.name)
        for qid in sorted(new.keys() | old.keys()):
            a, c = old.get(qid, {}), new.get(qid, {})
            changed += [f"{qid} {k}：{a.get(k)!r} → {c.get(k)!r}" for k in a.keys() | c.keys() if a.get(k) != c.get(k)]
    assert not changed, f"{len(changed)} 處不同：\n" + "\n".join(changed[:50])

    def files(root):
        return {p.relative_to(root).as_posix(): p for d in ("questions", "images") for p in (root / d).rglob("*") if p.is_file()}

    new_files, old_files = files(rebuilt), files(data)
    assert new_files.keys() == old_files.keys()
    assert [name for name, p in new_files.items() if p.read_bytes() != old_files[name].read_bytes()] == []
    assert (rebuilt / "index.json").read_bytes() == (data / "index.json").read_bytes()
