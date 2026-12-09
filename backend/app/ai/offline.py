"""Deterministic, evidence-based explainer used when no language model is configured (or as a fallback).

It writes the same structure the LLM does, in English or Arabic, purely from the analysis results.
"""
from __future__ import annotations

from typing import Any

from ..analysis.pyparse import module_name_for
from ..analysis.rules.catalog import RULES_BY_ID
from .schemas import ExplanationContent, ExplanationRisk

SEV_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}

CAPS = {
    "en": {
        "network": "network access", "process": "running system processes", "filesystem": "file-system access",
        "database": "database access", "dynamic_code": "dynamic code execution", "deserialization": "object deserialisation",
        "crypto": "cryptographic operations", "environment": "reading environment variables",
    },
    "ar": {
        "network": "الوصول إلى الشبكة", "process": "تشغيل عمليات النظام", "filesystem": "الوصول إلى الملفات",
        "database": "الوصول إلى قاعدة البيانات", "dynamic_code": "تنفيذ شيفرة ديناميكية", "deserialization": "إلغاء تسلسل الكائنات",
        "crypto": "عمليات التشفير", "environment": "قراءة متغيرات البيئة",
    },
}
DANGEROUS_CAPS = {"network", "process", "dynamic_code", "deserialization"}


# ----------------------------------------------------------------------- plural helpers


