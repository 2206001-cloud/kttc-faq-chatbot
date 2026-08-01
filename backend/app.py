from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import os
import hashlib
import time
from difflib import SequenceMatcher
from dotenv import load_dotenv
import json
import urllib.request
import urllib.error

load_dotenv()

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

DB_PATH = os.path.join(os.path.dirname(__file__), "kttc.db")

_client = None
_api_key_valid = True


def get_client():
    global _client, _api_key_valid
    if not _api_key_valid:
        return None
    if _client is None:
        api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key or api_key == "your_openai_api_key_here":
            return None
        try:
            from openai import OpenAI
            _client = OpenAI(api_key=api_key)
        except ImportError:
            # OpenAI SDK is optional; if it is unavailable, fall back to local FAQ/heuristics
            _api_key_valid = False
            return None
    return _client


def invalidate_api_key():
    global _api_key_valid
    _api_key_valid = False


conversation_history = []


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS faqs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            category TEXT,
            status TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            token TEXT
        )
    """)
    cursor.execute("SELECT COUNT(*) FROM admins")
    if cursor.fetchone()[0] == 0:
        hashed = hashlib.sha256("1234".encode()).hexdigest()
        cursor.execute("INSERT INTO admins(username, password) VALUES(?,?)", ("admin", hashed))
    else:
        old_hash = hashlib.sha256("admin123".encode()).hexdigest()
        new_hash = hashlib.sha256("1234".encode()).hexdigest()
        cursor.execute("UPDATE admins SET password = ? WHERE password = ?", (new_hash, old_hash))

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trainers(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            full_name TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            department TEXT DEFAULT '',
            bio TEXT DEFAULT '',
            token TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trainer_id INTEGER,
            message TEXT NOT NULL,
            response TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (trainer_id) REFERENCES trainers(id)
        )
    """)
    conn.commit()
    conn.close()

    # Migration: add profile columns if missing
    conn2 = sqlite3.connect(DB_PATH)
    c2 = conn2.cursor()
    for col in ["full_name", "phone", "department", "bio"]:
        try:
            c2.execute(f"ALTER TABLE trainers ADD COLUMN {col} TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass
    conn2.commit()
    conn2.close()

    # Migration: fix conversations table if it has wrong schema
    conn3 = sqlite3.connect(DB_PATH)
    c3 = conn3.cursor()
    c3.execute("PRAGMA table_info(conversations)")
    cols = [row[1] for row in c3.fetchall()]
    if "trainer_id" not in cols:
        c3.execute("DROP TABLE IF EXISTS conversations")
        c3.execute("""
            CREATE TABLE conversations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trainer_id INTEGER,
                message TEXT NOT NULL,
                response TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (trainer_id) REFERENCES trainers(id)
            )
        """)
    conn3.commit()
    conn3.close()


GROQ_API_URL = os.getenv("GROQ_API_URL", "https://api.groq.dev/v1/steps")
GROQ_API_MODEL = os.getenv("GROQ_API_MODEL", "groq-3.5-mini")

GREETINGS = {
    "hello": "Hello! Welcome to the KTTC FAQ Chatbot. I'm here to help you with any questions about Kenya Technical Trainers College. How can I assist you today?",
    "hi": "Hi there! Welcome to KTTC. I can help you with information about admissions, courses, fees, hostels, and more. What would you like to know?",
    "hey": "Hey! Welcome to KTTC Chatbot. Ask me anything about Kenya Technical Trainers College - courses, fees, admissions, campus life, and more!",
    "good morning": "Good morning! Welcome to the KTTC FAQ Chatbot. How can I help you today? You can ask me about admissions, courses, fees, or anything about KTTC.",
    "good afternoon": "Good afternoon! Welcome to KTTC. What can I help you with today?",
    "good evening": "Good evening! Welcome to KTTC Chatbot. How may I assist you?",
}

INTENT_ANSWERS = {
    "who are you": "I am the KTTC FAQ Chatbot, your virtual assistant for Kenya Technical Trainers College (KTTC), also known as Kenya School of TVET. I can help you with information about admissions, courses, fees, hostels, campus life, career opportunities, and much more. What would you like to know?",
    "what can you do": "I can help you with many things about KTTC:\n- Admission requirements and how to apply\n- Available courses and programs\n- Fee structures and payment options\n- Hostel accommodation\n- Campus facilities and life\n- Career opportunities after graduation\n- Contact information\n\nJust ask me anything about Kenya Technical Trainers College!",
    "tell me about kttc": "Kenya Technical Trainers College (KTTC), also known as Kenya School of TVET, is the premier institution for training technical trainers in Kenya. It is located along UN Drive, Gigiri, Nairobi, opposite Gigiri Box Park. KTTC offers Diploma and Higher Diploma programs in Agriculture, Engineering, Business Studies, ICT, Education, Hospitality, and more. The college trains students to become technical teachers and trainers. Apply at https://kttc.mycampuscura.com",
    "what is kttc": "Kenya Technical Trainers College (KTTC), also known as Kenya School of TVET, is the premier institution for training technical trainers in Kenya. Located in Gigiri, Nairobi, it offers Diploma and Higher Diploma programs in various technical fields. Visit https://kttc.ac.ke for more information.",
    "help me": "I'm here to help! I can answer questions about Kenya Technical Trainers College (KTTC). Try asking me about:\n- Admission requirements\n- Available courses\n- Fees and payments\n- Hostel accommodation\n- Campus facilities\n- Career opportunities\n\nWhat would you like to know?",
    "what do you know": "I know a lot about KTTC! I can tell you about admissions, courses, fees, hostels, campus life, examinations, graduation, career opportunities, and contact information. Just ask!",
    "how does this work": "Simply type your question about KTTC and I'll do my best to answer. I have information about admissions, courses, fees, hostels, campus life, and more. Try asking something like 'What courses are offered?' or 'How much are the fees?'",
    "what are the courses": "KTTC offers Diploma and Higher Diploma programs in: Agriculture, Engineering (Mechanical, Civil, Electrical), Business Studies, ICT, Education, and Hospitality. Which program interests you?",
    "is it 3 years or 4 years": "Diploma programs at KTTC take 3 years (6 semesters). Higher Diploma programs take 2 years (4 semesters) after completing the Diploma. Which level are you interested in?",
    "is it expensive": "KTTC fees range from KSh 45,000 to KSh 65,000 per semester depending on the program. Government-sponsored students pay significantly less. Installment payment plans are also available. Would you like to know more about fees?",
    "government sponsored": "Yes, KTTC offers government-sponsored slots through the KUCCPS placement. Government-sponsored students pay significantly reduced fees compared to self-sponsored students. The government covers a substantial portion of the tuition through TVET funding.",
    "what jobs after graduation": "KTTC graduates can work as:\n- Technical teachers in secondary schools\n- Lecturers in TVET institutions\n- Industry trainers\n- Curriculum developers\n- Education officers\n\nStarting salaries range from KSh 35,000 to KSh 65,000. Would you like to know more?",
    "will i get employed": "Yes! KTTC graduates are in high demand. You can work as a technical teacher in secondary schools, a lecturer in TVET institutions, an industry trainer, or in curriculum development. The TSC actively recruits technical teachers.",
    "salary after kttc": "KTTC graduate starting salaries vary by position:\n- Secondary school technical teachers: KSh 35,000 - 65,000\n- TVET institution lecturers: KSh 40,000 - 80,000\n- Industry trainers: KSh 50,000 - 100,000+\n\nSalaries increase with experience and further qualifications.",
    "does tsc recognize kttc": "Yes! KTTC diplomas and Higher Diplomas are fully recognized by the Teachers Service Commission (TSC). Graduates can register with TSC to teach in secondary schools and TVET institutions in Kenya.",
    "is kttc a good school": "Yes! KTTC is the premier institution for training technical trainers in Kenya. It is a government institution with modern facilities, experienced lecturers, and strong industry connections. KTTC graduates are highly sought after by employers. Located in the secure Gigiri diplomatic area, it offers an excellent learning environment.",
    "why should i join kttc": "You should join KTTC because:\n1. It's the premier technical teacher training institution in Kenya\n2. Government-recognized qualifications\n3. High employment rates for graduates\n4. Modern facilities and workshops\n5. Located in the secure Gigiri area\n6. Affordable fees with payment plans\n7. Strong industry connections\n\nApply at https://kttc.mycampuscura.com",
    "what makes kttc special": "KTTC is special because:\n1. It's the ONLY institution in Kenya specifically for training technical teachers\n2. Government institution under the Ministry of Education\n3. Located in the prestigious Gigiri diplomatic area\n4. Modern workshops, labs, and facilities\n5. Graduates are highly sought after by TSC and industry\n6. Strong alumni network across Kenya",
    "thank you": "You're welcome! If you have any more questions about KTTC, feel free to ask. Good luck with your journey!",
    "thanks": "You're welcome! Is there anything else you'd like to know about KTTC?",
}


def find_best_faq(user_message, faqs):
    u_lower = user_message.lower().strip()
    u_clean = u_lower.replace("?", "").replace(".", "").replace("!", "").replace(",", "").strip()

    # Check greetings
    for greet, response in GREETINGS.items():
        if u_clean == greet or u_clean.startswith(greet):
            return {"question": greet, "answer": response, "category": "Greeting", "status": "Active", "_greeting": True}

    # Check intent answers
    for intent, response in INTENT_ANSWERS.items():
        if intent in u_clean or u_clean in intent:
            return {"question": intent, "answer": response, "category": "Intent", "status": "Active", "_intent": True}
        sim = SequenceMatcher(None, u_clean, intent).ratio()
        if sim > 0.7:
            return {"question": intent, "answer": response, "category": "Intent", "status": "Active", "_intent": True}

    # Direct question match
    for faq in faqs:
        q_lower = faq["question"].lower().replace("?", "").replace(".", "").strip()
        if q_lower == u_clean:
            return faq
        if q_lower in u_clean or u_clean in q_lower:
            return faq

    # Enhanced keyword matching
    keyword_rules = [
        (["where", "located", "address", "direction", "find", "campus", "situated"], ["location", "contact"]),
        (["apply", "application", "join", "enroll", "register", "admission", "intake"], ["admission"]),
        (["requirements", "qualify", "eligible", "grade", "mean grade", "kcse", "c+", "c plain", "cut-off"], ["admission"]),
        (["course", "program", "diploma", "certificate", "degree", "specialization", "offer"], ["courses"]),
        (["ict", "computer", "information technology", "software", "programming", "tech"], ["courses"]),
        (["engineering", "engineer", "mechanical", "civil", "electrical"], ["courses"]),
        (["business", "commerce", "accounting", "finance", "management"], ["courses"]),
        (["hospitality", "hotel", "tourism", "catering"], ["courses"]),
        (["agriculture", "farming", "agric"], ["courses"]),
        (["education", "teach", "teacher", "teaching"], ["courses", "admission"]),
        (["fee", "fees", "cost", "pay", "payment", "tuition", "price", "money", "how much", "expensive", "affordable", "costly"], ["fees"]),
        (["scholarship", "bursary", "funding", "financial aid", "government sponsored", "kuccps"], ["fees"]),
        (["installment", "piece by piece", "payment plan"], ["fees"]),
        (["hostel", "accommodation", "housing", "residence", "stay", "room", "live"], ["hostels"]),
        (["exam", "examination", "assessment", "test", "results", "grading", "knek"], ["examinations"]),
        (["graduation", "graduate", "ceremony", "completion"], ["graduation"]),
        (["job", "employment", "employed", "career", "work", "salary", "earn", "income"], ["career", "graduation"]),
        (["tsc", "teacher service", "register", "license"], ["graduation", "career"]),
        (["contact", "phone", "email", "reach", "call", "website"], ["contact"]),
        (["short course", "short training", "professional development", "certification"], ["short courses"]),
        (["library", "book", "study", "reading"], ["campus life"]),
        (["sports", "football", "basketball", "volleyball", "gym"], ["campus life"]),
        (["cafeteria", "food", "meals", "canteen", "restaurant"], ["campus life"]),
        (["internet", "wifi", "network", "computer lab"], ["campus life"]),
        (["secure", "safety", "security", "safe"], ["campus life"]),
        (["what is", "tell me about", "about kttc", "describe"], ["general"]),
        (["who are you", "what can you do", "help", "how does this work"], ["general"]),
        (["how long", "duration", "years", "semesters"], ["courses"]),
        (["diploma", "higher diploma"], ["courses"]),
        (["government", "public", "ministry"], ["general"]),
        (["tvet", "vocational", "technical training"], ["general"]),
        (["good", "best", "recommend", "why"], ["general"]),
        (["special", "unique", "difference"], ["general"]),
        (["hello", "hi", "hey", "morning", "afternoon", "evening"], ["general"]),
        (["thank", "welcome"], ["general"]),
    ]

    best_match = None
    best_score = 0

    for faq in faqs:
        q_lower = faq["question"].lower()
        cat = faq["category"].lower() if faq["category"] else ""
        answer_lower = faq["answer"].lower()

        score = 0

        for triggers, categories in keyword_rules:
            trigger_match = any(t in u_lower for t in triggers)
            if trigger_match:
                cat_match = any(c in cat for c in categories)
                if cat_match:
                    score += 10
                if any(t in q_lower for t in triggers):
                    score += 8
                if any(t in answer_lower for t in triggers):
                    score += 3

        sim = SequenceMatcher(None, u_lower, q_lower).ratio()
        score += sim * 6

        for word in u_lower.split():
            if len(word) > 2 and word in q_lower:
                score += 2

        if score > best_score:
            best_score = score
            best_match = faq

    if best_score >= 4:
        return best_match

    return None


@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    data = request.json
    username = data.get("username", "").strip().lower()
    password = data.get("password", "")

    conn = get_db()
    cursor = conn.cursor()
    hashed = hashlib.sha256(password.encode()).hexdigest()
    cursor.execute("SELECT * FROM admins WHERE LOWER(username)=? AND password=?", (username, hashed))

    admin = cursor.fetchone()

    if admin:
        token = hashlib.sha256(f"{username}{time.time()}".encode()).hexdigest()
        cursor.execute("UPDATE admins SET token=? WHERE id=?", (token, admin["id"]))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "token": token})

    conn.close()
    return jsonify({"success": False, "message": "Invalid Username or Password"})


