"""Arabic versions of the engine's finding messages and broken-reference details.

The engine writes each message in English (they are mostly code-like). This module maps every message
shape to an Arabic template, keeping identifiers and code exactly as they are. It is applied when the API
serves data, so reviews stored before a template was added are translated too. ``tests/test_messages_ar.py``
fails if any message the engine can produce has no translation.
"""
from __future__ import annotations

import re
from typing import Callable

_TOKEN_LABELS = {
    "AWS access key id": "معرّف مفتاح وصول AWS",
    "GitHub token": "رمز GitHub",
    "Slack token": "رمز Slack",
    "Stripe live key": "مفتاح Stripe فعلي",
    "API secret key (sk-...)": "مفتاح API سرّي (sk-...)",
    "Google API key": "مفتاح Google API",
    "Private key block": "مفتاح خاص",
    "JSON Web Token": "رمز JWT",
}


def _why(text: str) -> str:
    """Reasons produced by graph.check_binding."""
    rules: list[tuple[str, str]] = [
        (r"missing required argument\(s\): (?P<a>.+)", "تنقصه وسائط مطلوبة: {a}"),
        (r"passes (?P<n>\d+) positional argument\(s\) but the function accepts at most (?P<m>\d+)",
         "يمرّر {n} من الوسائط الموضعية بينما تقبل الدالة {m} كحدّ أقصى"),
        (r"got multiple values for argument (?P<a>.+)", "يمرّر أكثر من قيمة للوسيط {a}"),
        (r"unexpected keyword argument (?P<a>.+)", "يمرّر وسيطًا مسمّى غير متوقَّع {a}"),
    ]
    for pat, tpl in rules:
        m = re.fullmatch(pat, text.strip().rstrip("."))
        if m:
            return tpl.format(**m.groupdict())
    return text


Template = str | Callable[[re.Match[str]], str]