def en(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def ar(n: int, one: str, two: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if n == 2:
        return two
    return (few if 3 <= n <= 10 else many).format(n=n)


A_FINDING = ("مشكلة واحدة", "مشكلتان", "{n} مشكلات", "{n} مشكلة")
A_SERIOUS = ("مشكلة خطيرة واحدة", "مشكلتين خطيرتين", "{n} مشكلات خطيرة", "{n} مشكلة خطيرة")
A_WORTH = ("مشكلة تستحق الفحص", "مشكلتين تستحقان الفحص", "{n} مشكلات تستحق الفحص", "{n} مشكلة تستحق الفحص")
A_FILE = ("ملف واحد", "ملفين", "{n} ملفات", "{n} ملفًا")
A_CALL = ("موضع استدعاء أو استيراد واحد", "موضعي استدعاء أو استيراد", "{n} مواضع استدعاء أو استيراد", "{n} موضع استدعاء أو استيراد")
A_PART = ("جزء آخر", "جزأين آخرين", "{n} أجزاء أخرى", "{n} جزءًا آخر")
A_MODIFIED = ("عنصر برمجي موجود واحد", "عنصرين برمجيين موجودين", "{n} عناصر برمجية موجودة", "{n} عنصرًا برمجيًا موجودًا")


def _qual(c: dict[str, Any]) -> str:
    module, _ = module_name_for(c["file"])
    sid = c["id"]
    return sid[len(module) + 1 :] if sid.startswith(module + ".") else sid.rsplit(".", 1)[-1]


def _caller_label(b: dict[str, Any], lang: str) -> str:
    """`charge` for a function; `orders.py` (module level) for import-time failures."""
    caller = b["caller"]
    if caller.endswith(".<module>"):
        file = b["location"].rsplit(":", 1)[0]
        return f"`{file}` ({'مستوى الوحدة' if lang == 'ar' else 'module level'})"
    return f"`{caller.rsplit('.', 1)[-1]}`"


def _why(detail: str) -> str:
    """'calls `charge` and missing required argument(s): 'currency'' -> "missing required argument(s): 'currency'"."""
    out = detail.split(" and ", 1)[1] if detail.startswith("calls ") and " and " in detail else detail
    return out.rstrip(".")


def _look_at_dependents(lang: str, n: int, first: str) -> str:
    if lang == "ar":
        if n == 1:
            return f"انظر في الجزء الآخر الذي يعتمد على الشيفرة المعدّلة، وهو `{first}`."
        if n == 2:
            return f"انظر في الجزأين الآخرين اللذين يعتمدان على الشيفرة المعدّلة، بدءًا من `{first}`."
        return f"انظر في الأجزاء الأخرى ({n}) التي تعتمد على الشيفرة المعدّلة، بدءًا من `{first}`."
    if n == 1:
        return f"Look at the other part that relies on the changed code: `{first}`."
    return f"Look at the {n} other parts that rely on the changed code, starting with `{first}`."


def _short(sig: str | None, limit: int = 70) -> str:
    sig = sig or ""
    return sig if len(sig) <= limit else sig[: limit - 1] + "…"


# ------------------------------------------------------------------------------ main


def explain_offline(ctx: dict[str, Any], language: str = "en") -> ExplanationContent:
    lang = "ar" if language == "ar" else "en"
    risk = ctx.get("risk", {})
    metrics = ctx.get("metrics", {})
    recommendation = risk.get("recommendation") or "review"
    introduced = ctx.get("introduced_findings", [])
    resolved = ctx.get("resolved_findings", [])
    broken = ctx.get("broken_references", [])
    impacted = ctx.get("impacted_unchanged", [])
    symbols = ctx.get("symbol_changes", [])

    sev = lambda s: sum(1 for f in introduced if f["severity"] == s)  # noqa: E731
    n_crit, n_high, n_med = sev("critical"), sev("high"), sev("medium")
    n_serious = n_crit + n_high
    n_broken = len(broken) or metrics.get("broken_count") or 0
    n_resolved = metrics.get("findings_resolved") or len(resolved)
    n_intro = metrics.get("findings_introduced") or len(introduced)
    n_impacted = metrics.get("impacted_count") or len(impacted)

    return ExplanationContent(
        headline=_headline(lang, recommendation, n_broken, n_serious, n_med, n_resolved),
        summary=_summary(lang, recommendation, metrics, n_intro, n_crit, n_high, n_med, n_broken, n_impacted, n_resolved),
        what_changed=_what_changed(lang, symbols, ctx),
        risks=_risks(lang, broken, introduced, ctx),
        review_checklist=_checklist(lang, broken, introduced, impacted),
        suggested_tests=_tests(lang, broken, introduced, impacted, symbols),
        recommendation=recommendation,
        confidence_note=_confidence(lang),
    )


# ---------------------------------------------------------------------------- headline


def _headline(lang: str, rec: str, n_broken: int, n_serious: int, n_med: int, n_resolved: int) -> str:
    if lang == "ar":
        lead = {
            "block": "تغيير حرج — لا تدمجه بعد",
            "careful_review": "تغيير عالي الخطورة — راجعه بعناية",
            "review": "يحتاج إلى مراجعة",
            "approve": "يبدو آمنًا للدمج",
        }[rec]
        if n_broken:
            reason = f"ستتعطل {ar(n_broken, *A_CALL)}"
        elif n_serious:
            reason = "يُدخل " + ar(n_serious, *A_SERIOUS)
        elif n_med:
            reason = "يُدخل " + ar(n_med, *A_WORTH)
        else:
            reason = "لم تُكتشف مشكلات جديدة"
            if n_resolved:
                reason += " ويُعالج " + ar(n_resolved, *A_FINDING) + " قائمة سابقًا"
        return f"{lead}: {reason}."
    lead = {
        "block": "Critical change — do not merge yet",
        "careful_review": "High-risk change — review carefully",
        "review": "Needs a review",
        "approve": "Looks safe to merge",
    }[rec]
    if n_broken:
        reason = f"{en(n_broken, 'call or import', 'calls or imports')} will break"
    elif n_serious:
        reason = f"it introduces {en(n_serious, 'serious issue')}"
    elif n_med:
        reason = f"it introduces {en(n_med, 'issue')} worth checking"
    else:
        reason = "no new problems were found"
        if n_resolved:
            reason += f" and it fixes {en(n_resolved, 'existing issue')}"
    return f"{lead}: {reason}."


# ----------------------------------------------------------------------------- summary


def _summary(lang, rec, m, n_intro, n_crit, n_high, n_med, n_broken, n_impacted, n_resolved) -> str:
    files, la, lr = m.get("files_changed") or 0, m.get("lines_added") or 0, m.get("lines_removed") or 0
    sm, sa, sr = m.get("symbols_modified") or 0, m.get("symbols_added") or 0, m.get("symbols_removed") or 0
    parts: list[str] = []
    if lang == "ar":
        if sm + sa + sr == 0:
            parts.append(
                f"يمسّ التغيير {ar(files, *A_FILE)} (+{la}/−{lr} سطرًا) لكن لم تتغير أي دالة أو فئة أو ثابت من حيث السلوك — "
                "يبدو أنه تنسيق أو تعليقات أو توثيق فقط."
            )
        else:
            bits = []
            if sm:
                bits.append(f"عُدّل {ar(sm, *A_MODIFIED)}")
            if sa:
                bits.append(f"أُضيف {sa}")
            if sr:
                bits.append(f"حُذف {sr}")
            parts.append(f"يمسّ التغيير {ar(files, *A_FILE)} (+{la}/−{lr} سطرًا): " + "، و".join(bits) + ".")
        if n_intro:
            detail = [f"{n} {name}" for n, name in ((n_crit, "حرجة"), (n_high, "عالية"), (n_med, "متوسطة")) if n]
            tail = f" ({'، '.join(detail)})" if detail else ""
            parts.append(f"وجد الفحص {ar(n_intro, *A_FINDING)} جديدة{tail}.")
        else:
            parts.append("لم يجد الفحص مشكلات جديدة.")
        if n_resolved:
            parts[-1] += f" كما يعالج التغيير {ar(n_resolved, *A_FINDING)} كانت موجودة قبله."
        if n_broken:
            parts.append(f"لن يعمل {ar(n_broken, *A_CALL)} بعد الآن مع الشيفرة الجديدة وسيفشل أثناء التشغيل.")
        elif n_impacted:
            parts.append(f"يعتمد {ar(n_impacted, *A_PART)} في الشيفرة على ما تغيّر ويستحق نظرة سريعة.")
        parts.append(
            {
                "block": "لا أنصح بدمجه قبل إصلاح المشكلات المذكورة.",
                "careful_review": "راجعه بعناية قبل الدمج.",
                "review": "تكفي مراجعة عادية مع التركيز على النقاط أدناه.",
                "approve": "ينبغي أن يكون آمنًا للدمج بعد نظرة سريعة.",
            }[rec]
        )
        return " ".join(parts)

    if sm + sa + sr == 0:
        parts.append(
            f"The change touches {en(files, 'file')} (+{la}/−{lr} lines) but no function, class or constant changed in behaviour — "
            "it looks like formatting, comments or documentation only."
        )
    else:
        bits = []
        if sm:
            bits.append(f"{en(sm, 'existing definition')} modified")
        if sa:
            bits.append(f"{sa} added")
        if sr:
            bits.append(f"{sr} removed")
        parts.append(f"The change touches {en(files, 'file')} (+{la}/−{lr} lines): " + ", ".join(bits) + ".")
    if n_intro:
        detail = [f"{n} {name}" for n, name in ((n_crit, "critical"), (n_high, "high"), (n_med, "medium")) if n]
        tail = f" ({', '.join(detail)})" if detail else ""
        parts.append(f"The scan found {en(n_intro, 'new issue')}{tail}.")
    else:
        parts.append("The scan found no new issues.")
    if n_resolved:
        parts[-1] += f" The change also resolves {en(n_resolved, 'issue')} that existed before."
    if n_broken:
        parts.append(f"{en(n_broken, 'existing call or import', 'existing calls or imports')} no longer match the new code and will fail at runtime.")
    elif n_impacted:
        parts.append(f"{en(n_impacted, 'other part')} of the code depend on what changed and deserve a quick look.")
    parts.append(
        {
            "block": "I would not merge this before the problems above are fixed.",
            "careful_review": "Review it carefully before merging.",
            "review": "A normal review should be enough, focusing on the points below.",
            "approve": "It should be safe to merge after a quick look.",
        }[rec]
    )
    return " ".join(parts)


# ------------------------------------------------------------------------ what changed


def _what_changed(lang: str, symbols: list[dict[str, Any]], ctx: dict[str, Any]) -> list[str]:
    caps = CAPS[lang]
    order = {"removed": 0, "renamed": 1, "modified": 2, "added": 3}

    def key(c: dict[str, Any]):
        return (0 if c.get("breaking_signature") else 1, order.get(c["status"], 4), -len(c.get("changes", [])))

    out: list[str] = []
    for c in sorted(symbols, key=key)[:6]:
        name = f"`{_qual(c)}`"
        st, ch = c["status"], c.get("changes", [])
        if c["kind"] == "module":
            out.append(f"{name}: top-level code changed." if lang == "en" else f"{name}: تغيّرت الشيفرة العليا للملف.")
            continue
        if st == "removed":
            out.append(f"{name} was removed." if lang == "en" else f"حُذف {name}.")
        elif st == "renamed":
            old = f"`{c['renamed_from'].rsplit('.', 1)[-1]}`" if c.get("renamed_from") else "?"
            out.append(f"{old} was renamed to {name}." if lang == "en" else f"أُعيدت تسمية {old} إلى {name}.")
        elif st == "added":
            extra = ", ".join(caps.get(x, x) for x in c.get("capabilities_added", []))
            if lang == "en":
                out.append(f"{name} was added" + (f" (uses {extra})." if extra else "."))
            else:
                out.append(f"أُضيف {name}" + (f" (يستخدم: {extra})." if extra else "."))
        else:
            bits: list[str] = []
            if "signature" in ch:
                before, after = _short(c.get("signature_before")), _short(c.get("signature_after"))
                if lang == "en":
                    bits.append(f"signature changed from `{before}` to `{after}`" + (" — existing callers may break" if c.get("breaking_signature") else " (backwards compatible)"))
                else:
                    bits.append(f"تغيّر التوقيع من `{before}` إلى `{after}`" + (" — قد تتعطل الاستدعاءات الحالية" if c.get("breaking_signature") else " (متوافق مع السابق)"))
            if "value" in ch:
                a, b = c.get("signature_before"), c.get("signature_after")
                bits.append(f"value changed from `{a}` to `{b}`" if lang == "en" else f"تغيّرت القيمة من `{a}` إلى `{b}`")
            if "decorators" in ch:
                bits.append("decorators changed" if lang == "en" else "تغيّرت المزخرفات (decorators)")
            if "bases" in ch:
                bits.append("base classes changed" if lang == "en" else "تغيّرت الفئات الأساسية")
            if "body" in ch:
                bits.append("implementation changed" if lang == "en" else "تغيّر التنفيذ")
            if not bits:
                bits.append("changed" if lang == "en" else "تغيّر")
            out.append(f"{name}: " + ("; ".join(bits) if lang == "en" else "، ".join(bits)) + ".")
    for dep in ctx.get("new_dependencies", [])[:2]:
        out.append(f"New third-party dependency: `{dep}`." if lang == "en" else f"اعتمادية خارجية جديدة: `{dep}`.")
    for cap, syms in list(ctx.get("capabilities_added", {}).items())[:2]:
        if cap in DANGEROUS_CAPS:
            first = syms[0].rsplit(".", 1)[-1]
            out.append(
                f"The change adds {caps.get(cap, cap)} (e.g. in `{first}`)." if lang == "en"
                else f"يضيف التغيير {caps.get(cap, cap)} (مثلًا في `{first}`)."
            )
    if not out:
        out.append(
            "No behavioural change was detected — only formatting, comments or documentation moved." if lang == "en"
            else "لم يُكتشف أي تغيير في السلوك — تغيّر التنسيق أو التعليقات أو التوثيق فقط."
        )
    return out[:8]


# --------------------------------------------------------------------------- risks


def _risks(lang: str, broken: list[dict], introduced: list[dict], ctx: dict[str, Any]) -> list[ExplanationRisk]:
    risks: list[ExplanationRisk] = []
    for b in broken[:3]:
        removed = b["kind"] == "removed_symbol"
        target = f"`{b.get('target', '?').rsplit('.', 1)[-1]}`"
        caller = _caller_label(b, lang)
        if lang == "ar":
            title = "رمز محذوف ما زال مُشارًا إليه" if removed else "مستدعٍ لم يعد يطابق التوقيع الجديد"
            detail = (
                f"{caller} ما زال يشير إلى {target} الذي لم يعد موجودًا، وسيفشل عند التشغيل."
                if removed else f"{caller} يستدعي {target} بطريقة لا تطابق توقيعه الجديد، وسيسبب TypeError."
            )
        else:
            title = "A removed symbol is still referenced" if removed else "A caller no longer matches the new signature"
            detail = (
                f"{caller} still refers to {target}, which no longer exists, and will fail at runtime."
                if removed else f"{caller} calls {target} in a way the new signature rejects ({_why(b['detail'])}); this raises TypeError at runtime."
            )
        risks.append(ExplanationRisk(title=title, detail=detail, severity="critical" if removed else "high", location=b["location"]))

    skip = {"CG-C004", "CG-C005"}
    grouped: dict[str, list[dict]] = {}
    for f in introduced:
        if f["rule"] not in skip:
            grouped.setdefault(f["rule"], []).append(f)
    ordered = sorted(grouped.values(), key=lambda fs: (-max(SEV_RANK[f["severity"]] for f in fs), -len(fs)))
    for fs in ordered:
        if len(risks) >= 6:
            break
        top = max(fs, key=lambda f: SEV_RANK[f["severity"]])
        meta = RULES_BY_ID.get(top["rule"])
        if lang == "ar":
            title = (meta.title_ar if meta else top["title"]) + (f" (×{len(fs)})" if len(fs) > 1 else "")
            detail = (meta.description_ar if meta else top["message"])
        else:
            title = top["title"] + (f" (×{len(fs)})" if len(fs) > 1 else "")
            detail = f"{top['message']}." if not top["message"].endswith(".") else top["message"]
            if meta:
                detail += f" {meta.description}"
        risks.append(ExplanationRisk(title=title, detail=detail, severity=top["severity"], location=top["location"]))

    caps = CAPS[lang]
    for cap, syms in ctx.get("capabilities_added", {}).items():
        if len(risks) >= 6:
            break
        if cap in DANGEROUS_CAPS:
            first = syms[0].rsplit(".", 1)[-1]
            if lang == "ar":
                risks.append(ExplanationRisk(
                    title=f"قدرة جديدة: {caps[cap]}",
                    detail=f"أضاف التغيير {caps[cap]} في `{first}`. تأكد من التحقق من المُدخلات ومعالجة الأعطال.",
                    severity="medium", location=syms[0],
                ))
            else:
                risks.append(ExplanationRisk(
                    title=f"New capability: {caps[cap]}",
                    detail=f"The change adds {caps[cap]} in `{first}`. Check that inputs are validated and failures are handled.",
                    severity="medium", location=syms[0],
                ))
    return risks[:6]


# ------------------------------------------------------------------------ checklist


def _checklist(lang: str, broken: list[dict], introduced: list[dict], impacted: list[dict]) -> list[str]:
    items: list[str] = []
    for b in broken[:3]:
        caller = _caller_label(b, lang)
        target = b.get("target", "?").rsplit(".", 1)[-1]
        if lang == "ar":
            items.append(f"أصلح {caller} ({b['location']}) ليتوافق مع `{target}` الحالي — أو أعد التوقيع/الرمز القديم.")
        else:
            items.append(f"Fix {caller} ({b['location']}) so it matches the current `{target}` — or restore the old signature/symbol.")
    seen: set[str] = set()
    for f in sorted(introduced, key=lambda f: -SEV_RANK[f["severity"]]):
        if f["rule"] in seen or f["rule"] in ("CG-C004", "CG-C005") or len(items) >= 6:
            continue
        seen.add(f["rule"])
        meta = RULES_BY_ID.get(f["rule"])
        if not meta:
            continue
        items.append(f"{f['location']}: {meta.remediation_ar if lang == 'ar' else meta.remediation}")
    if impacted:
        items.append(_look_at_dependents(lang, len(impacted), impacted[0]["symbol"].rsplit(".", 1)[-1]))
    items.append(
        "شغّل مجموعة الاختبارات كاملة وأي مدقق أنواع قبل الدمج." if lang == "ar"
        else "Run the full test suite and your type checker before merging."
    )
    return items[:7]


# ------------------------------------------------------------------------- tests


def _tests(lang: str, broken: list[dict], introduced: list[dict], impacted: list[dict], symbols: list[dict]) -> list[str]:
    rules = {f["rule"] for f in introduced}
    out: list[str] = []
    sig = next((b for b in broken if b["kind"] == "signature_mismatch"), None)
    if sig:
        t = sig.get("target", "?").rsplit(".", 1)[-1]
        out.append(f"Add a test for every caller of `{t}` using its new signature." if lang == "en" else f"أضف اختبارًا لكل مستدعٍ لـ `{t}` باستخدام توقيعه الجديد.")
    if rules & {"CG-C001"}:
        out.append("Add a test that an unauthenticated or non-admin request is still refused." if lang == "en" else "أضف اختبارًا يتأكد أن الطلب غير المصادَق أو لغير المشرف ما زال يُرفض.")
    if rules & {"CG-C002"}:
        out.append("Add negative tests proving invalid inputs are still rejected." if lang == "en" else "أضف اختبارات سلبية تثبت أن المُدخلات غير الصالحة ما زالت تُرفض.")
    if rules & {"CG-C003"}:
        out.append("Test how failures from the dependency (timeouts, 5xx, bad payloads) now behave." if lang == "en" else "اختبر سلوك أعطال الاعتماد الخارجي (انتهاء المهلة، أخطاء 5xx، بيانات تالفة) الآن.")
    if rules & {"CG-C007"}:
        out.append("Restore or replace the removed tests before merging." if lang == "en" else "أعد الاختبارات المحذوفة أو استبدلها قبل الدمج.")
    sec = next((f for f in introduced if f["rule"].startswith("CG-S")), None)
    if sec:
        sym = (sec.get("symbol") or "the affected code").rsplit(".", 1)[-1]
        out.append(
            f"Add a regression test for `{sym}` with hostile input (quotes, `../`, shell metacharacters)." if lang == "en"
            else f"أضف اختبار انحدار لـ `{sym}` بمُدخلات خبيثة (علامات اقتباس، `../`، رموز شِل)."
        )
    if impacted:
        files = sorted({i["location"].rsplit(":", 1)[0] for i in impacted})[:3]
        out.append(
            f"Run the tests of the dependent modules: {', '.join(files)}." if lang == "en"
            else f"شغّل اختبارات الوحدات المعتمدة: {', '.join(files)}."
        )
    if not out:
        out.append("Run the existing test suite." if lang == "en" else "شغّل مجموعة الاختبارات الحالية.")
        if symbols:
            out.append("Add a test that covers the new behaviour." if lang == "en" else "أضف اختبارًا يغطي السلوك الجديد.")
    return out[:5]


def _confidence(lang: str) -> str:
    if lang == "ar":
        return (
            "أُنشئ هذا الشرح محليًا من نتائج التحليل الساكن (دون نموذج لغوي). تُحلَّل العلاقات بشكل ساكن، "
            "لذلك قد يفوتها السلوك الديناميكي (getattr، الانعكاس، التعديل أثناء التشغيل)."
        )
    return (
        "Generated offline from the static analysis results (no language model was used). Relationships are resolved "
        "statically, so dynamic behaviour (getattr, reflection, monkey-patching) can be missed."
    )
