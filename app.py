"""人工智能导论 · 期末刷题 - Flask 后端"""
import csv, json, random, os, hashlib, secrets
from functools import wraps
from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from question_bank import load_questions

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.secret_key = secrets.token_hex(32)

# ---------- 加载题库 ----------
DATA_DIR = os.path.dirname(os.path.abspath(__file__))

QUESTIONS = load_questions()

# ---------- 加载知识卡片 ----------
def load_knowledge_cards():
    path = os.path.join(DATA_DIR, "knowledge_cards.csv")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cards = []
        for row in reader:
            cards.append({
                "id": int(row["id"]),
                "chapter": row["chapter"].strip(),
                "title": row["title"].strip(),
                "content": row["content"].strip(),
                "key_points": row["key_points"].strip(),
            })
    return cards

CARDS = load_knowledge_cards()

Q_MAP = {q["id"]: q for q in QUESTIONS}
print(f"题库加载完成: {len(QUESTIONS)} 道题")

# ---------- 用户系统 ----------
USERS_FILE = os.path.join(DATA_DIR, "users.json")

def _hash_password(password):
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}${h}"

def _verify_password(stored, password):
    salt, h = stored.split("$", 1)
    return hashlib.sha256((salt + password).encode()).hexdigest() == h

def _load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"users": {}}

def _save_users(data):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def _get_default_state():
    return {"total": 0, "correct": 0, "wrong": 0, "bookmarks": [], "wrong_ids": []}

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)
    return wrapper

def api_login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return jsonify({"error": "未登录"}), 401
        return f(*args, **kwargs)
    return wrapper

def _get_user_state():
    username = session.get("user")
    if not username:
        return _get_default_state()
    users = _load_users()
    user_data = users["users"].get(username, {})
    return user_data.get("state", _get_default_state())

def _save_user_state(state):
    username = session.get("user")
    if not username:
        return
    users = _load_users()
    if username in users["users"]:
        users["users"][username]["state"] = state
        _save_users(users)

# ---------- 用户状态 ----------
state = _get_user_state()

# ---------- 辅助 ----------
def q_public(q):
    d = {"id": q["id"], "type": q["type"], "chapter": q["chapter"], "q": q["q"]}
    if "opts" in q:
        d["opts"] = q["opts"]
    return d

# ---------- 路由 ----------
@app.route("/login")
def login_page():
    if "user" in session:
        return redirect(url_for("index"))
    return render_template("login.html")

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.json
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or not password:
        return jsonify({"ok": False, "error": "请填写用户名和密码"})
    users = _load_users()
    user_data = users["users"].get(username)
    if not user_data or not _verify_password(user_data["password"], password):
        return jsonify({"ok": False, "error": "用户名或密码错误"})
    session["user"] = username
    return jsonify({"ok": True})

@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.json
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or not password:
        return jsonify({"ok": False, "error": "请填写用户名和密码"})
    if len(password) < 6:
        return jsonify({"ok": False, "error": "密码至少6位"})
    users = _load_users()
    if username in users["users"]:
        return jsonify({"ok": False, "error": "用户名已存在"})
    users["users"][username] = {
        "password": _hash_password(password),
        "state": _get_default_state(),
    }
    _save_users(users)
    session["user"] = username
    return jsonify({"ok": True})

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.pop("user", None)
    return jsonify({"ok": True})

@app.route("/")
@login_required
def index():
    return render_template("index.html")

@app.route("/cards")
@login_required
def cards_page():
    return render_template("cards.html")

@app.route("/api/cards")
@api_login_required
def api_cards():
    chapter = request.args.get("chapter", "")
    pool = list(CARDS)
    if chapter:
        pool = [c for c in pool if c["chapter"] == chapter]
    chapters = list(dict.fromkeys(c["chapter"] for c in CARDS))
    return jsonify({"cards": pool, "chapters": chapters, "total": len(CARDS)})

@app.route("/api/meta")
@api_login_required
def api_meta():
    global state
    state = _get_user_state()
    chapters = list(dict.fromkeys(q["chapter"] for q in QUESTIONS))
    types = list(dict.fromkeys(q["type"] for q in QUESTIONS))
    return jsonify({"total": len(QUESTIONS), "chapters": chapters, "types": types, "stats": state})

@app.route("/api/questions")
@api_login_required
def api_questions():
    global state
    state = _get_user_state()
    qtype = request.args.get("type", "")
    chapter = request.args.get("chapter", "")
    mode = request.args.get("mode", "")
    count = int(request.args.get("count", 0))

    pool = list(QUESTIONS)
    if qtype:
        pool = [q for q in pool if q["type"] == qtype]
    if chapter:
        pool = [q for q in pool if q["chapter"] == chapter]

    if mode == "exam":
        def pick(tp, n):
            sub = [q for q in pool if q["type"] == tp]
            return random.sample(sub, min(n, len(sub)))
        selected = (
            pick("single", 10) +
            pick("multi", 5) +
            pick("short", 6) +
            pick("judge", 10) +
            pick("case", 1) +
            pick("calc", 4) +
            pick("discuss", 1)
        )
        return jsonify([q_public(q) for q in selected])

    if mode == "wrong":
        pool = [q for q in QUESTIONS if q["id"] in state["wrong_ids"]]
    elif mode == "bookmark":
        pool = [q for q in QUESTIONS if q["id"] in state["bookmarks"]]

    if count > 0:
        pool = random.sample(pool, min(count, len(pool)))
    else:
        random.shuffle(pool)

    return jsonify([q_public(q) for q in pool])

@app.route("/api/check", methods=["POST"])
@api_login_required
def api_check():
    global state
    data = request.json
    qid = data.get("id")
    user_ans = data.get("ans")
    q = Q_MAP.get(qid)
    if not q:
        return jsonify({"error": "not found"}), 404

    state = _get_user_state()

    is_correct = False
    if q["type"] == "single":
        is_correct = user_ans == q["ans"]
    elif q["type"] == "multi":
        is_correct = sorted(user_ans or []) == sorted(q["ans"])
    elif q["type"] == "judge":
        is_correct = bool(user_ans) == bool(q["ans"])
    else:
        is_correct = True

    state["total"] += 1
    if is_correct:
        state["correct"] += 1
        if qid in state["wrong_ids"]:
            state["wrong_ids"].remove(qid)
    else:
        state["wrong"] += 1
        if qid not in state["wrong_ids"]:
            state["wrong_ids"].append(qid)
    _save_user_state(state)

    return jsonify({
        "correct": is_correct,
        "answer": q["ans"],
        "exp": q.get("exp", ""),
        "reference": q.get("ans") if q["type"] in ("short", "discuss", "case", "calc") else None,
    })

@app.route("/api/bookmark", methods=["POST"])
@api_login_required
def api_bookmark():
    global state
    state = _get_user_state()
    qid = request.json.get("id")
    if qid in state["bookmarks"]:
        state["bookmarks"].remove(qid)
        _save_user_state(state)
        return jsonify({"bookmarked": False})
    else:
        state["bookmarks"].append(qid)
        _save_user_state(state)
        return jsonify({"bookmarked": True})

@app.route("/api/reset", methods=["POST"])
@api_login_required
def api_reset():
    global state
    state = _get_default_state()
    _save_user_state(state)
    return jsonify({"ok": True})

@app.route("/api/user")
@api_login_required
def api_user():
    return jsonify({"username": session["user"]})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