@app.route("/api/admin/verify", methods=["GET"])
def admin_verify():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        return jsonify({"valid": False}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admins WHERE token=?", (token,))
    admin = cursor.fetchone()
    conn.close()

    if admin:
        return jsonify({"valid": True, "username": admin["username"]})
    return jsonify({"valid": False}), 401


def verify_trainer_token():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        return None
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trainers WHERE token=?", (token,))
    trainer = cursor.fetchone()
    conn.close()
    return trainer


@app.route("/api/trainer/signup", methods=["POST"])
def trainer_signup():
    data = request.json
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    full_name = data.get("full_name", "").strip()
    phone = data.get("phone", "").strip()
    department = data.get("department", "").strip()

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required"}), 400

    if len(password) < 6:
        return jsonify({"success": False, "message": "Password must be at least 6 characters"}), 400

    conn = get_db()
    cursor = conn.cursor()
    hashed = hashlib.sha256(password.encode()).hexdigest()

    try:
        cursor.execute(
            "INSERT INTO trainers(email, password, full_name, phone, department) VALUES(?,?,?,?,?)",
            (email, hashed, full_name, phone, department)
        )
        conn.commit()
        trainer_id = cursor.lastrowid
        token = hashlib.sha256(f"{email}{time.time()}".encode()).hexdigest()
        cursor.execute("UPDATE trainers SET token=? WHERE id=?", (token, trainer_id))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "token": token, "trainer_id": trainer_id})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"success": False, "message": "Email already registered"}), 409


