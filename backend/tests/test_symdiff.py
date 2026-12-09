import ast

from app.analysis.pyparse import build_params, parse_module
from app.analysis.symdiff import breaking_signature, diff_symbols


def diff(before: dict[str, str], after: dict[str, str]):
    b = {p: parse_module(p, s) for p, s in before.items()}
    a = {p: parse_module(p, s) for p, s in after.items()}
    return diff_symbols(b, a)


def change_for(changes, sym_id):
    return next(c for c in changes if c.id == sym_id)


def test_body_change_is_semantic():
    _, flat, _ = diff({"m.py": "def f(x):\n    return x + 1\n"}, {"m.py": "def f(x):\n    return x + 2\n"})
    c = change_for(flat, "m.f")
    assert c.status == "modified" and c.changes == ["body"] and c.semantic


def test_comment_and_format_only_is_cosmetic():
    _, flat, _ = diff(
        {"m.py": "def f(x):\n    return x+1\n"},
        {"m.py": "def f(x):\n    # add one\n    return x + 1\n"},
    )
    c = change_for(flat, "m.f")
    assert c.changes == ["cosmetic"] and not c.semantic


def test_docstring_only_change_is_not_semantic():
    _, flat, _ = diff(
        {"m.py": 'def f():\n    """a"""\n    return 1\n'}, {"m.py": 'def f():\n    """b"""\n    return 1\n'}
    )
    c = change_for(flat, "m.f")
    assert c.changes == ["docstring"] and not c.semantic


def test_type_hints_only_is_annotations_not_signature():
    _, flat, _ = diff(
        {"m.py": "def f(a, b=1):\n    return a\n"},
        {"m.py": "def f(a: int, b: int = 1) -> int:\n    return a\n"},
    )
    c = change_for(flat, "m.f")
    assert "annotations" in c.changes and "signature" not in c.changes and not c.breaking_signature


def test_new_required_parameter_is_breaking():
    _, flat, _ = diff({"m.py": "def f(a):\n    return a\n"}, {"m.py": "def f(a, b):\n    return a\n"})
    c = change_for(flat, "m.f")
    assert "signature" in c.changes and c.breaking_signature


def test_new_optional_parameter_is_compatible():
    _, flat, _ = diff({"m.py": "def f(a):\n    return a\n"}, {"m.py": "def f(a, b=2):\n    return a\n"})
    c = change_for(flat, "m.f")
    assert "signature" in c.changes and not c.breaking_signature


def test_added_and_removed_symbols():
    _, flat, _ = diff(
        {"m.py": "def old():\n    return 1\n\nKEEP = 1\n"},
        {"m.py": "def new_thing(a):\n    return a * 2\n\nKEEP = 1\n"},
    )
    assert change_for(flat, "m.old").status == "removed"
    assert change_for(flat, "m.new_thing").status == "added"


def test_rename_is_detected_with_identical_body():
    body = "    total = 0\n    for v in values:\n        total += v\n    return total\n"
    _, flat, renames = diff({"m.py": f"def add_up(values):\n{body}"}, {"m.py": f"def sum_all(values):\n{body}"})
    assert renames == {"m.add_up": "m.sum_all"}
    c = change_for(flat, "m.sum_all")
    assert c.status == "renamed" and c.renamed_from == "m.add_up"


def test_move_across_files_is_detected():
    body = "    a = x * 2\n    b = a + 1\n    return b\n"
    _, _, renames = diff(
        {"a.py": f"def calc(x):\n{body}", "b.py": "VALUE = 1\n"},
        {"a.py": "VALUE = 2\n", "b.py": f"def calc(x):\n{body}VALUE = 1\n"},
    )
    assert renames == {"a.calc": "b.calc"}


def test_syntax_error_file_is_not_compared():
    per_file, flat, _ = diff({"m.py": "def f():\n    return 1\n"}, {"m.py": "def f(:\n    return 1\n"})
    assert flat == [] and per_file["m.py"].syntax_error_after is not None


def test_new_file_symbols_are_added():
    _, flat, _ = diff({}, {"n.py": "class A:\n    def m(self):\n        return 1\n"})
    ids = {c.id: c.status for c in flat}
    assert ids == {"n.A": "added", "n.A.m": "added"}


def test_imports_diff():
    per_file, _, _ = diff({"m.py": "import os\n"}, {"m.py": "import os\nimport requests\nfrom a import b\n"})
    assert per_file["m.py"].imports_added == ["a.b", "requests"]


def test_adding_a_method_does_not_mark_the_class_modified():
    _, flat, _ = diff(
        {"m.py": "class A:\n    def a(self):\n        return 1\n"},
        {"m.py": "class A:\n    def a(self):\n        return 1\n\n    def b(self):\n        return 2\n"},
    )
    assert {c.id for c in flat} == {"m.A.b"}


def test_breaking_signature_rules():
    def params(src: str):
        return build_params(ast.parse(f"def f{src}: pass").body[0].args)

    assert breaking_signature(params("(a, b)"), params("(a)"))  # removed
    assert breaking_signature(params("(a, b)"), params("(b, a)"))  # reordered
    assert breaking_signature(params("(a)"), params("(*, a)"))  # became keyword-only
    assert breaking_signature(params("(a=1)"), params("(a)"))  # became required
    assert not breaking_signature(params("(a)"), params("(a, *args, **kw)"))
    assert not breaking_signature(params("(a, b)"), params("(a, b=1, c=2)"))
