import sqlite3

conn = sqlite3.connect("kttc.db")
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

conn.commit()
conn.close()

print("Database created successfully.")