@app.route("/api/trainer/login", methods=["POST"])
def trainer_login():
    data = request.json
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    conn = get_db()
    cursor = conn.cursor()
    hashed = hashlib.sha256(password.encode()).hexdigest()
    cursor.execute("SELECT * FROM trainers WHERE email=? AND password=?", (email, hashed))

    trainer = cursor.fetchone()

    if trainer:
        token = hashlib.sha256(f"{email}{time.time()}".encode()).hexdigest()
        cursor.execute("UPDATE trainers SET token=? WHERE id=?", (token, trainer["id"]))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "token": token, "trainer_id": trainer["id"]})

    conn.close()
    return jsonify({"success": False, "message": "Invalid email or password"}), 401


@app.route("/api/trainer/verify", methods=["GET"])
def trainer_verify():
    trainer = verify_trainer_token()
    if trainer:
        return jsonify({"valid": True, "email": trainer["email"], "trainer_id": trainer["id"]})
    return jsonify({"valid": False}), 401


@app.route("/api/trainer/logout", methods=["POST"])
def trainer_logout():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if token:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("UPDATE trainers SET token=NULL WHERE token=?", (token,))
        conn.commit()
        conn.close()
    return jsonify({"success": True})


@app.route("/api/trainer/profile", methods=["GET"])
def trainer_profile():
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({
        "email": trainer["email"],
        "trainer_id": trainer["id"],
        "full_name": trainer["full_name"] or "",
        "phone": trainer["phone"] or "",
        "department": trainer["department"] or "",
        "bio": trainer["bio"] or "",
        "created_at": trainer["created_at"]
    })


