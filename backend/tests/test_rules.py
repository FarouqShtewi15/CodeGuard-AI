import pytest

from app.analysis.pyparse import parse_module
from app.analysis.rules.catalog import RULES, RULES_BY_ID
from app.analysis.rules.scanner import scan_module


def rules_for(src: str, path: str = "app/mod.py") -> dict[str, list]:
    out: dict[str, list] = {}
    for f in scan_module(parse_module(path, src)):
        out.setdefault(f.rule_id, []).append(f)
    return out


def test_every_rule_has_bilingual_metadata():
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids)) >= 35
    for r in RULES:
        assert r.title and r.description and r.remediation
        assert r.title_ar and r.description_ar and r.remediation_ar
        assert r.severity in {"critical", "high", "medium", "low", "info"}
        assert r.category in {"security", "bug", "quality", "change"}


POSITIVE = [
    ("CG-S001", "def f(s):\n    return eval(s)\n"),
    ("CG-S001", "def f(s):\n    exec(s)\n"),
    ("CG-S002", "import os\ndef f(h):\n    os.system('ping ' + h)\n"),
    ("CG-S002", "import subprocess\ndef f(h):\n    subprocess.run(f'ls {h}', shell=True)\n"),
    ("CG-S003", "def f(cur, n):\n    cur.execute(f\"SELECT * FROM t WHERE n = '{n}'\")\n"),
    ("CG-S003", "def f(cur, n):\n    q = 'SELECT * FROM t WHERE n = ' + n\n    cur.execute(q)\n"),
    ("CG-S003", "def f(cur, n):\n    cur.execute('SELECT %s' % n)\n"),
    ("CG-S004", "API_KEY = 'sk_live_abcdefghijklmnopqrstuvwx'\n"),
    ("CG-S004", "DB_PASSWORD = 'hunter2hunter2'\n"),
    ("CG-S004", "def f(c):\n    c.connect(password='hunter2hunter2')\n"),
    ("CG-S004", "token = 'AKIAIOSFODNN7EXAMPLE'\n"),
    ("CG-S004", "def f(password):\n    return password == 'letmein123'\n"),
    ("CG-S005", "import pickle\ndef f(b):\n    return pickle.loads(b)\n"),
    ("CG-S005", "import yaml\ndef f(s):\n    return yaml.load(s)\n"),
    ("CG-S006", "import hashlib\ndef f(p):\n    return hashlib.md5(p).hexdigest()\n"),
    ("CG-S006", "import hashlib\ndef f(p):\n    return hashlib.sha1(p).hexdigest()\n"),
    ("CG-S007", "import requests\ndef f(u):\n    return requests.get(u, verify=False, timeout=3)\n"),
    ("CG-S007", "import ssl\nctx = ssl.create_default_context()\nctx.check_hostname = False\n"),
    ("CG-S008", "import random\ndef make_token():\n    return random.randint(0, 99999)\n"),
    ("CG-S009", "from flask import request\ndef f():\n    return open(request.args['f']).read()\n"),
    ("CG-S010", "from flask import Flask\napp = Flask(__name__)\napp.run(debug=True)\n"),
    ("CG-S010", "DEBUG = True\n"),
    ("CG-S010", "ALLOWED_HOSTS = ['*']\n"),
    ("CG-S011", "import tempfile\np = tempfile.mktemp()\n"),
    ("CG-S012", "import jwt\ndef f(t):\n    return jwt.decode(t, options={'verify_signature': False})\n"),
    ("CG-S013", "import requests\nfrom flask import request\ndef f():\n    return requests.get(request.args['u'], timeout=3)\n"),
    ("CG-S014", "from flask import render_template_string, request\ndef f():\n    return render_template_string('<p>' + request.args['x'])\n"),
    ("CG-S015", "import os\nos.chmod('/tmp/x', 0o777)\n"),
    ("CG-Q001", "def f():\n    try:\n        run()\n    except:\n        log()\n"),
    ("CG-Q002", "def f():\n    try:\n        run()\n    except Exception:\n        pass\n"),
    ("CG-Q003", "def f(x, items=[]):\n    items.append(x)\n"),
    ("CG-Q003", "def f(x, m={}):\n    return m\n"),
    ("CG-Q004", "def f(x):\n    return x == None\n"),
    ("CG-Q005", "def f():\n    return 1\n    print('never')\n"),
    ("CG-Q006", "def f(a):\n" + "".join(f"    if a == {i}:\n        a += 1\n" for i in range(12)) + "    return a\n"),
    ("CG-Q007", "def f(a, b, c, d, e, f, g, h):\n    return a\n"),
    ("CG-Q008", "def f():\n    breakpoint()\n"),
    ("CG-Q008", "import pdb\n"),
    ("CG-Q009", "x = 1  # TODO: replace with real value\n"),
    ("CG-Q010", "def f():\n    pass\n"),
    ("CG-Q011", "def f(list):\n    return list\n"),
    ("CG-Q012", "def f(p):\n    return open(p).read()\n"),
    ("CG-Q013", "import json\nx = 1\n"),
    ("CG-Q014", "def f():\n    unused = compute()\n    return 1\n"),
    ("CG-Q015", "def f(x):\n    assert x > 0\n    return x\n"),
    ("CG-Q016", "import requests\ndef f():\n    return requests.get('http://x')\n"),
    ("CG-Q017", "def f(x):\n    if x:\n        return 1\n    return\n"),
]


