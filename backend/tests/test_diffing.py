from app.analysis.diffing import diff_texts, inline_ranges


def test_identical_text_has_no_hunks():
    d = diff_texts("a\nb\nc\n", "a\nb\nc\n")
    assert d.hunks == 0 and d.added == 0 and d.removed == 0
    assert [b.op for b in d.blocks] == ["equal"]


def test_crlf_and_lf_are_equivalent():
    assert diff_texts("a\r\nb\r\n", "a\nb\n").hunks == 0


def test_replace_block_has_inline_ranges():
    d = diff_texts("x = compute(1, 2)\n", "x = compute(1, 3)\n")
    assert d.hunks == 1 and d.added == 1 and d.removed == 1
    blk = next(b for b in d.blocks if b.op == "replace")
    assert blk.inline and blk.inline[0]["a"] and blk.inline[0]["b"]
    old = "x = compute(1, 2)"
    ((s, e),) = blk.inline[0]["a"]
    assert old[s:e] == "2"


def test_added_and_deleted_files():
    added = diff_texts(None, "a\nb\n")
    assert added.added == 2 and added.removed == 0 and added.changed_after == [[1, 2]]
    deleted = diff_texts("a\nb\nc\n", None)
    assert deleted.removed == 3 and deleted.changed_before == [[1, 3]]


def test_changed_ranges_are_one_based_and_merged():
    d = diff_texts("a\nb\nc\nd\n", "a\nB\nC\nd\n")
    assert d.changed_after == [[2, 3]]
    assert d.changed_before == [[2, 3]]


def test_very_different_lines_skip_inline_noise():
    assert inline_ranges("alpha beta gamma", "zzz yyy xxx www") is None