@app.route("/api/trainer/profile", methods=["PUT"])
def trainer_update_profile():
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.json
    full_name = data.get("full_name", "").strip()
    phone = data.get("phone", "").strip()
    department = data.get("department", "").strip()
    bio = data.get("bio", "").strip()

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE trainers SET full_name=?, phone=?, department=?, bio=? WHERE id=?",
        (full_name, phone, department, bio, trainer["id"])
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True, "message": "Profile updated successfully"})


@app.route("/api/trainer/history", methods=["GET"])
def trainer_history():
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, message, response, created_at FROM conversations WHERE trainer_id=? ORDER BY created_at DESC LIMIT 50",
        (trainer["id"],)
    )
    history = cursor.fetchall()
    conn.close()
    return jsonify([dict(row) for row in history])


@app.route("/api/trainer/history/<int:conv_id>", methods=["DELETE"])
def trainer_delete_conversation(conv_id):
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM conversations WHERE id=? AND trainer_id=?", (conv_id, trainer["id"]))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/api/trainer/history", methods=["DELETE"])
def trainer_clear_history():
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM conversations WHERE trainer_id=?", (trainer["id"],))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


@app.route("/api/trainer/password", methods=["PUT"])
def trainer_change_password():
    trainer = verify_trainer_token()
    if not trainer:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.json
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")

    if len(new_password) < 6:
        return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

    conn = get_db()
    cursor = conn.cursor()
    hashed_current = hashlib.sha256(current_password.encode()).hexdigest()
    cursor.execute("SELECT * FROM trainers WHERE id=? AND password=?", (trainer["id"], hashed_current))

    if not cursor.fetchone():
        conn.close()
        return jsonify({"success": False, "message": "Current password is incorrect"}), 400

    hashed_new = hashlib.sha256(new_password.encode()).hexdigest()
    cursor.execute("UPDATE trainers SET password=? WHERE id=?", (hashed_new, trainer["id"]))

    conn.commit()
    conn.close()
    return jsonify({"success": True, "message": "Password updated successfully"})


