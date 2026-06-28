"""CSV question bank loader for the Flask app."""
import csv
import json
import os


DATA_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(DATA_DIR, "questions.csv")


def _parse_json_cell(value, fallback):
    value = (value or "").strip()
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"CSV JSON cell parse failed: {value[:80]}") from exc


def _normalize_question(row):
    qid = int(row["id"])
    qtype = row["type"].strip()
    question = {
        "id": qid,
        "type": qtype,
        "chapter": row["chapter"].strip(),
        "q": row["q"].strip(),
        "ans": _parse_json_cell(row.get("ans"), ""),
        "exp": row.get("exp", "").strip(),
    }

    opts = _parse_json_cell(row.get("opts"), [])
    if opts:
        question["opts"] = opts
    return question


def load_questions(path=CSV_FILE):
    if not os.path.exists(path):
        raise FileNotFoundError(f"题库 CSV 不存在: {path}")

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        questions = [_normalize_question(row) for row in csv.DictReader(f)]

    questions.sort(key=lambda item: item["id"])
    return questions
