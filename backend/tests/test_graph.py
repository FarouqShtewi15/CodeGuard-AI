from app.analysis.graph import CallSite, ProjectIndex, check_binding
from app.analysis.pyparse import parse_module

PROJECT = {
    "app/util.py": "TIMEOUT = 30\n\ndef helper(x):\n    return x\n\ndef hash_pw(pw, salt):\n    return pw + salt\n",
    "app/models.py": (
        "class Base:\n    def save(self):\n        return 1\n\n"
        "class User(Base):\n    def __init__(self, name, email):\n        self.name = name\n\n"
        "    def greet(self, greeting='hi'):\n        return self.fmt(greeting)\n\n"
        "    def fmt(self, g):\n        return g\n"
    ),
    "app/service.py": (
        "from . import util\nfrom .util import helper, TIMEOUT\nfrom .models import User\nimport app.util as u2\n\n"
        "class Repo:\n    def add(self, user: User):\n        user.save()\n\n"
        "class Svc:\n    def __init__(self):\n        self.repo = Repo()\n\n"
        "    def create(self, name):\n        u = User(name)\n        self.repo.add(u)\n        u.greet()\n"
        "        util.hash_pw(name)\n        return helper(TIMEOUT) + u2.hash_pw('a', 'b')\n"
    ),
}


def index(project=PROJECT, removed=None):
    return ProjectIndex({p: parse_module(p, s) for p, s in project.items()}, removed_ids=removed)


def edge_set(ix):
    return {(e.src, e.dst, e.kind) for e in ix.edges.values()}


def test_resolves_relative_imports_instances_and_attributes():
    e = edge_set(index())
    assert ("app.service.Svc.create", "app.util.helper", "calls") in e
    assert ("app.service.Svc.create", "app.util.hash_pw", "calls") in e
    assert ("app.service.Svc.create", "app.util.TIMEOUT", "uses") in e
    assert ("app.service.Svc.create", "app.models.User", "instantiates") in e
    assert ("app.service.Svc.create", "app.models.User.__init__", "calls") in e
    assert ("app.service.Svc.create", "app.models.User.greet", "calls") in e  # typed local variable
    assert ("app.service.Svc.create", "app.service.Repo.add", "calls") in e  # self.repo type from __init__
    assert ("app.models.User.greet", "app.models.User.fmt", "calls") in e  # self.method
    assert ("app.models.User", "app.models.Base", "inherits") in e
    assert ("app.service.Repo.add", "app.models.Base.save", "calls") in e  # inherited method via annotation


def test_binding_check_detects_arity_mismatch():
    ix = index()
    init = ix.symbols["app.models.User.__init__"]
    call = ix.edges[("app.service.Svc.create", "app.models.User.__init__", "calls")].calls[0]
    assert "email" in check_binding(init, call)
    ok = ix.edges[("app.service.Svc.create", "app.util.helper", "calls")].calls[0]
    assert check_binding(ix.symbols["app.util.helper"], ok) is None


def test_binding_check_variants():
    ix = index({"m.py": "def f(a, b=1, *, c):\n    pass\n"})
    f = ix.symbols["m.f"]

    def call(n_pos=0, kw=(), star=False, dstar=False):
        return CallSite(1, n_pos, list(kw), star, dstar, False)

    assert check_binding(f, call(1, ["c"])) is None
    assert "missing" in check_binding(f, call(1))
    assert "unexpected keyword" in check_binding(f, call(1, ["c", "zzz"]))
    assert "multiple values" in check_binding(f, call(1, ["a", "c"]))
    assert "positional" in check_binding(f, call(3, ["c"]))
    assert check_binding(f, call(0, [], star=True)) is None  # unknown *args: don't guess


def test_dangling_reference_to_removed_symbol():
    project = {
        "app/util.py": "def keep():\n    return 1\n",
        "app/use.py": "from .util import gone\nfrom . import util\n\ndef run():\n    gone()\n    util.also_gone()\n",
    }
    ix = index(project, removed={"app.util.gone", "app.util.also_gone"})
    dangling = {(e.src, e.dst) for e in ix.edges.values() if e.dangling}
    assert ("app.use.run", "app.util.gone") in dangling
    assert ("app.use.run", "app.util.also_gone") in dangling
    assert [(imp.name, sid) for _, imp, sid in ix.dangling_imports()] == [("gone", "app.util.gone")]


def test_unknown_receiver_falls_back_to_low_confidence_name_match():
    project = {
        "a.py": "class Store:\n    def persist_record(self, r):\n        return r\n",
        "b.py": "def run(store, r):\n    store.persist_record(r)\n",
    }
    e = index(project).edges[("b.run", "a.Store.persist_record", "calls")]
    assert e.confidence == "low"


def test_common_method_names_are_not_guessed():
    project = {
        "a.py": "class Store:\n    def get(self, k):\n        return k\n",
        "b.py": "def run(d):\n    d.get(1)\n",
    }
    assert not any(e.dst == "a.Store.get" for e in index(project).edges.values())


def test_overrides_edge_and_super_call():
    project = {
        "a.py": "class A:\n    def go(self):\n        return 1\n\nclass B(A):\n    def go(self):\n        return super().go() + 1\n"
    }
    e = edge_set(index(project))
    assert ("a.B.go", "a.A.go", "overrides") in e and ("a.B.go", "a.A.go", "calls") in e


def test_decorator_edge():
    project = {"a.py": "def deco(f):\n    return f\n\n@deco\ndef g():\n    pass\n"}
    assert ("a.g", "a.deco", "decorates") in edge_set(index(project))


def test_syntax_error_modules_are_skipped():
    ix = index({"a.py": "def f(:\n", "b.py": "def g():\n    return 1\n"})
    assert "b.g" in ix.symbols and "a.f" not in ix.symbols


def test_src_prefixed_project_resolves_absolute_imports():
    project = {
        "src/shop/util.py": "def helper():\n    return 1\n",
        "src/shop/main.py": "from shop.util import helper\n\ndef run():\n    return helper()\n",
    }
    assert ("src.shop.main.run", "src.shop.util.helper", "calls") in edge_set(index(project))