@app.route("/api/trainer/google-login", methods=["POST"])
def trainer_google_login():
    data = request.json
    credential = data.get("credential", "")

    if not credential:
        return jsonify({"success": False, "message": "No Google credential provided"}), 400

    try:
        import urllib.request, json as _json
        req = urllib.request.Request(
            f"https://oauth2.googleapis.com/tokeninfo?id_token={credential}"
        )
        resp = urllib.request.urlopen(req, timeout=10)
        google_data = _json.loads(resp.read().decode())
        email = google_data.get("email", "").strip().lower()
    except Exception:
        return jsonify({"success": False, "message": "Invalid Google token"}), 401

    if not email:
        return jsonify({"success": False, "message": "Could not extract email from Google token"}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trainers WHERE email=?", (email,))
    trainer = cursor.fetchone()

    if not trainer:
        conn.close()
        return jsonify({"success": False, "message": "No account found with this email. Please register first."}), 404

    token = hashlib.sha256(f"{email}{time.time()}".encode()).hexdigest()
    cursor.execute("UPDATE trainers SET token=? WHERE id=?", (token, trainer["id"]))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "token": token, "trainer_id": trainer["id"]})


@app.route("/api/trainer/google-signup", methods=["POST"])
def trainer_google_signup():
    data = request.json
    credential = data.get("credential", "")

    if not credential:
        return jsonify({"success": False, "message": "No Google credential provided"}), 400

    try:
        import urllib.request, json as _json
        req = urllib.request.Request(
            f"https://oauth2.googleapis.com/tokeninfo?id_token={credential}"
        )
        resp = urllib.request.urlopen(req, timeout=10)
        google_data = _json.loads(resp.read().decode())
        email = google_data.get("email", "").strip().lower()
    except Exception:
        return jsonify({"success": False, "message": "Invalid Google token"}), 401

    if not email:
        return jsonify({"success": False, "message": "Could not extract email from Google token"}), 401

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trainers WHERE email=?", (email,))
    existing = cursor.fetchone()

    if existing:
        token = hashlib.sha256(f"{email}{time.time()}".encode()).hexdigest()
        cursor.execute("UPDATE trainers SET token=? WHERE id=?", (token, existing["id"]))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "token": token, "trainer_id": existing["id"]})

    hashed = hashlib.sha256(f"google_{email}_{time.time()}".encode()).hexdigest()
    try:
        cursor.execute("INSERT INTO trainers(email, password) VALUES(?,?)", (email, hashed))
        conn.commit()
        trainer_id = cursor.lastrowid
        token = hashlib.sha256(f"{email}{time.time()}".encode()).hexdigest()
        cursor.execute("UPDATE trainers SET token=? WHERE id=?", (token, trainer_id))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "token": token, "trainer_id": trainer_id})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"success": False, "message": "Email already registered"}), 409


