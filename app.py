from flask import Flask, render_template, request, jsonify
import os
import json
import base64
import urllib.request
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

MODEL = "gemini-3.5-flash-lite"
DB = os.path.join(os.path.dirname(__file__), "rafiqi_memory.db")


def db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def save_message(role, content):
    conn = db()
    conn.execute(
        "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
        (role, content, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def get_history():
    conn = db()
    rows = conn.execute(
        "SELECT role, content FROM messages ORDER BY id DESC LIMIT 20"
    ).fetchall()
    conn.close()

    rows.reverse()

    return [
        {"role": role, "parts": [{"text": content[:3000]}]}
        for role, content in rows
    ]


def save_memory(content):
    conn = db()
    conn.execute(
        "INSERT OR IGNORE INTO memories (content, created_at) VALUES (?, ?)",
        (content, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def get_memories():
    conn = db()
    rows = conn.execute(
        "SELECT content FROM memories ORDER BY id DESC LIMIT 50"
    ).fetchall()
    conn.close()
    return [row[0] for row in rows]


def make_history(history):
    contents = []
    if isinstance(history, list):
        for item in history[-12:]:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            text = item.get("text")
            if role in ("user", "model") and isinstance(text, str) and text.strip():
                contents.append({
                    "role": role,
                    "parts": [{"text": text[:3000]}]
                })
    return contents


def ask_gemini(contents):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise Exception("مفتاح Gemini غير موجود")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

    data = {"contents": contents}

    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": key
        }
    )

    with urllib.request.urlopen(req, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result["candidates"][0]["content"]["parts"][0]["text"]


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/status")
def status():
    return {
        "app": "رفيقي الذكي للألعاب",
        "status": "running",
        "memory": "enabled"
    }


@app.route("/memory", methods=["GET"])
def memory_list():
    return jsonify({"memories": get_memories()})


@app.route("/memory", methods=["POST"])
def memory_add():
    body = request.json or {}
    content = body.get("content", "").strip()

    if not content:
        return jsonify({"error": "اكتب المعلومة أولاً"}), 400

    save_memory(content)
    return jsonify({"success": True, "message": "تم حفظ المعلومة في ذاكرة رفيقي"})


@app.route("/memory/clear", methods=["POST"])
def memory_clear():
    conn = db()
    conn.execute("DELETE FROM memories")
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/chat", methods=["POST"])
def chat():
    body = request.json or {}
    question = body.get("message", "").strip()

    if not question:
        return jsonify({"reply": "اكتب سؤالك أولاً."}), 400

    # حفظ المعلومات التي يطلب المستخدم تذكرها
    if question.startswith("تذكر أن") or question.startswith("احفظ أن"):
        save_memory(question)
        reply = "حفظت هذه المعلومة في ذاكرتي الدائمة. سأحاول تذكرها في محادثاتنا القادمة. ❤️"
        save_message("user", question)
        save_message("model", reply)
        return jsonify({"reply": reply})

    # حذف معلومة بطلب المستخدم
    if question.startswith("انسَ ذاكرتي"):
        conn = db()
        conn.execute("DELETE FROM memories")
        conn.commit()
        conn.close()
        reply = "تم مسح المعلومات المحفوظة في ذاكرتي."
        save_message("user", question)
        save_message("model", reply)
        return jsonify({"reply": reply})

    save_message("user", question)

    memories = get_memories()
    memory_text = "\n".join("- " + m for m in memories)

    contents = get_history()[:-1]

    contents.append({
        "role": "user",
        "parts": [{
            "text": (
                "أنت رفيقي الذكي للألعاب. أجب بالعربية.\n"
                "هذه معلومات محفوظة من محادثات سابقة مع المستخدم:\n"
                + (memory_text if memory_text else "لا توجد معلومات محفوظة بعد.")
                + "\nاستخدم المعلومات السابقة عندما تكون مفيدة. "
                "لا تدّع أنك تتذكر شيئاً غير موجود في هذه المعلومات أو المحادثة.\n"
                "رسالة المستخدم الحالية: " + question
            )
        }]
    })

    try:
        reply = ask_gemini(contents)
        save_message("model", reply)
        return jsonify({"reply": reply})
    except Exception as e:
        print("CHAT ERROR:", repr(e))
        return jsonify({"reply": "حدث خطأ أثناء الاتصال: " + str(e)}), 500


@app.route("/analyze", methods=["POST"])
def analyze():
    image = request.files.get("image")

    if not image:
        return jsonify({"reply": "لم يتم اختيار صورة."}), 400

    if not image.mimetype.startswith("image/"):
        return jsonify({"reply": "الملف المختار ليس صورة."}), 400

    try:
        image_data = base64.b64encode(image.read()).decode("utf-8")

        memories = get_memories()
        memory_text = "\n".join("- " + m for m in memories)

        contents = get_history()

        contents.append({
            "role": "user",
            "parts": [
                {
                    "text": (
                        "أنت رفيقي الذكي للألعاب. حلل هذه الصورة واشرح ما يظهر "
                        "وما الخطوة المناسبة التالية. أجب بالعربية.\n"
                        "معلومات اللاعب المحفوظة:\n"
                        + (memory_text if memory_text else "لا توجد معلومات محفوظة.")
                    )
                },
                {
                    "inline_data": {
                        "mime_type": image.mimetype,
                        "data": image_data
                    }
                }
            ]
        })

        reply = ask_gemini(contents)
        save_message("user", "[أرسل صورة لتحليلها]")
        save_message("model", reply)

        return jsonify({"reply": reply})

    except Exception as e:
        print("IMAGE ERROR:", repr(e))
        return jsonify({"reply": "تعذر تحليل الصورة: " + str(e)}), 500


if __name__ == "__main__":
    db().close()
    app.run(host="0.0.0.0", port=5000, debug=False)
