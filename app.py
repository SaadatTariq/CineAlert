import os
import sqlite3
import datetime
import requests
from flask import Flask, render_template, request, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# Load variables from .env file into os.environ
load_dotenv()

app = Flask(__name__)

# Config - Strict retrieval from Environment Variables
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
DEVICE_KEY = os.getenv("CINEPLEX_DEVICE_KEY")
AUTH_BEARER = os.getenv("CINEPLEX_AUTH_BEARER")

DB_NAME = "alerts.db"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:153.0) Gecko/20100101 Firefox/153.0",
    "Accept": "application/json",
    "Content-Type": "application/json",
    "device-key": DEVICE_KEY,
    "appsource": "web",
    "Authorization": AUTH_BEARER,
    "Origin": "https://ticket.cineplexbd.com",
    "Referer": "https://ticket.cineplexbd.com/"
}

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location_id INTEGER,
            location_name TEXT,
            movie_id INTEGER,
            movie_name TEXT,
            show_date TEXT,
            hall TEXT,
            show_time TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# --- TELEGRAM HELPER ---
def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram keys missing from environment!")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Telegram error: {e}")

# --- CINEPLEX API HELPERS ---
def fetch_dates(location_id=8):
    url = "https://cineplex-ticket-api.cineplexbd.com/api/v1/get-showdate"
    try:
        res = requests.post(url, headers=HEADERS, json={"location": location_id}, timeout=10)
        return res.json()
    except Exception as e:
        print(f"Error fetching dates: {e}")
        return []

def fetch_shows(location_id, movie_id, show_date):
    url = "https://cineplex-ticket-api.cineplexbd.com/api/v1/get-shows"
    payload = {"location": location_id, "movieId": movie_id, "showDate": show_date}
    try:
        res = requests.post(url, headers=HEADERS, json=payload, timeout=10)
        return res.text
    except Exception as e:
        print(f"Error fetching shows: {e}")
        return ""

# --- BACKGROUND MONITORING WORKER ---
def check_all_alerts():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, location_id, location_name, movie_id, movie_name, show_date, hall, show_time FROM alerts WHERE is_active = 1")
    alerts = cursor.fetchall()

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] Running background check on {len(alerts)} active alert(s)...")

    for alert in alerts:
        alert_id, loc_id, loc_name, m_id, m_name, s_date, hall, s_time = alert
        
        raw_res = fetch_shows(loc_id, m_id, s_date)
        raw_lower = raw_res.lower()

        match_found = False
        if hall.lower() in raw_lower and s_time.lower() in raw_lower:
            soup = BeautifulSoup(raw_res, "html.parser")
            time_blocks = soup.find_all("div", class_="card-wrap ticket-time")
            if time_blocks:
                for block in time_blocks:
                    h3 = block.find("h3")
                    if h3 and hall.lower() in h3.text.lower():
                        for a in block.find_all("a"):
                            if s_time.lower() in a.text.lower():
                                match_found = True
                                break
            else:
                match_found = True

        if match_found:
            msg = (
                f"🚨 *REMINDER ALERT MATCHED!* 🚨\n\n"
                f"🎬 *Movie:* {m_name}\n"
                f"📅 *Date:* {s_date}\n"
                f"🏛️ *Hall:* {hall}\n"
                f"⏰ *Showtime:* {s_time}\n"
                f"📍 *Location:* {loc_name}\n\n"
                f"👉 [BUY TICKETS NOW](https://ticket.cineplexbd.com/home)"
            )
            send_telegram(msg)
            # Deactivate alert after hit
            cursor.execute("UPDATE alerts SET is_active = 0 WHERE id = ?", (alert_id,))
            conn.commit()

    conn.close()

# Scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(check_all_alerts, 'interval', minutes=1)
scheduler.start()

# --- ROUTES ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/alerts", methods=["GET", "POST", "DELETE"])
def handle_alerts():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    if request.method == "GET":
        cursor.execute("SELECT id, location_name, movie_name, show_date, hall, show_time, is_active FROM alerts ORDER BY id DESC")
        rows = cursor.fetchall()
        alerts = [
            {"id": r[0], "location": r[1], "movie": r[2], "date": r[3], "hall": r[4], "time": r[5], "active": bool(r[6])}
            for r in rows
        ]
        conn.close()
        return jsonify(alerts)

    elif request.method == "POST":
        data = request.json
        cursor.execute('''
            INSERT INTO alerts (location_id, location_name, movie_id, movie_name, show_date, hall, show_time)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (data["location_id"], data["location_name"], data["movie_id"], data["movie_name"], data["show_date"], data["hall"], data["show_time"]))
        conn.commit()
        alert_id = cursor.lastrowid
        conn.close()

        send_telegram(
            f"🔔 *New Reminder Set!*\n• Movie: `{data['movie_name']}`\n• Date: `{data['show_date']}`\n• Hall: `{data['hall']}` @ `{data['show_time']}`"
        )
        return jsonify({"success": True, "id": alert_id})

    elif request.method == "DELETE":
        alert_id = request.args.get("id")
        cursor.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
        conn.commit()
        conn.close()
        return jsonify({"success": True})

    # Fallback return so Pyright / Pylance knows it never returns None
    return jsonify({"error": "Invalid method"}), 400

@app.route("/api/get-shows", methods=["POST"])
def get_shows():
    data = request.json
    raw_html = fetch_shows(data["location"], data["movieId"], data["showDate"])
    
    # Parse HTML into structured JSON for frontend render
    soup = BeautifulSoup(raw_html, "html.parser")
    time_blocks = soup.find_all("div", class_="card-wrap ticket-time")
    
    schedules = []
    for block in time_blocks:
        h3 = block.find("h3")
        hall_title = h3.text.strip() if h3 else "Standard Hall"
        times = [a.text.strip() for a in block.find_all("a")]
        schedules.append({"hall": hall_title, "times": times})
        
    return jsonify({"schedules": schedules})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)