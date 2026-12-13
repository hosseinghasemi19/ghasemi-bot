import os
import time
import requests
from datetime import datetime
import pytz

# دریافت متغیرها از بخش تنظیمات سرور
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")
API_KEY = os.getenv("NERKH_API_KEY")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json"
}

def format_number(val):
    try:
        n = int(float(val))
        return f"{n:,}"
    except (ValueError, TypeError):
        return "—"

def get_jalali_date():
    tehran_tz = pytz.timezone("Asia/Tehran")
    now = datetime.now(tehran_tz)
    
    g_y = now.year
    g_m = now.month
    g_d = now.day

    g_days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    j_days_in_month = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]

    if (g_y % 4 == 0 and g_y % 100 != 0) or (g_y % 400 == 0):
        g_days_in_month[1] = 29

    gy = g_y - 1600
    gm = g_m - 1
    gd = g_d - 1

    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    for i in range(gm):
        g_day_no += g_days_in_month[i]
    g_day_no += gd

    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053

    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461

    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365

    for i in range(11):
        if j_day_no < j_days_in_month[i]:
            jm = i + 1
            jd = j_day_no + 1
            break
    else:
        jm = 12
        jd = j_day_no + 1

    weekdays = [
        "دوشنبه", "سه‌شنبه", "چهارشنبه",
        "پنج‌شنبه", "جمعه", "شنبه", "یک‌شنبه"
    ]
    weekday_fa = weekdays[now.weekday()]
    time_str = now.strftime("%H:%M")
    date_str = f"{jy:04d}/{jm:02d}/{jd:02d}"

    return weekday_fa, date_str, time_str

def fetch_data():
    try:
        res = requests.get("https://api.nerkh.io/v2/prices", headers=HEADERS, timeout=15)
        if res.status_code == 200:
            return res.json().get("data", {})
        print(f"Error fetching data: {res.status_code}")
    except Exception as e:
        print(f"Exception fetching data: {e}")
    return {}

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML"
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        return r.status_code == 200
    except Exception as e:
        print(f"Error sending message: {e}")
        return False

def job():
    data = fetch_data()
    if not data:
        print("No data received.")
        return

    weekday_fa, date_str, time_str = get_jalali_date()

    geram18 = format_number(data.get("geram18", {}).get("current"))
    mesghal = format_number(data.get("mesghal", {}).get("current"))
    gold_ounce = format_number(data.get("gold_ounce", {}).get("current"))
    sekke = format_number(data.get("sekke", {}).get("current"))
    nim = format_number(data.get("nim", {}).get("current"))
    rob = format_number(data.get("rob", {}).get("current"))
    gerami = format_number(data.get("gerami", {}).get("current"))
    usd = format_number(data.get("usd_buy", {}).get("current") or data.get("usd", {}).get("current"))

    msg = f"""🔬 <b>آزمایشگاه عیارسنجی و ری‌گیری قاسمی</b>
(شعبه تهران و مازندران - ساری)

📅 <b>{weekday_fa} {date_str}</b> | ⏰ ساعت: <b>{time_str}</b>

⚜️ <b>مظنه و طلا:</b>
🔸 آبشده (مثقال): <b>{mesghal}</b> تومان
🔸 طلای ۱۸ عیار: <b>{geram18}</b> تومان
🔸 انس جهانی طلا: <b>{gold_ounce}</b> دلار

🪙 <b>مسکوکات:</b>
🔹 سکه امامی: <b>{sekke}</b> تومان
🔹 نیم سکه: <b>{nim}</b> تومان
🔹 ربع سکه: <b>{rob}</b> تومان
🔹 سکه گرمی: <b>{gerami}</b> تومان

💵 <b>ارز:</b>
▫️ دلار آزاد: <b>{usd}</b> تومان

──────────────────
📍 <b>شعبه تهران:</b> بازار بزرگ، پاساژ تندیس
📍 <b>شعبه ساری:</b> خیابان ۱۸ دی، مجتمع میلاد
📞 011-44434146 | 09122194709
🆔 @Ghasemi_gold_assay"""

    success = send_telegram_message(msg)
    if success:
        print(f"Message sent at {time_str}")
    else:
        print(f"Failed to send at {time_str}")

if __name__ == "__main__":
    print("Ghasemi Bot Service Started...")
    while True:
        job()
        time.sleep(1800)  # هر ۳۰ دقیقه یکبار (۱۸۰۰ ثانیه)
