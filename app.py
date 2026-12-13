import html
import logging
import math
import os
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests

# تنظیمات از متغیرهای محیطی خوانده می‌شوند.
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")
API_KEY = os.getenv("NERKH_API_KEY")
NERKH_API_URL = os.getenv("NERKH_API_URL", "https://api.nerkh.pro/v2/items")
REQUEST_TIMEOUT = 15
POST_INTERVAL_SECONDS = 1800

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(),
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ghasemi_bot")

ITEM_CONFIG = [
    ("price_dollar_rl", "دلار آمریکا (تهران)", "تومان"),
    ("price_eur", "یورو", "تومان"),
    ("price_aed", "درهم امارات", "تومان"),
    ("geram18", "طلای ۱۸ عیار", "تومان"),
    ("geram24", "طلای ۲۴ عیار", "تومان"),
    ("mesghal", "مثقال طلا", "تومان"),
    ("sekeb", "سکه طرح جدید (امامی)", "تومان"),
    ("sekeb_bahar", "سکه بهار آزادی", "تومان"),
    ("nim", "نیم سکه", "تومان"),
    ("rob", "ربع سکه", "تومان"),
    ("gerami", "سکه گرمی", "تومان"),
    ("ons", "انس جهانی طلا", "دلار"),
    ("crypto_btc", "بیت‌کوین", "دلار"),
    ("crypto_eth", "اتریوم", "دلار"),
    ("crypto_usdt", "تتر (USDT)", "تومان"),
]


def validate_environment():
    missing = [name for name, value in (
        ("TELEGRAM_BOT_TOKEN", BOT_TOKEN),
        ("TELEGRAM_CHANNEL_ID", CHANNEL_ID),
        ("NERKH_API_KEY", API_KEY),
    ) if not value or not value.strip()]
    if missing:
        logger.error("ارسال نرخ غیرفعال است؛ متغیرهای لازم تنظیم نشده‌اند: %s", ", ".join(missing))
        return False
    return True


def format_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(str(value).replace(",", "").strip())
        if not math.isfinite(number) or number < 0:
            return None
        return f"{int(number):,}"
    except (ValueError, TypeError, OverflowError):
        return None