@pytest.mark.parametrize("rule_id,src", POSITIVE, ids=[f"{r}-{i}" for i, (r, _) in enumerate(POSITIVE)])
def test_rule_fires(rule_id, src):
    assert rule_id in rules_for(src), f"{rule_id} should fire for:\n{src}"


NEGATIVE = [
    ("CG-S001", "import ast\ndef f(s):\n    return ast.literal_eval(s)\n"),
    ("CG-S002", "import subprocess\ndef f(h):\n    subprocess.run(['ping', '-c', '1', h], check=True)\n"),
    ("CG-S003", "def f(cur, n):\n    cur.execute('SELECT * FROM t WHERE n = %s', (n,))\n"),
    ("CG-S003", "def f(cur):\n    cur.execute('SELECT 1')\n"),
    ("CG-S004", "import os\nAPI_KEY = os.environ['API_KEY']\n"),
    ("CG-S004", "PASSWORD_FIELD = 'password'\nTOKEN_URL = 'https://auth.example.com/token'\n"),
    ("CG-S004", "password = ''\n"),
    ("CG-S005", "import yaml\ndef f(s):\n    return yaml.safe_load(s)\n"),
    ("CG-S005", "import yaml\ndef f(s):\n    return yaml.load(s, Loader=yaml.SafeLoader)\n"),
    ("CG-S006", "import hashlib\ndef f(p):\n    return hashlib.sha256(p).hexdigest()\n"),
    ("CG-S006", "import hashlib\ndef f(p):\n    return hashlib.md5(p, usedforsecurity=False).hexdigest()\n"),
    ("CG-S007", "import requests\ndef f(u):\n    return requests.get(u, timeout=3)\n"),
    ("CG-S008", "import random\ndef pick_color():\n    return random.choice(['red', 'blue'])\n"),
    ("CG-S009", "def f(name):\n    return open('/etc/static.txt').read()\n"),
    ("CG-S010", "DEBUG = False\n"),
    ("CG-S013", "import requests\ndef f():\n    return requests.get('https://api.example.com', timeout=3)\n"),
    ("CG-Q001", "def f():\n    try:\n        run()\n    except ValueError:\n        log()\n"),
    ("CG-Q002", "def f():\n    try:\n        run()\n    except KeyError:\n        pass\n"),
    ("CG-Q003", "def f(x, items=None):\n    items = items or []\n"),
    ("CG-Q004", "def f(x):\n    return x is None\n"),
    ("CG-Q010", "from abc import ABC, abstractmethod\nclass A(ABC):\n    @abstractmethod\n    def f(self):\n        pass\n"),
    ("CG-Q012", "def f(p):\n    with open(p) as fh:\n        return fh.read()\n"),
    ("CG-Q013", "import json\ndef f():\n    return json.dumps({})\n"),
    ("CG-Q014", "def f():\n    _unused = 1\n    return 1\n"),
    ("CG-Q016", "import requests\ndef f():\n    return requests.get('http://x', timeout=5)\n"),
    ("CG-Q017", "def f(x):\n    if x:\n        return 1\n    return 2\n"),
    ("CG-Q008", "def main():\n    print('cli output')\n"),
]


@pytest.mark.parametrize("rule_id,src", NEGATIVE, ids=[f"{r}-{i}" for i, (r, _) in enumerate(NEGATIVE)])
def test_rule_stays_quiet(rule_id, src):
    assert rule_id not in rules_for(src), f"{rule_id} should NOT fire for:\n{src}"


def test_taint_grades_severity_by_evidence():
    handler = "from flask import Flask, request\napp = Flask(__name__)\n@app.route('/')\ndef h(name):\n    cur.execute(f\"SELECT {name}\")\n"
    plain = "def h(name):\n    cur.execute(f\"SELECT {name}\")\n"
    local = "def h():\n    name = 'a' + str(1)\n    cur.execute(f\"SELECT {name}\")\n"
    sev = lambda src: rules_for(src)["CG-S003"][0].severity  # noqa: E731
    assert sev(handler) == "critical"
    assert sev(plain) == "high"
    assert sev(local) == "medium"


def test_taint_follows_assignments_and_sanitizers():
    unsafe = "from flask import request\nimport os\ndef f():\n    h = request.args['h']\n    cmd = 'ping ' + h\n    os.system(cmd)\n"
    safe = "from flask import request\nimport os\ndef f():\n    n = int(request.args['n'])\n    os.system(f'sleep {n}')\n"
    assert rules_for(unsafe)["CG-S002"][0].severity == "critical"
    assert rules_for(safe)["CG-S002"][0].severity == "medium"  # dynamic but sanitised -> lower confidence tier


def test_findings_carry_symbol_snippet_and_location():
    src = "import os\n\ndef run(cmd):\n    os.system(cmd)\n"
    f = rules_for(src)["CG-S002"][0]
    assert f.symbol == "app.mod.run" and f.line == 4 and "os.system" in f.snippet


def test_test_files_are_exempt_from_noisy_rules():
    src = "def test_x():\n    assert 1 == 1\n    password = 'hunter2hunter2'\n"
    found = rules_for(src, path="tests/test_x.py")
    assert "CG-Q015" not in found and "CG-S004" not in found


def test_init_files_do_not_report_unused_imports():
    assert "CG-Q013" not in rules_for("from .a import b\n", path="pkg/__init__.py")


def test_string_annotations_count_as_usage():
    src = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from .a import Thing\n\ndef f(x: 'Thing'):\n    return x\n"
    assert "CG-Q013" not in rules_for(src)