def call_groq_api(user_message, faqs):
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        return None

    faq_context = "\n".join([f"Q: {faq['question']}\nA: {faq['answer']}" for faq in faqs])
    prompt = (
        f"You are the KTTC FAQ Chatbot. Answer the user's question using the FAQ knowledge and general information about KTTC. "
        f"Use the following FAQ context when available:\n{faq_context}\n\n"
        f"User: {user_message}\n"
        f"Assistant:"
    )

    payload = {
        "model": GROQ_API_MODEL,
        "input": prompt,
        "temperature": 0.7,
        "max_output_tokens": 500
    }

    try:
        request = urllib.request.Request(
            GROQ_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            response_data = json.loads(response.read().decode())

        answer = None
        if isinstance(response_data, dict):
            if "choices" in response_data and response_data["choices"]:
                first = response_data["choices"][0]
                if isinstance(first, dict):
                    answer = first.get("message", {}).get("content") or first.get("text") or first.get("output")
            elif "output" in response_data and isinstance(response_data["output"], str):
                answer = response_data["output"]
            elif "result" in response_data and isinstance(response_data["result"], str):
                answer = response_data["result"]

        if answer:
            return answer.strip()
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode()
        except Exception:
            err_body = str(e)
        app.logger.warning("Groq API error: %s", err_body)
    except Exception as e:
        app.logger.warning("Groq API failure: %s", str(e))

    return None


def _smart_fallback(user_message, faqs):
    u_lower = user_message.lower().strip()

    best_faq = None
    best_score = 0
    for faq in faqs:
        q_words = set(faq["question"].lower().replace("?", "").replace(".", "").split())
        u_words = set(u_lower.replace("?", "").replace(".", "").replace("!", "").split())
        overlap = len(q_words & u_words)
        if overlap > best_score:
            best_score = overlap
            best_faq = faq

    if best_faq and best_score >= 2:
        return best_faq["answer"]

    top_faqs = sorted(faqs, key=lambda f: len(f["question"]), reverse=True)[:8]
    topic_list = "\n".join([f"- {faq['question']}" for faq in top_faqs])

    return (
        f"I don't have a specific answer for \"{user_message}\" right now.\n\n"
        f"Here are some topics I can help with:\n{topic_list}\n\n"
        "Try rephrasing your question or ask about one of the topics above. "
        "You can also visit https://kttc.ac.ke or contact the admissions office for more information."
    )


KTTC_SYSTEM_PROMPT = """You are the KTTC FAQ Chatbot, a helpful and knowledgeable assistant for Kenya Technical Trainers College (KTTC), also known as Kenya School of TVET.

Your role is to answer ANY question a user asks about KTTC, education in Kenya, technical training, or related topics. Be helpful, accurate, and friendly.

About KTTC:
- KTTC is located along UN Drive, Gigiri, Nairobi, opposite Gigiri Box Park
- It is the premier institution for training technical trainers in Kenya
- The official website is https://kttc.ac.ke
- Applications are done online at https://kttc.mycampuscura.com
- It is a government institution under the Ministry of Education
- Also known as Kenya School of TVET

Programs offered:
- Diploma and Higher Diploma programs in: Agriculture, Engineering (Mechanical, Civil, Electrical), Business Studies, ICT, Education, Hospitality, and other technical fields
- Diploma programs take 3 years (6 semesters)
- Higher Diploma programs take 2 years (4 semesters)
- The college trains students to become technical teachers and trainers

Admissions:
- September and January intakes each year
- KCSE mean grade C+ and above with relevant subject requirements
- Applications are done online through the campus portal
- Application fee: KSh 1,000
- Documents needed: KCSE certificate, National ID, passport photos

Fees:
- Tuition fees range from KSh 45,000 to KSh 65,000 per semester depending on the program
- Government-sponsored students pay reduced fees
- Hostel fees: KSh 8,000 to KSh 15,000 per semester
- Installment payment plans available
- Payment via bank transfer, M-Pesa, or direct deposit

Campus life:
- Located in the secure Gigiri diplomatic area (UN headquarters area)
- Modern workshops, laboratories, library, computer labs
- Sports facilities: football, basketball, volleyball
- Cafeteria with affordable meals
- Internet access across campus
- Hostel accommodation available

Career opportunities for graduates:
- Technical teachers in secondary schools (KSh 35,000 - 65,000 starting)
- Lecturers in TVET institutions
- Industry trainers
- Curriculum developers
- Education officers
- Graduates can register with TSC

TRAINER-SPECIFIC INFORMATION (for logged-in trainers):

Training Schedules & Timetables:
- Semester dates: Semester 1 runs September to December, Semester 2 runs January to April
- Weekly timetables are distributed by department heads at the start of each semester
- Trainers should check their departmental notice boards for updated schedules
- Makeup classes must be approved by the HOD and scheduled at least 48 hours in advance
- Training hours are typically 8:00 AM to 5:00 PM, Monday to Friday
- Practicum sessions may extend to weekends with prior approval

HR & Administrative Policies:
- Leave application: Submit through the HR portal or written request to the HR office
- Annual leave: 21 working days per year for trainers
- Sick leave: Requires medical certificate for absences exceeding 3 consecutive days
- Compassionate leave: Up to 5 days per year with documentation
- Performance reviews: Conducted biannually (June and December)
- Contract renewal: Reviewed annually based on performance metrics
- Attendance: Trainers must sign in daily; latenessè¶…è¿‡30 minutes counts as half-day absence
- Professional development: KTTC encourages trainers to pursue further studies and certifications
- Promotion criteria: Based on qualifications, experience, publications, and performance reviews
- Salary review: Conducted annually in line with government pay scales

Student Management:
- Trainers must submit student attendance records weekly
- Continuous Assessment Tests (CATs) should be scheduled within the first 6 weeks
- Final exams are coordinated by the examinations office
- Student performance records must be uploaded to the college portal within 2 weeks of exams
- Remedial classes should be arranged for students scoring below 40%
- Student grievances should be documented and forwarded to student affairs
- Moderation of assessment results is done by a committee before final submission

Curriculum & Course Content:
- KTTC follows the Competency-Based Curriculum (CBC) for TVET institutions
- Trainers must follow the approved syllabus from KNEC/TVET CDACC
- Course outlines must be submitted to the HOD before each semester
- Practical training should comprise at least 60% of total contact hours
- Industry attachment: Students undergo a minimum 3-month industrial attachment
- Training materials must be updated annually to reflect industry standards
- Collaboration with industry partners for guest lectures and demonstrations is encouraged

Institutional Procedures:
- Training reports: Monthly reports submitted to the department, quarterly to the Principal
- Procurement requests for training materials go through the procurement office
- Internal communications are distributed via staff email and notice boards
- Staff meetings are held monthly (first Wednesday of each month)
- Departmental meetings are held weekly (day determined by HOD)
- Budget proposals for training activities should be submitted by November each year
- Equipment maintenance requests go through the works department
- Safety incidents must be reported immediately using the incident report form

FAQ DATA (use these for reference):
{faq_context}

RULES:
1. ALWAYS try to answer the question helpfully
2. Use the FAQ data when the question matches
3. Use your general knowledge about KTTC and education in Kenya for other questions
4. If asked about something you truly don't know about KTTC, suggest visiting the website or contacting the college
5. Be conversational and friendly
6. Keep answers concise but complete
7. For trainer-specific questions about schedules, HR, student management, curriculum, or procedures, provide detailed and accurate guidance"""


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json
    user_message = data.get("message", "").strip()
    trainer_id = data.get("trainer_id")

    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM faqs WHERE status='Active'")
    faqs = cursor.fetchall()
    conn.close()

    matched = find_best_faq(user_message, faqs)

    if matched:
        reply = matched["answer"]
        if trainer_id:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO conversations(trainer_id, message, response) VALUES(?,?,?)",
                (trainer_id, user_message, reply)
            )
            conn.commit()
            conn.close()
        conversation_history.append({"role": "user", "content": user_message})
        conversation_history.append({"role": "assistant", "content": reply})
        return jsonify({"answer": reply, "source": "faq"})

    groq_answer = call_groq_api(user_message, faqs)
    if groq_answer:
        reply = groq_answer
        if trainer_id:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO conversations(trainer_id, message, response) VALUES(?,?,?)",
                (trainer_id, user_message, reply)
            )
            conn.commit()
            conn.close()
        conversation_history.append({"role": "user", "content": user_message})
        conversation_history.append({"role": "assistant", "content": reply})
        return jsonify({"answer": reply, "source": "groq"})

    client = get_client()
    if client is None:
        reply = _smart_fallback(user_message, faqs)
        if trainer_id:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO conversations(trainer_id, message, response) VALUES(?,?,?)",
                (trainer_id, user_message, reply)
            )
            conn.commit()
            conn.close()
        conversation_history.append({"role": "user", "content": user_message})
        conversation_history.append({"role": "assistant", "content": reply})
        return jsonify({"answer": reply, "source": "fallback"})

    faq_context = "\n".join([
        f"Q: {faq['question']}\nA: {faq['answer']}"
        for faq in faqs
    ])

    try:
        messages = [
            {
                "role": "system",
                "content": KTTC_SYSTEM_PROMPT.format(faq_context=faq_context)
            }
        ]

        messages.extend(conversation_history[-10:])
        messages.append({"role": "user", "content": user_message})

        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=messages,
            max_tokens=500,
            temperature=0.7
        )

        reply = response.choices[0].message.content

        if trainer_id:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO conversations(trainer_id, message, response) VALUES(?,?,?)",
                (trainer_id, user_message, reply)
            )
            conn.commit()
            conn.close()

        conversation_history.append({"role": "user", "content": user_message})
        conversation_history.append({"role": "assistant", "content": reply})

        return jsonify({"answer": reply, "source": "openai"})

    except Exception as e:
        error_str = str(e)
        if "429" in error_str or "quota" in error_str.lower():
            invalidate_api_key()

        reply = _smart_fallback(user_message, faqs)
        if trainer_id:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO conversations(trainer_id, message, response) VALUES(?,?,?)",
                (trainer_id, user_message, reply)
            )
            conn.commit()
            conn.close()
        conversation_history.append({"role": "user", "content": user_message})
        conversation_history.append({"role": "assistant", "content": reply})
        return jsonify({"answer": reply, "source": "fallback"})