# Order matters: the first pattern that matches the whole message wins.
_PATTERNS: list[tuple[str, Template]] = [
    # ---------------------------------------------------------------- broken references
    (r"(?i)calls `(?P<t>[^`]+)` and (?P<why>.+)", lambda m: f"يستدعي `{m['t']}` لكن {_why(m['why'])}"),
    (r"(?i)`(?P<n>[^`]+)` no longer exists", "`{n}` لم يعد موجودًا"),
    (r"(?i)cannot import `(?P<n>[^`]+)` — it no longer exists in `(?P<m>[^`]+)` \(ImportError at import time\)",
     "تعذّر استيراد `{n}` — لم يعد موجودًا في `{m}` (ImportError عند الاستيراد)"),
    # ------------------------------------------------------------------- syntax / markers
    (r"Syntax error: (?P<m>.*)", "خطأ في البنية: {m}"),
    (r"(?P<k>TODO|FIXME|HACK|XXX) marker: (?P<t>.*)", "علامة {k}: {t}"),
    # ---------------------------------------------------------------------- quality / bugs
    (r"Code after `(?P<k>\w+)` can never run", "الشيفرة بعد `{k}` لن تُنفَّذ أبدًا"),
    (r"Parameter default `(?P<d>.+)` is shared between calls", "القيمة الافتراضية `{d}` مشتركة بين الاستدعاءات"),
    (r"`(?P<f>[^`]+)` has cyclomatic complexity (?P<n>\d+)", "التعقيد الدوري لـ `{f}` يساوي {n}"),
    (r"`(?P<f>[^`]+)` is oversized \((?P<n>\d+) lines\)", "`{f}` طويلة جدًا ({n} سطرًا)"),
    (r"`(?P<f>[^`]+)` is oversized \((?P<n>\d+) parameters\)", "`{f}` تأخذ وسائط كثيرة جدًا ({n})"),
    (r"`(?P<f>[^`]+)` has a placeholder body", "جسم `{f}` مجرد تنفيذ مؤقت"),
    (r"`(?P<n>[^`]+)` shadows the built-in `[^`]+` in `(?P<f>[^`]+)`", "`{n}` يحجب الدالة المدمجة `{n}` داخل `{f}`"),
    (r"`(?P<f>[^`]+)` returns a value on some paths and nothing on others",
     "`{f}` تُرجع قيمة في بعض المسارات ولا تُرجع شيئًا في غيرها"),
    (r"`(?P<n>[^`]+)` is assigned in `(?P<f>[^`]+)` but never used", "`{n}` يُسنَد داخل `{f}` ولا يُستخدم أبدًا"),
    (r"`(?P<n>[^`]+) = open\(\.\.\.\)` is never closed", "`{n} = open(...)` لا يُغلَق أبدًا"),
    (r"`open\(\.\.\.\)` result is used without closing the file", "تُستخدم نتيجة `open(...)` دون إغلاق الملف"),
    (r"Bare `except:` catches everything, including KeyboardInterrupt",
     "جملة `except:` العامة تلتقط كل شيء، بما في ذلك KeyboardInterrupt"),
    (r"Exception is caught and silently ignored", "يُلتقط الاستثناء ثم يُتجاهل بصمت"),
    (r"`except Exception` swallows the error without handling or logging it",
     "`except Exception` يبتلع الخطأ دون معالجته أو تسجيله"),
    (r"Compare with `(?P<c>[^`]+)` using `is`, not `(?P<op>[^`]+)`", "قارن مع `{c}` باستخدام `is` لا `{op}`"),
    (r"`assert` is stripped when Python runs with -O", "تُحذف عبارة `assert` عند تشغيل بايثون بالخيار -O"),
    (r"`(?P<x>[^`]+)\(\)` leaves a debugger breakpoint in the code", "`{x}()` يترك نقطة توقف للمصحِّح في الشيفرة"),
    (r"`print\(\)` call left in library code", "استدعاء `print()` متروك في شيفرة المكتبة"),
    (r"`import (?P<x>[^`]+)` — debugger import left in the code", "`import {x}` — استيراد مصحِّح متروك في الشيفرة"),
    (r"`(?P<n>[^`]+)` is imported but never used", "`{n}` مستورد ولا يُستخدم أبدًا"),
    (r"`(?P<x>[^`]+)\(\)` has no timeout", "`{x}()` بلا مهلة زمنية"),
    # --------------------------------------------------------------------------- security
    (r"`(?P<n>[^`]+)` is compared with a hard-coded value", "`{n}` يُقارَن بقيمة مضمّنة في الشيفرة"),
    (r"`(?P<n>[^`]+)` is assigned a hard-coded secret value", "`{n}` يُسنَد إليه سرّ مضمّن في الشيفرة"),
    (r"A (?P<l>.+?) is embedded in the source \(`(?P<n>[^`]+)`\)",
     lambda m: f"{_TOKEN_LABELS.get(m['l'], m['l'])} مضمَّن في الشيفرة (`{m['n']}`)"),
    (r"A (?P<l>.+?) is embedded in the source", lambda m: f"{_TOKEN_LABELS.get(m['l'], m['l'])} مضمَّن في الشيفرة"),
    (r"`(?P<x>[^`]+) = True` enables debug mode", "`{x} = True` يفعّل وضع التصحيح"),
    (r"`ALLOWED_HOSTS` allows every host", "`ALLOWED_HOSTS` يسمح بجميع المضيفين"),
    (r"`(?P<x>[^`]+) = False` weakens a browser security protection", "`{x} = False` يُضعف حماية أمنية في المتصفح"),
    (r"CORS allows every origin together with credentials", "CORS يسمح بجميع الأصول مع بيانات الاعتماد"),
    (r"CORS allows every origin", "CORS يسمح بجميع الأصول"),
    (r"`check_hostname = False` disables TLS hostname verification", "`check_hostname = False` يعطّل التحقق من اسم المضيف في TLS"),
    (r"`(?P<x>.+)` disables certificate verification", "`{x}` يعطّل التحقق من الشهادة"),
    (r"`(?P<x>[^`]+)\(\)` on a constant string", "`{x}()` على نص ثابت"),
    (r"`(?P<x>[^`]+)\(\)` is called with a dynamic argument", "تُستدعى `{x}()` بوسيط ديناميكي"),
    (r"`__import__\(\)` is called with a dynamic module name", "تُستدعى `__import__()` باسم وحدة ديناميكي"),
    (r"`(?P<x>[^`]+)\(\)` runs a shell command built from variable data", "`{x}()` تشغّل أمر شِل مبنيًا من بيانات متغيّرة"),
    (r"`(?P<x>[^`]+)\(\)` runs a shell command", "`{x}()` تشغّل أمر شِل"),
    (r"`(?P<x>[^`]+)\(\.\.\., shell=True\)` with a dynamically built command", "`{x}(..., shell=True)` مع أمر مبني ديناميكيًا"),
    (r"`(?P<x>[^`]+)` uses shell=True", "`{x}` تستخدم shell=True"),
    (r"`(?P<x>[^`]+)\(\)` runs its argument through the shell", "`{x}()` تمرّر وسيطها عبر الشِل"),
    (r"SQL statement is assembled from variable data instead of bound parameters",
     "تُبنى عبارة SQL من بيانات متغيّرة بدل المعاملات المربوطة"),
    (r"`(?P<x>[^`]+)` without a safe loader can construct arbitrary Python objects",
     "`{x}` دون محمّل آمن يمكنه إنشاء كائنات بايثون اعتباطية"),
    (r"`(?P<x>[^`]+)` deserialises untrusted data", "`{x}` يُلغي تسلسل بيانات غير موثوقة"),
    (r"`(?P<x>[^`]+)` can execute code while loading data", "`{x}` قد ينفّذ شيفرة أثناء تحميل البيانات"),
    (r"`(?P<w>[^`]+)` is a weak hash and is used for a password", "`{w}` دالة تجزئة ضعيفة وتُستخدم لكلمة مرور"),
    (r"`(?P<w>[^`]+)` is a weak hash", "`{w}` دالة تجزئة ضعيفة"),
    (r"`jwt\.decode` is called with (?P<x>.+)", "تُستدعى `jwt.decode` مع {x}"),
    (r"`(?P<x>[^`]+)` is used to produce `(?P<h>[^`]+)`, which must be unpredictable",
     "تُستخدم `{x}` لتوليد `{h}` الذي يجب ألّا يكون قابلًا للتنبؤ"),
    (r"`tempfile\.mktemp\(\)` is vulnerable to race conditions", "`tempfile.mktemp()` عرضة لحالات السباق"),
    (r"`(?P<x>[^`]+)\(\)` fetches a URL taken from untrusted input", "`{x}()` تجلب عنوان URL مأخوذًا من مُدخل غير موثوق"),
    (r"`(?P<x>[^`]+)\(\)` builds a file path from untrusted input", "`{x}()` تبني مسار ملف من مُدخل غير موثوق"),
    (r"`(?P<x>[^`]+)\(\)` operates on a path that comes from a parameter", "`{x}()` تعمل على مسار قادم من وسيط"),
    (r"`(?P<x>.+)` makes the file world-writable", "`{x}` يجعل الملف قابلًا للكتابة من الجميع"),
    (r"`os\.umask\(0\)` creates world-writable files by default", "`os.umask(0)` ينشئ ملفات قابلة للكتابة من الجميع افتراضيًا"),
    (r"`(?P<x>[^`]+)\(\)` marks dynamic content as safe HTML", "`{x}()` يَسِم محتوى ديناميكيًا على أنه HTML آمن"),
    (r"`(?P<x>[^`]+)\(debug=True\)` enables the debugger / reloader", "`{x}(debug=True)` يفعّل المصحِّح وإعادة التحميل التلقائي"),
    (r"Server binds to every network interface \(0\.0\.0\.0\)", "الخادم يستمع على جميع واجهات الشبكة (0.0.0.0)"),
    # ------------------------------------------------------------------------ change-aware
    (r"`(?P<n>[^`]+)` lost protection decorator\(s\): (?P<d>.+)", "`{n}` فقد مزخرفات الحماية: {d}"),
    (r"`(?P<n>[^`]+)` no longer uses: (?P<d>.+)", "`{n}` لم يعد يستخدم: {d}"),
    (r"`(?P<n>[^`]+)` has (?P<k>\d+) fewer guard clause\(s\) than before \((?P<a>\d+) → (?P<b>\d+)\)",
     "عبارات الحراسة في `{n}` أقل بـ {k} مما كانت (من {a} إلى {b})"),
    (r"`(?P<n>[^`]+)` has (?P<k>\d+) fewer try/except block\(s\) than before \((?P<a>\d+) → (?P<b>\d+)\)",
     "كتل try/except في `{n}` أقل بـ {k} مما كانت (من {a} إلى {b})"),
    (r"Test `(?P<n>[^`]+)` has fewer assertions than before \((?P<a>\d+) → (?P<b>\d+)\)",
     "تأكيدات الاختبار `{n}` أقل من قبل (من {a} إلى {b})"),
    (r"Test `(?P<n>[^`]+)` was removed", "حُذف الاختبار `{n}`"),
    (r"Test file deleted \((?P<n>\d+) test function\(s\) gone\)", "حُذف ملف اختبار (اختفت {n} من دوال الاختبار)"),
    (r"Default of `(?P<p>[^`]+)` in `(?P<f>[^`]+)` changed from `(?P<a>[^`]*)` to `(?P<b>[^`]*)`",
     "تغيّرت القيمة الافتراضية لـ `{p}` في `{f}` من `{a}` إلى `{b}`"),
    (r"`(?P<n>[^`]+)` changed from `(?P<a>[^`]*)` to `(?P<b>[^`]*)`", "تغيّرت `{n}` من `{a}` إلى `{b}`"),
]

_COMPILED = [(re.compile(p, re.S), t) for p, t in _PATTERNS]


def to_arabic(message: str | None) -> str | None:
    """Arabic version of an engine message, or ``None`` when no template matches."""
    if not message:
        return None
    text = message.strip()
    for rx, tpl in _COMPILED:
        m = rx.fullmatch(text)
        if m:
            return tpl(m) if callable(tpl) else tpl.format(**m.groupdict())
    return None
