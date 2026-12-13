import os
import time
import threading
import requests
from datetime import datetime
import pytz
from http.server import HTTPServer, BaseHTTPRequestHandler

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
        return "-"

def get_jalali_date():
    tehran_tz = pytz.timezone("Asia/Tehran")
    now = datetime.now(tehran_tz)
    
    # تبدیل به تاریخ شمسی
    d = now.day
    m = now.month
    y = now.year

    g_days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0):
        g_days_in_month[1] = 29

    gy = y - 1600
    gm = m - 1
    gd = d - 1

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

    j_months = [31] * 6 + [30] * 5 + [29]
    jm = 0
    for i, days in enumerate(j_months):
        if j_day_no < days:
            jm = i + 1
            jd = j_day_no + 1
            break
        j_day_no -= days

    persian_months = [
        "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
        "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
    ]
    
    weekdays = [
        "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه", "شنبه", "یک‌شنبه"
    ]
    weekday_name = weekdays[now.weekday()]
    
    date_str = f"{weekday_name} {jd} {persian_months[jm - 1]} {jy}"
    time_str = now.strftime("%H:%M")
    return date_str, time_str

def fetch_and_post():
    try:
        url = "https://api.nerkh.io/v2/items"
        res = requests.get(url, headers=HEADERS, timeout=15)
        if res.status_code != 200:
            print("خطا در دریافت نرخ:", res.text)
            return

        data = res.json()
        items = {}
        for entry in data.get("data", []):
            code = entry.get("item", {}).get("slug")
            price = entry.get("price")
            if code and price is not None:
                items[code] = price

        date_str, time_str = get_jalali_date()

        # استخراج نرخ‌ها
        geram18 = format_number(items.get("geram18"))
        mesghal = format_number(items.get("mesghal"))
        emami = format_number(items.get("sekkeh_emami"))
        bahar = format_number(items.get("sekkeh_bahar"))
        nim = format_number(items.get("sekkeh_nim"))
        rob = format_number(items.get("sekkeh_rob"))
        gerami = format_number(items.get("sekkeh_gerami"))
        usd = format_number(items.get("usd"))
        eur = format_number(items.get("eur"))
        ons = format_number(items.get("ons"))

        # متن پیام نهایی بدون عیار ۲۱ و ۲۲
        message = (
            f"⚜️ **آزمایشگاه عیارسنجی و ری‌گیری قاسمی** ⚜️\n"
            f"📅 {date_str} | ساعت: {time_str}\n\n"
            f"🔸 **طلا**\n"
            f"▫️ یک گرم طلای ۱۸ عیار: {geram18} تومان\n"
            f"▫️ یک مثقال طلا: {mesghal} تومان\n"
            f"▫️ انس طلا: {ons} دلار\n\n"
            f"🪙 **سکه**\n"
            f"▫️ سکه امامی: {emami} تومان\n"
            f"▫️ سکه بهار آزادی: {bahar} تومان\n"
            f"▫️ نیم سکه: {nim} تومان\n"
            f"▫️ ربع سکه: {rob} تومان\n"
            f"▫️ سکه گرمی: {gerami} تومان\n\n"
            f"💵 **ارز**\n"
            f"▫️ دلار: {usd} تومان\n"
            f"▫️ یورو: {eur} تومان\n\n"
            f"📍 **شعب:**\n"
            f"تهران: بازار زرگرها، مجتمع ترنج، ط اول، پلاک ۴۹\n"
            f"ساری: بازار نرگسیه، پاساژ علمدار، ط دوم، پلاک ۲۱۱\n"
            f"☎️ 011-44434146 | 09122194709\n"
            f"🆔 @Ghasemi_gold_assay"
        )

        send_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": CHANNEL_ID,
            "text": message,
            "parse_mode": "Markdown"
        }
        r = requests.post(send_url, json=payload, timeout=15)
        print("ارسال به تلگرام:", r.status_code)

    except Exception as e:
        print("خطای اجرای ربات:", e)

def bot_loop():
    while True:
        fetch_and_post()
        time.sleep(1800)  # هر ۳۰ دقیقه یکبار

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Ghasemi Bot is running perfectly!".encode("utf-8"))

    def log_message(self, format, *args):
        return  # خاموش کردن لاگ اضافه وب‌سرور

if __name__ == "__main__":
    # اجرای حلقه ارسال تلگرام در پس‌زمینه
    t = threading.Thread(target=bot_loop, daemon=True)
    t.start()

    # وب‌سرور سبک فقط برای باز کردن پورت رندر و جلوگیری از خطای پورت
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"Server started on port {port}")
    server.serve_forever()
