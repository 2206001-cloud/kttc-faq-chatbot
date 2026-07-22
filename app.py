from flask import Flask, render_template, request, jsonify
import sqlite3

app = Flask(__name__)

# Home page (User Chatbot)
@app.route("/")
def home():
    return render_template("index.html")

# Admin Dashboard
@app.route("/admin")
def admin():
    return render_template("admin.html")

# FAQ Management
@app.route("/faq")
def faq():
    return render_template("faq.html")

# Users
@app.route("/users")
def users():
    return render_template("users.html")

# Live Chat
@app.route("/livechat")
def livechat():
    return render_template("livechat.html")

# Conversations
@app.route("/conversations")
def conversations():
    return render_template("conversations.html")

# Settings
@app.route("/settings")
def settings():
    return render_template("settings.html")

# Login
@app.route("/login")
def login():
    return render_template("login.html")

# Logout
@app.route("/logout")
def logout():
    return render_template("logout.html")

# Get FAQs
@app.route("/get_faqs")
def get_faqs():
    conn = sqlite3.connect("kttc.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM faqs")
    faqs = cursor.fetchall()
    conn.close()
    return jsonify([dict(row) for row in faqs])

# Add FAQ
@app.route("/add_faq", methods=["POST"])
def add_faq():
    data = request.json

    conn = sqlite3.connect("kttc.db")
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO faqs(question,answer,category,status) VALUES(?,?,?,?)",
        (
            data["question"],
            data["answer"],
            data["category"],
            data["status"]
        )
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "FAQ Added"})

if __name__ == "__main__":
    app.run(debug=True)
@app.route("/chat", methods=["POST"])
def chat():

    data = request.json
    user_message = data["message"].lower()

    conn = sqlite3.connect("kttc.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM faqs WHERE status='Active'")
    faqs = cursor.fetchall()

    conn.close()

    for faq in faqs:
        if faq["question"].lower() in user_message or user_message in faq["question"].lower():
            return jsonify({
                "reply": faq["answer"]
            })

    return jsonify({
        "reply":"Sorry, I couldn't find that information. Please contact KTTC administration."
    })