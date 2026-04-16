"""
ClaudeTool 验证服务器
提供 activate / verify / heartbeat 接口，兼容原始客户端协议。
"""

import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
from functools import wraps

from flask import Flask, request, jsonify, g, render_template, redirect, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("CT_SESSION_SECRET", "ct-session-secret-change-me")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ───── 配置 ─────
DB_PATH = os.environ.get("CT_DB_PATH", os.path.join(os.path.dirname(__file__), "licenses.db"))
HMAC_SECRET = "CT_HMAC_2024_ClientSecretKey"
ADMIN_TOKEN = os.environ.get("CT_ADMIN_TOKEN", "change-me-in-production")
ADMIN_USER = os.environ.get("CT_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("CT_ADMIN_PASS", "admin123")
TIMESTAMP_TOLERANCE_MS = 300_000  # 5 分钟防重放


# ───── 数据库连接 ─────
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ───── HMAC 签名验证 ─────
def verify_hmac(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        ts = request.headers.get("X-Timestamp", "")
        nonce = request.headers.get("X-Nonce", "")
        sig = request.headers.get("X-Signature", "")
        body = request.get_data(as_text=True)

        if not all([ts, nonce, sig]):
            return jsonify({"code": 403, "message": "缺少签名头"}), 403

        # 防重放
        try:
            req_time = int(ts)
            now_ms = int(time.time() * 1000)
            if abs(now_ms - req_time) > TIMESTAMP_TOLERANCE_MS:
                return jsonify({"code": 403, "message": "请求已过期"}), 403
        except ValueError:
            return jsonify({"code": 403, "message": "时间戳无效"}), 403

        payload = f"{ts}{nonce}{body}"
        expected = hmac.new(
            HMAC_SECRET.encode(), payload.encode(), hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected, sig):
            return jsonify({"code": 403, "message": "签名验证失败"}), 403

        return f(*args, **kwargs)
    return wrapper


# ───── Admin Token 验证 ─────
def require_admin(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token or token != ADMIN_TOKEN:
            return jsonify({"code": 403, "message": "管理员令牌无效"}), 403
        return f(*args, **kwargs)
    return wrapper


# ───── 数据库初始化 ─────
def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS licenses (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            license_code  TEXT    UNIQUE NOT NULL,
            activation_id TEXT,
            expires_at    INTEGER NOT NULL,
            license_type  TEXT    DEFAULT 'month',
            max_devices   INTEGER DEFAULT 1,
            is_revoked    INTEGER DEFAULT 0,
            note          TEXT    DEFAULT '',
            created_at    INTEGER NOT NULL,
            status        TEXT    DEFAULT 'unsold',
            sold_at       INTEGER,
            platform      TEXT    DEFAULT '',
            duration_days INTEGER DEFAULT 30
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS activations (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            license_id    INTEGER NOT NULL,
            machine_id    TEXT    NOT NULL,
            machine_name  TEXT,
            activated_at  INTEGER NOT NULL,
            FOREIGN KEY (license_id) REFERENCES licenses(id)
        )
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_act_machine
        ON activations(machine_id)
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_act_license
        ON activations(license_id)
    """)
    db.commit()
    db.close()
    logger.info(f"Database initialized: {DB_PATH}")


# ───── 数据库查询辅助 ─────
def find_license_by_code(code):
    row = get_db().execute(
        "SELECT * FROM licenses WHERE license_code = ?", (code,)
    ).fetchone()
    return dict(row) if row else None


def find_license_by_machine(machine_id):
    """通过 activations 表查找机器绑定的最新有效许可"""
    row = get_db().execute(
        "SELECT l.* FROM licenses l "
        "JOIN activations a ON a.license_id = l.id "
        "WHERE a.machine_id = ? AND l.is_revoked = 0 "
        "ORDER BY l.expires_at DESC LIMIT 1",
        (machine_id,),
    ).fetchone()
    return dict(row) if row else None


def count_device_activations(license_id):
    row = get_db().execute(
        "SELECT COUNT(*) as cnt FROM activations WHERE license_id = ?",
        (license_id,),
    ).fetchone()
    return row["cnt"] if row else 0


# ═══════ API 端点 ═══════

@app.route("/api/client/activate", methods=["POST"])
@verify_hmac
def api_activate():
    """激活授权码，绑定到机器"""
    body = request.get_json(silent=True) or {}
    code = body.get("code", "").strip()
    machine_id = body.get("machineId", "").strip()
    machine_name = body.get("machineName", "")

    if not code or not machine_id:
        return jsonify({"code": 400, "message": "缺少 code 或 machineId"})

    lic = find_license_by_code(code)
    if not lic:
        return jsonify({"code": 401, "message": "无效的授权码"})

    if lic["is_revoked"]:
        return jsonify({"code": 401, "message": "授权码已被收回"})

    now_ms = int(time.time() * 1000)
    # 未售状态的过期时间在绑定设备时才重新计算，跳过过期检查
    if lic["status"] != "unsold" and lic["expires_at"] < now_ms:
        return jsonify({"code": 401, "message": "授权码已过期"})

    db = get_db()
    # 检查该设备是否已绑定此许可
    existing = db.execute(
        "SELECT id FROM activations WHERE license_id = ? AND machine_id = ?",
        (lic["id"], machine_id),
    ).fetchone()

    if not existing:
        # 检查设备数限制
        count = count_device_activations(lic["id"])
        if count >= lic["max_devices"]:
            return jsonify({"code": 401, "message": f"设备数已达上限 ({lic['max_devices']})"})

        db.execute(
            "INSERT INTO activations (license_id, machine_id, machine_name, activated_at) "
            "VALUES (?, ?, ?, ?)",
            (lic["id"], machine_id, machine_name, now_ms),
        )
        # 未售的授权码首次绑定设备后自动变为已售出
        # 同时从绑定时间重新计算过期时间
        if lic["status"] == "unsold":
            duration = lic["duration_days"] or 30
            new_expires = now_ms + duration * 86400000
            db.execute(
                "UPDATE licenses SET status = 'sold', sold_at = ?, "
                "expires_at = ? WHERE id = ?",
                (now_ms, new_expires, lic["id"]),
            )
        db.commit()

    return jsonify({
        "code": 200,
        "data": {
            "activationId": lic["activation_id"],
            "expiresAt": lic["expires_at"],
            "licenseType": lic["license_type"],
        },
    })


@app.route("/api/client/verify", methods=["POST"])
@verify_hmac
def api_verify():
    """验证机器许可状态"""
    body = request.get_json(silent=True) or {}
    machine_id = body.get("machineId", "").strip()

    if not machine_id:
        return jsonify({"code": 400, "message": "缺少 machineId"})

    lic = find_license_by_machine(machine_id)
    if not lic:
        return jsonify({"code": 401, "message": "未激活"})

    now_ms = int(time.time() * 1000)
    if lic["expires_at"] < now_ms:
        return jsonify({"code": 401, "message": "许可已过期"})

    remaining_ms = lic["expires_at"] - now_ms
    return jsonify({
        "code": 200,
        "data": {
            "activationId": lic["activation_id"],
            "expiresAt": lic["expires_at"],
            "licenseCode": lic["license_code"],
            "licenseType": lic["license_type"],
            "remainingMs": remaining_ms,
        },
    })


@app.route("/api/client/heartbeat", methods=["POST"])
@verify_hmac
def api_heartbeat():
    """心跳：确认许可有效，更新在线状态"""
    body = request.get_json(silent=True) or {}
    machine_id = body.get("machineId", "").strip()

    if not machine_id:
        return jsonify({"code": 400, "message": "缺少 machineId"})

    lic = find_license_by_machine(machine_id)
    if not lic:
        return jsonify({"code": 401, "message": "未激活"})

    now_ms = int(time.time() * 1000)
    if lic["expires_at"] < now_ms:
        return jsonify({"code": 401, "message": "许可已过期"})

    return jsonify({
        "code": 200,
        "data": {
            "activationId": lic["activation_id"],
            "expiresAt": lic["expires_at"],
            "licenseCode": lic["license_code"],
            "licenseType": lic["license_type"],
        },
    })


# ═══════ 管理端点 ═══════

@app.route("/api/admin/register", methods=["POST"])
@require_admin
def api_admin_register():
    """注册一个新的许可证（由 license_generator 或管理页面调用）"""
    body = request.get_json(silent=True) or {}
    code = body.get("licenseCode", "").strip()
    machine_id = body.get("machineId", "").strip()
    expires_at = body.get("expiresAt")
    license_type = body.get("licenseType", "month")
    activation_id = body.get("activationId", "")
    max_devices = int(body.get("maxDevices", 1))
    note = body.get("note", "")

    if not code or not expires_at:
        return jsonify({"code": 400, "message": "缺少 licenseCode 或 expiresAt"})

    db = get_db()
    now_ms = int(time.time() * 1000)
    try:
        db.execute(
            "INSERT INTO licenses "
            "(license_code, activation_id, expires_at, license_type, "
            " max_devices, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (code, str(activation_id), int(expires_at),
             license_type, max_devices, note, now_ms),
        )
        # 如果提供了 machineId，同时创建激活记录
        if machine_id:
            lic_id = db.execute(
                "SELECT id FROM licenses WHERE license_code = ?", (code,)
            ).fetchone()["id"]
            db.execute(
                "INSERT INTO activations (license_id, machine_id, activated_at) "
                "VALUES (?, ?, ?)", (lic_id, machine_id, now_ms),
            )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"code": 409, "message": "授权码已存在"})

    return jsonify({"code": 200, "message": "注册成功"})


@app.route("/api/admin/list", methods=["GET"])
@require_admin
def api_admin_list():
    """列出所有许可证及其设备信息"""
    db = get_db()
    rows = db.execute(
        "SELECT * FROM licenses ORDER BY created_at DESC"
    ).fetchall()
    result = []
    for r in rows:
        lic = dict(r)
        devs = db.execute(
            "SELECT * FROM activations WHERE license_id = ?", (r["id"],)
        ).fetchall()
        lic["devices"] = [dict(d) for d in devs]
        lic["device_count"] = len(devs)
        result.append(lic)
    return jsonify({"code": 200, "data": result})


@app.route("/api/admin/delete/<code>", methods=["DELETE"])
@require_admin
def api_admin_delete(code):
    """删除一个许可证及其所有绑定设备"""
    db = get_db()
    lic = db.execute(
        "SELECT id FROM licenses WHERE license_code = ?", (code,)
    ).fetchone()
    if not lic:
        return jsonify({"code": 404, "message": "未找到"})
    db.execute("DELETE FROM activations WHERE license_id = ?", (lic["id"],))
    db.execute("DELETE FROM licenses WHERE id = ?", (lic["id"],))
    db.commit()
    return jsonify({"code": 200, "message": "已删除"})


@app.route("/api/admin/revoke/<code>", methods=["POST"])
@require_admin
def api_admin_revoke(code):
    """收回授权码"""
    db = get_db()
    cur = db.execute(
        "UPDATE licenses SET is_revoked = 1 WHERE license_code = ?", (code,)
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"code": 404, "message": "未找到"})
    return jsonify({"code": 200, "message": "已收回"})


@app.route("/api/admin/restore/<code>", methods=["POST"])
@require_admin
def api_admin_restore(code):
    """恢复已收回的授权码"""
    db = get_db()
    cur = db.execute(
        "UPDATE licenses SET is_revoked = 0 WHERE license_code = ?", (code,)
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"code": 404, "message": "未找到"})
    return jsonify({"code": 200, "message": "已恢复"})


@app.route("/api/admin/update/<code>", methods=["PUT"])
@require_admin
def api_admin_update(code):
    """更新许可证设置（max_devices, note, expires_at）"""
    body = request.get_json(silent=True) or {}
    fields, values = [], []
    for key in ("max_devices", "note", "expires_at", "license_type"):
        if key in body:
            col = "max_devices" if key == "max_devices" else key
            fields.append(f"{col} = ?")
            values.append(body[key])
    if not fields:
        return jsonify({"code": 400, "message": "无更新字段"})
    values.append(code)
    db = get_db()
    cur = db.execute(
        f"UPDATE licenses SET {', '.join(fields)} WHERE license_code = ?",
        values,
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"code": 404, "message": "未找到"})
    return jsonify({"code": 200, "message": "已更新"})


@app.route("/api/admin/unbind", methods=["POST"])
@require_admin
def api_admin_unbind():
    """解绑某个设备"""
    body = request.get_json(silent=True) or {}
    act_id = body.get("activationId")
    if not act_id:
        return jsonify({"code": 400, "message": "缺少 activationId"})
    db = get_db()
    cur = db.execute("DELETE FROM activations WHERE id = ?", (act_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"code": 404, "message": "未找到"})
    return jsonify({"code": 200, "message": "已解绑"})


@app.route("/api/admin/renew/<code>", methods=["POST"])
@require_admin
def api_admin_renew(code):
    """续期：延长过期时间，将 expired 状态恢复为 sold"""
    body = request.get_json(silent=True) or {}
    days = int(body.get("days", 30))
    db = get_db()
    lic = db.execute(
        "SELECT * FROM licenses WHERE license_code = ?", (code,)
    ).fetchone()
    if not lic:
        return jsonify({"code": 404, "message": "未找到"})
    now_ms = int(time.time() * 1000)
    # 从当前时间或原到期时间中取较大值开始续期
    base = max(lic["expires_at"], now_ms)
    new_expires = base + days * 86400000
    db.execute(
        "UPDATE licenses SET expires_at = ?, status = 'sold' WHERE id = ?",
        (new_expires, lic["id"]),
    )
    db.commit()
    return jsonify({"code": 200, "message": f"已续期 {days} 天"})


@app.route("/api/admin/set_platform/<code>", methods=["POST"])
@require_admin
def api_admin_set_platform(code):
    """设置售出平台"""
    body = request.get_json(silent=True) or {}
    platform = body.get("platform", "")
    db = get_db()
    cur = db.execute(
        "UPDATE licenses SET platform = ? WHERE license_code = ?",
        (platform, code),
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"code": 404, "message": "未找到"})
    return jsonify({"code": 200, "message": "已更新平台"})


@app.route("/api/admin/sell/<code>", methods=["POST"])
@require_admin
def api_admin_sell(code):
    """将未售授权码标记为已售出"""
    body = request.get_json(silent=True) or {}
    platform = body.get("platform", "")
    db = get_db()
    lic = db.execute(
        "SELECT * FROM licenses WHERE license_code = ?", (code,)
    ).fetchone()
    if not lic:
        return jsonify({"code": 404, "message": "未找到"})
    if lic["status"] != "unsold":
        return jsonify({"code": 400, "message": "只有未售状态才能出售"})
    now_ms = int(time.time() * 1000)
    db.execute(
        "UPDATE licenses SET status = 'sold', sold_at = ?, platform = ? "
        "WHERE id = ?",
        (now_ms, platform, lic["id"]),
    )
    db.commit()
    return jsonify({"code": 200, "message": "已标记为已售出"})


# ═══════ Web 管理页面 ═══════

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "GET":
        return render_template("login.html", error=None)
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    if username == ADMIN_USER and password == ADMIN_PASS:
        session["logged_in"] = True
        session["username"] = username
        return redirect(url_for("dashboard_page"))
    return render_template("login.html", error="用户名或密码错误")


@app.route("/logout")
def logout_page():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard_page():
    from datetime import datetime
    db = get_db()
    rows = db.execute("SELECT * FROM licenses ORDER BY created_at DESC").fetchall()
    now_ms = int(time.time() * 1000)

    # 自动将已到期的 sold 标记为 expired
    for r in rows:
        if r["status"] == "sold" and r["expires_at"] < now_ms:
            db.execute("UPDATE licenses SET status = 'expired' WHERE id = ?", (r["id"],))
    db.commit()
    # 重新查询
    rows = db.execute("SELECT * FROM licenses ORDER BY created_at DESC").fetchall()

    unsold, sold, expired = [], [], []
    total_devices = 0

    for r in rows:
        lic = dict(r)
        devs = db.execute(
            "SELECT * FROM activations WHERE license_id = ?", (r["id"],)
        ).fetchall()
        lic["devices"] = []
        for d in devs:
            dd = dict(d)
            dd["activated_at_str"] = datetime.fromtimestamp(
                d["activated_at"] / 1000).strftime("%Y-%m-%d %H:%M")
            lic["devices"].append(dd)
        lic["device_count"] = len(devs)
        total_devices += len(devs)
        # 首次激活时间
        if devs:
            first_act = min(d["activated_at"] for d in devs)
            lic["activated_at_str"] = datetime.fromtimestamp(
                first_act / 1000).strftime("%Y-%m-%d %H:%M")
        else:
            lic["activated_at_str"] = ""
        lic["expires_at_str"] = datetime.fromtimestamp(
            r["expires_at"] / 1000).strftime("%Y-%m-%d %H:%M")
        lic["created_at_str"] = datetime.fromtimestamp(
            r["created_at"] / 1000).strftime("%Y-%m-%d %H:%M")
        if r["sold_at"]:
            lic["sold_at_str"] = datetime.fromtimestamp(
                r["sold_at"] / 1000).strftime("%Y-%m-%d %H:%M")
        else:
            lic["sold_at_str"] = ""
        # 剩余时间
        remain = r["expires_at"] - now_ms
        if remain > 0:
            days = remain // 86400000
            hours = (remain % 86400000) // 3600000
            lic["remain_str"] = f"{days}天{hours}小时"
        else:
            lic["remain_str"] = "已到期"

        status = r["status"] or "unsold"
        if status == "unsold":
            unsold.append(lic)
        elif status == "sold":
            sold.append(lic)
        else:
            expired.append(lic)

    stats = {
        "total": len(rows),
        "unsold": len(unsold),
        "sold": len(sold),
        "expired": len(expired),
        "devices": total_devices,
    }
    return render_template("dashboard.html",
                           unsold=unsold, sold=sold, expired=expired,
                           stats=stats,
                           username=session.get("username", "admin"),
                           token=ADMIN_TOKEN)


@app.route("/dashboard/generate", methods=["POST"])
@login_required
def dashboard_generate():
    """从管理页面生成新授权码"""
    import hashlib as _hl
    import random
    import string
    from datetime import timedelta

    body = request.get_json(silent=True) or {}
    license_type = body.get("licenseType", "month")
    duration = int(body.get("duration", 1))
    max_devices = int(body.get("maxDevices", 1))
    note = body.get("note", "")

    # 生成授权码
    chars = string.ascii_uppercase + string.digits
    segs = ["".join(random.choices(chars, k=4)) for _ in range(3)]
    code = f"CT-{'-'.join(segs)}"

    # 计算过期时间
    now = time.time()
    day_map = {"day": 1, "month": 30, "year": 365}
    days = duration * day_map.get(license_type, 30)
    expires_at = int((now + days * 86400) * 1000)

    activation_id = _hl.md5(f"{code}{now}".encode()).hexdigest()
    now_ms = int(now * 1000)

    db = get_db()
    try:
        db.execute(
            "INSERT INTO licenses "
            "(license_code, activation_id, expires_at, license_type, "
            " max_devices, note, created_at, duration_days) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (code, activation_id, expires_at, license_type,
             max_devices, note, now_ms, days),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"code": 409, "message": "授权码冲突，请重试"})

    return jsonify({"code": 200, "licenseCode": code})


# ═══════ 启动 ═══════

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("CT_PORT", 5000))
    logger.info(f"ClaudeTool License Server starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