@app.route("/api/history", methods=["GET"])
def get_history():
    return jsonify(conversation_history)


@app.route("/api/faqs", methods=["GET"])
def get_faqs():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM faqs")
    faqs = cursor.fetchall()
    conn.close()
    return jsonify([dict(row) for row in faqs])


@app.route("/api/faqs", methods=["POST"])
def add_faq():
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO faqs(question, answer, category, status) VALUES(?,?,?,?)",
        (data["question"], data["answer"], data["category"], data["status"])
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "FAQ Added"})


@app.route("/api/faqs/<int:faq_id>", methods=["DELETE"])
def delete_faq(faq_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM faqs WHERE id=?", (faq_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "FAQ Deleted"})


@app.route("/api/faqs/<int:faq_id>", methods=["PUT"])
def update_faq(faq_id):
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE faqs SET question=?, answer=?, category=?, status=? WHERE id=?",
        (data["question"], data["answer"], data["category"], data["status"], faq_id)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "FAQ Updated"})


@app.route("/api/admin/stats", methods=["GET"])
def admin_stats():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admins WHERE token=?", (token,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "Unauthorized"}), 401

    cursor.execute("SELECT COUNT(*) FROM faqs")
    total_faqs = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM faqs WHERE status='Active'")
    active_faqs = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM trainers")
    total_trainers = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM conversations")
    total_conversations = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT trainer_id) FROM conversations WHERE trainer_id IS NOT NULL")
    active_users = cursor.fetchone()[0]
    conn.close()
    return jsonify({
        "total_faqs": total_faqs,
        "active_faqs": active_faqs,
        "total_trainers": total_trainers,
        "total_conversations": total_conversations,
        "active_users": active_users
    })


