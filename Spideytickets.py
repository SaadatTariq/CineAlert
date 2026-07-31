import time
import datetime
import requests
from bs4 import BeautifulSoup

# ================= CONFIGURATION =================
TELEGRAM_BOT_TOKEN = "8895568229:AAG3v09xKfV41BnKhMuvrm1eqdiIgIJpfUk"
TELEGRAM_CHAT_ID = "8537917815"

CHECK_INTERVAL_MINUTES = 1

API_URL = "https://cineplex-ticket-api.cineplexbd.com/api/v1/get-shows"
SITE_URL = "https://ticket.cineplexbd.com/home"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:153.0) Gecko/20100101 Firefox/153.0",
    "Accept": "application/json",
    "Accept-Language": "en-GB,en;q=0.9",
    "Content-Type": "application/json",
    "device-key": "690ea8432b5d8f1596070cd3bd2b61e9b5a1b6c26d7e7292979078d3af3068fc",
    "application": "application/json",
    "appsource": "web",
    "Authorization": "Bearer 799951|CINE-TICKET-6GEtUY7U9inmTUJm4HcHARbTscQv6S4gXi98OdEJ806d0227",
    "Origin": "https://ticket.cineplexbd.com",
    "Referer": "https://ticket.cineplexbd.com/",
    "Connection": "keep-alive"
}

LOCATION_ID = 8    # Centrepoint, Uttara
MOVIE_ID = 1716       # Spider-Man: Brand New Day (2D)
# =================================================

def send_telegram_notification(message):
    telegram_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        response = requests.post(telegram_url, json=payload, timeout=10)
        if response.status_code != 200:
            print(f"❌ Telegram send error: {response.text}")
    except Exception as e:
        print(f"❌ Network error: {e}")

def check_date_for_hall3_vip(date_str):
    payload = {
        "location": LOCATION_ID,
        "movieId": MOVIE_ID,
        "showDate": date_str
    }
    
    try:
        res = requests.post(API_URL, headers=HEADERS, json=payload, timeout=15)
        
        if res.status_code == 200:
            raw_response = res.text
            raw_lower = raw_response.lower()
            
            has_hall3 = "hall 3" in raw_lower or "vip" in raw_lower
            has_430 = "4:30" in raw_lower or "16:30" in raw_lower

            # HTML structure check using BeautifulSoup
            soup = BeautifulSoup(raw_response, "html.parser")
            time_blocks = soup.find_all("div", class_="card-wrap ticket-time")

            if time_blocks:
                for block in time_blocks:
                    hall_title = block.find("h3")
                    if hall_title and "hall 3" in hall_title.text.lower():
                        anchors = block.find_all("a")
                        for a in anchors:
                            if "4:30" in a.text:
                                return True
                return False
            else:
                # Fallback to string matching if standard JSON array is returned
                return has_hall3 and has_430
                
        return False
    except Exception as e:
        print(f"Exception checking {date_str}: {e}")
        return False

def run_monitor_scan():
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] Scanning API for Hall 3 (VIP) 4:30 PM show (Aug 2nd & 3rd)...")

    aug2_live = check_date_for_hall3_vip("2026-08-02")
    aug3_live = check_date_for_hall3_vip("2026-08-03")

    # If August 2nd goes live, notify but DO NOT stop the loop
    if aug2_live and not aug3_live:
        alert_aug2 = (
            "🚨 *SPIDER-MAN TICKETS LIVE FOR AUGUST 2ND!* 🚨\n\n"
            "🎬 *Movie:* Spider-Man: Brand New Day (2D)\n"
            "📅 *Date:* August 2nd, 2026\n"
            "🏛️ *Hall:* Hall 3 (VIP)\n"
            "⏰ *Time:* 4:30 PM\n"
            "📍 *Location:* Centrepoint, Uttara\n\n"
            "ℹ️ *Note:* Loop is still running because August 3rd is not available yet!\n\n"
            f"👉 [BUY TICKETS NOW]({SITE_URL})"
        )
        print(f"\n🎯 [AUG 2 LIVE] Found Aug 2nd show at {now}! Continuing loop for Aug 3rd...")
        send_telegram_notification(alert_aug2)

    # Status update if neither (or only Aug 2nd) is available
    if not aug3_live:
        status_msg = (
            f"🔍 *Cineplex Check Complete* ({now})\n"
            f"• Target Showtime: `Hall 3 (VIP) @ 4:30 PM`\n"
            f"• 2nd August Available: `{'Yes' if aug2_live else 'No'}`\n"
            f"• 3rd August Available: `{'Yes' if aug3_live else 'No'}`\n\n"
            f"Status: *Waiting for Aug 3rd tickets.* Checking again in {CHECK_INTERVAL_MINUTES} min."
        )
        print(f"[{now}] Aug 3rd not live yet. Sending Telegram status update.")
        send_telegram_notification(status_msg)
        return False

    # IF AUGUST 3RD GOES LIVE: Fire final alert and STOP the loop
    else:
        final_alert = (
            "🎉 *TARGET ACQUIRED! AUGUST 3RD IS LIVE!* 🎉\n\n"
            "🎬 *Movie:* Spider-Man: Brand New Day (2D)\n"
            "📅 *Date:* August 3rd, 2026\n"
            "🏛️ *Hall:* Hall 3 (VIP)\n"
            "⏰ *Time:* 4:30 PM\n"
            "📍 *Location:* Centrepoint, Uttara\n\n"
            f"👉 [BUY TICKETS IMMEDIATELY]({SITE_URL})"
        )
        print("\n" + "=" * 60)
        print(f"🎯 AUGUST 3RD HALL 3 (VIP) 4:30 PM CONFIRMED AT {now}!")
        print("=" * 60 + "\n")
        
        send_telegram_notification(final_alert)
        return True

def main():
    print("🚀 Starting Star Cineplex Dual-Date Monitor...")
    send_telegram_notification(
        "🤖 *Dual-Date Monitor Active!*\nChecking **Hall 3 VIP @ 4:30 PM** for both **Aug 2nd and Aug 3rd**. Loop will only stop when **Aug 3rd** is detected!"
    )

    while True:
        target_found = run_monitor_scan()
        if target_found:
            print("August 3rd show detected! Script stopping.")
            break
        time.sleep(CHECK_INTERVAL_MINUTES * 60)

if __name__ == "__main__":
    main()