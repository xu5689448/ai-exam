"""人工智能导论 · 期末刷题 - Flask 后端"""
import csv, json, random, os
from flask import Flask, render_template, jsonify, request
from question_bank import load_questions

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True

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

# ---------- 用户状态持久化 ----------
STATE_FILE = os.path.join(DATA_DIR, "user_state.json")

def _load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"total": 0, "correct": 0, "wrong": 0, "bookmarks": [], "wrong_ids": []}

def _save_state(s):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)

state = _load_state()

# ---------- 辅助 ----------
def q_public(q):
    d = {"id": q["id"], "type": q["type"], "chapter": q["chapter"], "q": q["q"]}
    if "opts" in q:
        d["opts"] = q["opts"]
    return d

# ---------- 路由 ----------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/cards")
def cards_page():
    return render_template("cards.html")

@app.route("/api/cards")
def api_cards():
    chapter = request.args.get("chapter", "")
    pool = list(CARDS)
    if chapter:
        pool = [c for c in pool if c["chapter"] == chapter]
    chapters = list(dict.fromkeys(c["chapter"] for c in CARDS))
    return jsonify({"cards": pool, "chapters": chapters, "total": len(CARDS)})

@app.route("/api/meta")
def api_meta():
    chapters = list(dict.fromkeys(q["chapter"] for q in QUESTIONS))
    types = list(dict.fromkeys(q["type"] for q in QUESTIONS))
    return jsonify({"total": len(QUESTIONS), "chapters": chapters, "types": types, "stats": state})

@app.route("/api/questions")
def api_questions():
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
def api_check():
    data = request.json
    qid = data.get("id")
    user_ans = data.get("ans")
    q = Q_MAP.get(qid)
    if not q:
        return jsonify({"error": "not found"}), 404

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
    _save_state(state)

    return jsonify({
        "correct": is_correct,
        "answer": q["ans"],
        "exp": q.get("exp", ""),
        "reference": q.get("ans") if q["type"] in ("short", "discuss", "case", "calc") else None,
    })

@app.route("/api/bookmark", methods=["POST"])
def api_bookmark():
    qid = request.json.get("id")
    if qid in state["bookmarks"]:
        state["bookmarks"].remove(qid)
        _save_state(state)
        return jsonify({"bookmarked": False})
    else:
        state["bookmarks"].append(qid)
        _save_state(state)
        return jsonify({"bookmarked": True})

@app.route("/api/reset", methods=["POST"])
def api_reset():
    state.update({"total": 0, "correct": 0, "wrong": 0, "bookmarks": [], "wrong_ids": []})
    _save_state(state)
    return jsonify({"ok": True})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)