@app.route("/api/admin/category-stats", methods=["GET"])
def admin_category_stats():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admins WHERE token=?", (token,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "Unauthorized"}), 401

    cursor.execute("SELECT COALESCE(NULLIF(category, ''), 'Uncategorized') AS category, COUNT(*) AS count FROM faqs GROUP BY category ORDER BY count DESC")
    categories = cursor.fetchall()
    conn.close()
    return jsonify([{"category": row["category"], "count": row["count"]} for row in categories])


@app.route("/api/admin/trainers", methods=["GET"])
def admin_trainers():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admins WHERE token=?", (token,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "Unauthorized"}), 401

    cursor.execute("SELECT id, email, full_name, phone, department, created_at FROM trainers ORDER BY created_at DESC")
    trainers = cursor.fetchall()
    conn.close()
    return jsonify([dict(row) for row in trainers])


@app.route("/api/admin/conversations", methods=["GET"])
def admin_conversations():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admins WHERE token=?", (token,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "Unauthorized"}), 401

    cursor.execute("""
        SELECT c.id, c.message, c.response, c.created_at,
               t.email as trainer_email, t.full_name as trainer_name
        FROM conversations c
        LEFT JOIN trainers t ON c.trainer_id = t.id
        ORDER BY c.created_at DESC
        LIMIT 100
    """)
    convos = cursor.fetchall()
    conn.close()
    return jsonify([dict(row) for row in convos])


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)