def gregorian_to_jalali(gy, gm, gd):
    """تبدیل تاریخ میلادی به شمسی با الگوریتم استاندارد، بدون وابستگی اضافی."""
    g_days_in_month = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    j_days_in_month = (31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29)
    gy2 = gy - 1600
    gm2 = gm - 1
    gd2 = gd - 1
    g_day_no = 365 * gy2 + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
    for i in range(gm2):
        g_day_no += g_days_in_month[i]
    if gm2 > 1 and ((gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0):
        g_day_no += 1
    g_day_no += gd2
    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365
    for jm, days in enumerate(j_days_in_month, start=1):
        if j_day_no < days:
            return jy, jm, j_day_no + 1
        j_day_no -= days
    raise ValueError("Invalid date conversion")


def tehran_now():
    # Asia/Tehran is UTC+03:30 in the present period; this avoids pytz/zoneinfo deps.
    # The fixed offset keeps deploys dependency-free and handles current timestamps.
    return datetime.now(timezone(timedelta(hours=3, minutes=30)))


def get_jalali_date():
    now = tehran_now()
    jy, jm, jd = gregorian_to_jalali(now.year, now.month, now.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d}", now.strftime("%H:%M")


def _unwrap_items(data):
    """قبول پاسخ‌های لیستی و envelopeهای items/data شناخته‌شده در کد قبلی."""
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        if isinstance(data.get("items"), list):
            rows = data["items"]
        elif isinstance(data.get("data"), list):
            rows = data["data"]
        elif isinstance(data.get("data"), dict) and isinstance(data["data"].get("items"), list):
            rows = data["data"]["items"]
        elif any(slug in data for slug, _, _ in ITEM_CONFIG):
            return {str(k).lower(): v for k, v in data.items()}
        else:
            raise ValueError("پاسخ JSON قالب شناخته‌شده‌ای ندارد")
    else:
        raise ValueError("نوع پاسخ JSON پشتیبانی نمی‌شود")
    result = {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        slug = item.get("slug") or item.get("key") or item.get("id") or item.get("symbol")
        if slug is not None:
            result[str(slug).lower()] = item
    return result


def fetch_nerkh_items():
    headers = {"Authorization": f"Bearer {API_KEY}", "Accept": "application/json",
               "User-Agent": "GhasemiBot/1.0"}
    try:
        response = requests.get(NERKH_API_URL, headers=headers, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return _unwrap_items(response.json())
    except requests.exceptions.HTTPError as exc:
        logger.error("API نرخ پاسخ HTTP ناموفق داد: %s", exc.response.status_code if exc.response else "نامشخص")
    except requests.exceptions.RequestException as exc:
        logger.error("خطای ارتباط با API نرخ: %s", exc.__class__.__name__)
    except (ValueError, TypeError) as exc:
        logger.error("پاسخ API نرخ قابل‌پردازش نیست: %s", exc)
    return None


def extract_price(item):
    if isinstance(item, (int, float, str)) and not isinstance(item, bool):
        return item
    if isinstance(item, dict):
        for key in ("p", "price", "current_price", "rate", "value", "close", "last"):
            if item.get(key) is not None:
                return item[key]
    return None


def build_message(items_dict):
    if not isinstance(items_dict, dict):
        return None
    date_str, time_str = get_jalali_date()
    lines = ["📊 <b>آخرین نرخ‌های بازار ارز، طلا و سکه</b>",
             f"📅 تاریخ: <code>{html.escape(date_str)}</code> | ⏰ ساعت: <code>{html.escape(time_str)}</code>",
             "━━━━━━━━━━━━━━━━━━━━"]
    for slug, label, unit in ITEM_CONFIG:
        item = items_dict.get(slug.lower())
        if item is None:
            continue
        price = format_number(extract_price(item))
        if price is not None:
            lines.append(f"🔹 <b>{html.escape(label)}:</b> {price} {html.escape(unit)}")
    if len(lines) == 3:
        logger.warning("هیچ قیمت معتبر و شناخته‌شده‌ای از API دریافت نشد؛ پیام ارسال نمی‌شود")
        return None
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    if CHANNEL_ID and CHANNEL_ID.startswith("@"):
        lines.append(f"🆔 @{html.escape(CHANNEL_ID[1:])}")
    else:
        lines.append("🤖 <i>Ghasemi Rates Bot</i>")
    return "\n".join(lines)


def send_to_telegram(message_text):
    if not message_text or not BOT_TOKEN or not CHANNEL_ID:
        return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHANNEL_ID, "text": message_text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    try:
        response = requests.post(url, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError:
            logger.error("تلگرام پاسخ JSON معتبر برنگرداند")
            return False
        if not isinstance(body, dict) or body.get("ok") is not True:
            description = body.get("description", "بدون توضیح") if isinstance(body, dict) else "پاسخ نامعتبر"
            logger.error("تلگرام ارسال را نپذیرفت: %s", description)
            return False
        logger.info("پیام نرخ با موفقیت به تلگرام ارسال شد")
        return True
    except requests.exceptions.RequestException as exc:
        logger.error("ارسال به تلگرام ناموفق بود: %s", exc.__class__.__name__)
        return False


def fetch_and_post():
    items = fetch_nerkh_items()
    message = build_message(items)
    if message is not None:
        send_to_telegram(message)


def bot_loop():
    while True:
        try:
            fetch_and_post()
        except Exception:
            logger.exception("اجرای چرخه دریافت و ارسال نرخ با خطا روبه‌رو شد")
        time.sleep(POST_INTERVAL_SECONDS)


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Ghasemi Bot is running perfectly!".encode("utf-8"))

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    if validate_environment():
        threading.Thread(target=bot_loop, daemon=True, name="rate-poster").start()
    port = int(os.environ.get("PORT", "8080"))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    logger.info("Health server started on port %d", port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Health server stopped")
