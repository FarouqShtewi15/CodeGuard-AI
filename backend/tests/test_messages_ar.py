"""Every message the engine can produce must have an Arabic translation that keeps the code intact."""
from __future__ import annotations

import re

import pytest

from app.analysis.engine import analyze
from app.analysis.messages_ar import to_arabic
from app.analysis.pyparse import parse_module
from app.analysis.rules.scanner import scan_module
from app.analysis.samples import SAMPLES
from app.analysis.types import FileInput
from tests.test_rules import POSITIVE

# Snippets that reach the scanner branches the rule tests do not.
EXTRA_SNIPPETS = [
    "def f():\n" + "    x = 1\n" * 85,
    'def f():\n    log("AKIAIOSFODNN7EXAMPLE")\n',
    "SESSION_COOKIE_SECURE = False\nCORS_ORIGIN_ALLOW_ALL = True\n",
    "from flask import Flask\napp = Flask(__name__)\napp.run(debug=True, host='0.0.0.0')\n",
    "from flask_cors import CORS\nCORS(app, origins='*', supports_credentials=True)\nsetup(allow_origins=['*'])\n",
    "import ssl\nctx = ssl._create_unverified_context()\nctx.verify_mode = ssl.CERT_NONE\n",
    "def f(name):\n    eval('1 + 1')\n    __import__(name)\n",
    "import os, subprocess\nos.system('ls')\nsubprocess.run('ls', shell=True)\ndef g(x):\n    subprocess.getoutput(x)\n",
    "import pickle\nfrom flask import request\ndef f():\n    return pickle.loads(request.data)\n",
    "import hashlib\ndef hash_password(p):\n    return hashlib.md5(p).hexdigest()\n",
    "import os\ndef f(p):\n    os.remove(p)\n",
    "import os\nos.umask(0)\n",
    "def helper():\n    print('x')\n",
    "def f(p):\n    x = open(p)\n    return 1\n",
    "def f():\n    try:\n        run()\n    except:\n        pass\n",
    "def f(c):\n    c.connect(api_key='ghp_' + 'a' * 36)\n",
]

# Before/after pairs that reach the change-aware rules and the broken-reference messages.
CHANGES = [
    ("a.py", "def check(x):\n    validate_input(x)\n    return x\n", "def check(x):\n    return x\n"),
    ("a.py", "def fetch(url, verify=True):\n    return url\n", "def fetch(url, verify=False):\n    return url\n"),
    ("a.py", "VERIFY_SSL = True\n", "VERIFY_SSL = False\n"),
    ("tests/test_a.py", "def test_a():\n    assert 1\n    assert 2\n", "def test_a():\n    assert 1\n"),
    ("tests/test_b.py", "def test_b():\n    assert 1\n", None),
    ("c.py", "x = 1\n", "def broken(:\n"),
]
PROJECT_BREAKS = [
    {
        "lib.py": ("def f(a):\n    return a\n\ndef g(a, b=1):\n    return a\n\ndef h(*, k):\n    return k\n\ndef m(a, b):\n    return a\n",
                   "def f(a, b):\n    return a\n\ndef g(a):\n    return a\n\ndef h(*, z):\n    return z\n\ndef m(b, a=0):\n    return a\n"),
        "use.py": ("from lib import f, g, h, m\n\ndef run():\n    f(1)\n    g(1, 2)\n    g(1, b=2)\n    h(k=1)\n    m(1, b=2)\n",) * 2,
    },
]


def _messages() -> list[str]:
    out: list[str] = []
    for src in [s for _, s in POSITIVE] + EXTRA_SNIPPETS:
        out += [f.message for f in scan_module(parse_module("app/mod.py", src))]
    for sample in SAMPLES:
        r = analyze([FileInput(**f) for f in sample["files"]])
        out += [f.message for f in r.findings] + [b.detail for b in r.impact.broken]
    for path, before, after in CHANGES:
        r = analyze([FileInput(path=path, before=before, after=after)])
        out += [f.message for f in r.findings]
    for proj in PROJECT_BREAKS:
        r = analyze([FileInput(path=p, before=b, after=a) for p, (b, a) in proj.items()])
        out += [f.message for f in r.findings] + [b.detail for b in r.impact.broken]
    return sorted(set(out))


MESSAGES = _messages()


def test_the_fixture_reaches_every_kind_of_message():
    rules = {m.split()[0] for m in MESSAGES}
    assert len(MESSAGES) >= 70, len(MESSAGES)
    assert any("positional argument" in m for m in MESSAGES)
    assert any("multiple values" in m for m in MESSAGES)
    assert any("unexpected keyword" in m for m in MESSAGES)
    assert any(m.startswith("Syntax error") for m in MESSAGES)
    assert rules  # sanity


@pytest.mark.parametrize("message", MESSAGES)
def test_message_has_an_arabic_translation_that_keeps_the_code(message):
    ar = to_arabic(message)
    assert ar, f"no Arabic template for: {message!r}"
    assert re.search(r"[؀-ۿ]", ar), ar
    for code in re.findall(r"`([^`]+)`", message):
        assert f"`{code}`" in ar, f"code `{code}` lost in: {ar}"


def test_unknown_messages_fall_back_to_none():
    assert to_arabic("something the engine never says") is None
    assert to_arabic(None) is None and to_arabic("") is None
