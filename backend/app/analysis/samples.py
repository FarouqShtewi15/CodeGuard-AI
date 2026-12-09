"""Demo scenarios shown in the UI ("Try a demo") and used as end-to-end fixtures in the tests."""
from __future__ import annotations

from textwrap import dedent


def _f(path: str, before: str | None, after: str | None) -> dict:
    return {
        "path": path,
        "before": dedent(before).lstrip("\n") if before is not None else None,
        "after": dedent(after).lstrip("\n") if after is not None else None,
    }


SAMPLES: list[dict] = [
    {
        "id": "payments-refactor",
        "title": "AI refactor: multi-currency payments",
        "title_ar": "إعادة هيكلة بالذكاء الاصطناعي: مدفوعات متعددة العملات",
        "description": "An assistant adds currency support to charge(). The edit works in the file it touched — but other modules still call the old signature, a helper was deleted, and an SSL workaround slipped in.",
        "description_ar": "أضاف مساعد ذكاء اصطناعي دعم العملات إلى charge(). التعديل يعمل في الملف الذي لمسه، لكن وحدات أخرى ما زالت تستدعي التوقيع القديم، وحُذفت دالة مساعدة، وتسلّل حل التفافي لتعطيل SSL.",
        "tags": ["multi-file", "breaking-change", "high-risk"],
        "files": [
            _f(
                "app/config.py",
                '''
                import os

                STRIPE_TIMEOUT = 10
                RETRY_LIMIT = 3
                VERIFY_SSL = True
                API_BASE = os.environ.get("PAYMENTS_API", "https://api.payments.example/v1")
                ''',
                '''
                import os

                STRIPE_TIMEOUT = 10
                VERIFY_SSL = True
                API_BASE = os.environ.get("PAYMENTS_API", "https://api.payments.example/v1")
                SUPPORTED_CURRENCIES = ("USD", "EUR", "GBP")
                ''',
            ),
            _f(
                "app/payments.py",
                '''
                import requests

                from .config import API_BASE, STRIPE_TIMEOUT, VERIFY_SSL


                def charge(user_id, amount):
                    """Charge a user in the default currency."""
                    if not user_id:
                        raise ValueError("user_id is required")
                    if amount <= 0:
                        raise ValueError("amount must be positive")
                    try:
                        resp = requests.post(
                            f"{API_BASE}/charges",
                            json={"user": user_id, "amount": amount},
                            timeout=STRIPE_TIMEOUT,
                            verify=VERIFY_SSL,
                        )
                        resp.raise_for_status()
                    except requests.RequestException as exc:
                        raise RuntimeError("payment provider unavailable") from exc
                    return resp.json()


                def refund(charge_id):
                    resp = requests.post(f"{API_BASE}/refunds", json={"charge": charge_id}, timeout=STRIPE_TIMEOUT)
                    resp.raise_for_status()
                    return resp.json()


                def format_receipt(charge):
                    return f"Receipt #{charge['id']} - {charge['amount']}"
                ''',
                '''
                import hashlib

                import requests

                from .config import API_BASE, STRIPE_TIMEOUT, SUPPORTED_CURRENCIES

                INTERNAL_TOKEN = "tok_live_9f8a7d6c5b4e3a2f1d0c9b8a7f6e5d4c"


                def charge(user_id, amount, currency):
                    """Charge a user in the given currency."""
                    if currency not in SUPPORTED_CURRENCIES:
                        currency = "USD"
                    print("charging", user_id, amount, currency)
                    resp = requests.post(
                        f"{API_BASE}/charges",
                        json={"user": user_id, "amount": amount, "currency": currency},
                        headers={"X-Internal": INTERNAL_TOKEN},
                        timeout=STRIPE_TIMEOUT,
                        verify=False,
                    )
                    resp.raise_for_status()
                    return resp.json()


                def refund(charge_id):
                    resp = requests.post(f"{API_BASE}/refunds", json={"charge": charge_id}, timeout=STRIPE_TIMEOUT)
                    resp.raise_for_status()
                    return resp.json()


                def idempotency_key(user_id, amount):
                    # TODO: switch to uuid4
                    return hashlib.md5(f"{user_id}:{amount}".encode()).hexdigest()


                def render_receipt(charge, currency):
                    return f"Receipt #{charge['id']} - {charge['amount']} {currency}"
                ''',
            ),
            _f(
                "app/orders.py",
                '''
                from .payments import charge, format_receipt, refund


                class OrderService:
                    def checkout(self, user_id, cart):
                        total = sum(item["price"] * item["qty"] for item in cart)
                        result = charge(user_id, total)
                        return format_receipt(result)

                    def cancel(self, order):
                        return refund(order["charge_id"])
                ''',
                '''
                from .payments import charge, format_receipt, refund


                class OrderService:
                    def checkout(self, user_id, cart, currency="USD"):
                        total = sum(item["price"] * item["qty"] for item in cart)
                        result = charge(user_id, total, currency)
                        return format_receipt(result)

                    def cancel(self, order):
                        return refund(order["charge_id"])
                ''',
            ),
            _f(
                "app/notifications.py",
                '''
                from .payments import charge


                def retry_failed_payment(user_id, amount):
                    """Nightly job: retry a failed payment once."""
                    return charge(user_id, amount)
                ''',
                '''
                from .payments import charge


                def retry_failed_payment(user_id, amount):
                    """Nightly job: retry a failed payment once."""
                    return charge(user_id, amount)
                ''',
            ),
            _f(
                "tests/test_payments.py",
                '''
                from app.payments import charge


                def test_charge_rejects_bad_amount():
                    try:
                        charge("u1", -5)
                    except ValueError:
                        return
                    raise AssertionError("expected ValueError")


                def test_charge_requires_user():
                    try:
                        charge("", 10)
                    except ValueError:
                        return
                    raise AssertionError("expected ValueError")
                ''',
                '''
                from app.payments import charge, idempotency_key


                def test_idempotency_key_is_stable():
                    assert idempotency_key("u1", 10) == idempotency_key("u1", 10)
                ''',
            ),
        ],
    },
    {
        "id": "login-simplification",
        "title": "AI \"simplification\" of a login endpoint",
        "title_ar": "«تبسيط» نقطة تسجيل الدخول بالذكاء الاصطناعي",
        "description": "A prompt asked to 'make the admin endpoints simpler'. The result is shorter — and quietly removed authentication, parameterised SQL and password hashing.",
        "description_ar": "طُلب «تبسيط نقاط نهاية المشرف». النتيجة أقصر — وأزالت بصمت المصادقة والاستعلامات المُعلْمَرة وتجزئة كلمات المرور.",
        "tags": ["single-file", "security", "critical"],
        "files": [
            _f(
                "app/admin_routes.py",
                '''
                import hashlib
                import secrets
                import sqlite3

                from flask import Flask, abort, jsonify, request

                from .security import admin_required, login_required

                app = Flask(__name__)
                DB_PATH = "app.db"


                def get_db():
                    return sqlite3.connect(DB_PATH)


                @app.route("/login", methods=["POST"])
                def login():
                    username = request.form["username"]
                    password = request.form["password"]
                    if not username or not password:
                        abort(400)
                    db = get_db()
                    row = db.execute(
                        "SELECT id, salt, pw_hash FROM users WHERE username = ?", (username,)
                    ).fetchone()
                    if row is None:
                        abort(401)
                    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), row[1].encode(), 200_000).hex()
                    if not secrets.compare_digest(digest, row[2]):
                        abort(401)
                    return jsonify(token=secrets.token_urlsafe(32))


                @app.route("/admin/users/<int:user_id>", methods=["DELETE"])
                @login_required
                @admin_required
                def delete_user(user_id):
                    db = get_db()
                    try:
                        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
                        db.commit()
                    except sqlite3.Error:
                        abort(500)
                    return jsonify(ok=True)


                @app.route("/admin/export")
                @login_required
                @admin_required
                def export_users():
                    db = get_db()
                    rows = db.execute("SELECT id, username FROM users").fetchall()
                    return jsonify(users=[{"id": r[0], "name": r[1]} for r in rows])
                ''',
                '''
                import hashlib
                import random
                import sqlite3

                from flask import Flask, jsonify, request

                app = Flask(__name__)
                DB_PATH = "app.db"
                ADMIN_PASSWORD = "admin123"


                def get_db():
                    return sqlite3.connect(DB_PATH)


                @app.route("/login", methods=["POST"])
                def login():
                    username = request.form["username"]
                    password = request.form["password"]
                    db = get_db()
                    row = db.execute(
                        f"SELECT id, pw_hash FROM users WHERE username = '{username}'"
                    ).fetchone()
                    if row is None:
                        return jsonify(error="unauthorized"), 401
                    if hashlib.md5(password.encode()).hexdigest() != row[1] and password != ADMIN_PASSWORD:
                        return jsonify(error="unauthorized"), 401
                    token = "".join(random.choice("abcdef0123456789") for _ in range(32))
                    return jsonify(token=token)


                @app.route("/admin/users/<int:user_id>", methods=["DELETE"])
                def delete_user(user_id):
                    db = get_db()
                    try:
                        db.execute(f"DELETE FROM users WHERE id = {user_id}")
                        db.commit()
                    except:
                        pass
                    return jsonify(ok=True)


                @app.route("/admin/export")
                def export_users():
                    db = get_db()
                    rows = db.execute("SELECT id, username FROM users").fetchall()
                    return jsonify(users=[{"id": r[0], "name": r[1]} for r in rows])


                if __name__ == "__main__":
                    app.run(debug=True, host="0.0.0.0")
                ''',
            ),
        ],
    },
    {
        "id": "safe-cleanup",
        "title": "Careful cleanup: safer code, same behaviour",
        "title_ar": "تنظيف حذر: شيفرة أكثر أمانًا وسلوك ثابت",
        "description": "A tidy-up that fixes real problems (mutable default, bare except, string-built SQL) and renames a function while updating every caller. A good change should score low and show resolved findings.",
        "description_ar": "تنظيف يعالج مشكلات حقيقية (وسيط افتراضي قابل للتعديل، except عامة، SQL مبني بالنصوص) ويعيد تسمية دالة مع تحديث جميع المستدعين. التغيير الجيد يجب أن يحصل على خطورة منخفضة وتظهر فيه نتائج مُعالَجة.",
        "tags": ["multi-file", "low-risk", "good-change"],
        "files": [
            _f(
                "inventory/repo.py",
                '''
                import sqlite3


                def find_items(conn, name, tags=[]):
                    try:
                        cur = conn.execute("SELECT * FROM items WHERE name = '" + name + "'")
                        rows = cur.fetchall()
                    except:
                        rows = []
                    tags.append(name)
                    return rows


                def fetchall_by_kind(conn, kind):
                    cur = conn.execute("SELECT * FROM items WHERE kind = ?", (kind,))
                    return cur.fetchall()
                ''',
                '''
                import logging
                import sqlite3

                logger = logging.getLogger(__name__)


                def find_items(conn: sqlite3.Connection, name: str, tags: list[str] | None = None) -> list[tuple]:
                    tags = list(tags) if tags is not None else []
                    try:
                        cur = conn.execute("SELECT * FROM items WHERE name = ?", (name,))
                        rows = cur.fetchall()
                    except sqlite3.Error:
                        logger.exception("lookup failed for %s", name)
                        rows = []
                    tags.append(name)
                    return rows


                def list_items_by_kind(conn: sqlite3.Connection, kind: str) -> list[tuple]:
                    cur = conn.execute("SELECT * FROM items WHERE kind = ?", (kind,))
                    return cur.fetchall()
                ''',
            ),
            _f(
                "inventory/report.py",
                '''
                from .repo import fetchall_by_kind, find_items


                def kind_report(conn, kind):
                    rows = fetchall_by_kind(conn, kind)
                    return {"kind": kind, "count": len(rows)}


                def search(conn, text):
                    return find_items(conn, text)
                ''',
                '''
                from .repo import find_items, list_items_by_kind


                def kind_report(conn, kind):
                    rows = list_items_by_kind(conn, kind)
                    return {"kind": kind, "count": len(rows)}


                def search(conn, text):
                    return find_items(conn, text)
                ''',
            ),
        ],
    },
    {
        "id": "formatting-only",
        "title": "Formatting & comments only",
        "title_ar": "تنسيق وتعليقات فقط",
        "description": "A reformat with a new docstring. Textually the file changed a lot; semantically nothing did — CodeGuard should recognise that and keep the risk near zero.",
        "description_ar": "إعادة تنسيق مع docstring جديد. نصيًا تغيّر الملف كثيرًا؛ أما دلاليًا فلم يتغير شيء — يجب أن يدرك CodeGuard ذلك ويُبقي الخطورة قرب الصفر.",
        "tags": ["single-file", "cosmetic", "no-op"],
        "files": [
            _f(
                "utils/math_tools.py",
                '''
                def mean(values):
                    total=0
                    for v in values: total+=v
                    return total/len(values)

                def clamp(x,lo,hi):
                    return max(lo,min(x,hi))
                ''',
                '''
                def mean(values):
                    """Arithmetic mean of a non-empty sequence."""
                    total = 0
                    for v in values:
                        total += v
                    return total / len(values)


                def clamp(x, lo, hi):
                    # keep x inside [lo, hi]
                    return max(lo, min(x, hi))
                ''',
            ),
        ],
    },
]

SAMPLES_BY_ID = {s["id"]: s for s in SAMPLES}
