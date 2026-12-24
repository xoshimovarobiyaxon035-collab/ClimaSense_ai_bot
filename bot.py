import telebot
from telebot import types
import requests
import sqlite3
import schedule
import time
import threading
import os
from flask import Flask
from concurrent.futures import ThreadPoolExecutor

TOKEN = "9291473738:AAFdyhcnCS67pt8q1bq5NvDJJ17-YSNBgNU"
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

@app.route('/')
def home():
    return "SkyCast AI Bot is running 24/7!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

session = requests.Session()
session.headers.update({"User-Agent": "SkyCastAI-Bot/1.0 (https://github.com)"})

def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS users (chat_id INTEGER PRIMARY KEY, lang TEXT, lat REAL, lon REAL)")
    conn.commit()
    conn.close()

init_db()

def save_user_lang(chat_id, lang):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (chat_id, lang) VALUES (?, ?)", (chat_id, lang))
    cursor.execute("UPDATE users SET lang = ? WHERE chat_id = ?", (lang, chat_id))
    conn.commit()
    conn.close()

def save_user_location(chat_id, lat, lon):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET lat = ?, lon = ? WHERE chat_id = ?", (lat, lon, chat_id))
    conn.commit()
    conn.close()

def get_user(chat_id):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT lang, lat, lon FROM users WHERE chat_id = ?", (chat_id,))
    row = cursor.fetchone()
    conn.close()
    return row

TEXTS = {
    "uz": {
        "ask_loc": "Til saqlandi! ✅\nEndi ob-havo va havo sifatini bilish hamda har kuni ertalab avtomatik ma'lumot olish uchun lokatsiyangizni yuboring:",
        "btn_loc": "📍 Lokatsiyani yuborish",
        "btn_now": "🔄 Hozirgi ob-havo",
        "saved_daily": "✅ Lokatsiyangiz saqlandi! Endi har kuni ertalab soat 07:30 da sizga ob-havo tahlilini yuborib turaman.",
        "report": "🌍 **Sizning hududingiz uchun tahlil:**\n\n🌡 Harorat: **{temp}°C**\n💨 Shamol: **{wind} km/soat**\n🌫 Havo sifati (PM2.5): **{pm25} µg/m³**\n\n💡 **AI Tavsiya:** {advice}",
        "error": "⚠️ Ob-havo serveriga ulanishda xatolik yuz berdi. Birozdan so'ng qayta urinib ko'ring."
    },
    "ru": {
        "ask_loc": "Язык сохранен! ✅\nОтправьте локацию, чтобы узнать погоду и получать ежедневный прогноз по утрам:",
        "btn_loc": "📍 Отправить локацию",
        "btn_now": "🔄 Текущая погода",
        "saved_daily": "✅ Локация сохранена! Теперь каждое утро в 07:30 я буду присылать вам прогноз.",
        "report": "🌍 **Анализ для вашего региона:**\n\n🌡 Температура: **{temp}°C**\n💨 Ветер: **{wind} км/ч**\n🌫 Качество воздуха (PM2.5): **{pm25} µg/m³**\n\n💡 **AI Совет:** {advice}",
        "error": "⚠️ Ошибка подключения к серверу погоды. Попробуйте позже."
    },
    "en": {
        "ask_loc": "Language saved! ✅\nShare your location to get current weather and daily morning updates:",
        "btn_loc": "📍 Share Location",
        "btn_now": "🔄 Current Weather",
        "saved_daily": "✅ Location saved! I will now send you daily weather analytics every morning at 07:30.",
        "report": "🌍 **Weather & Air Quality Report:**\n\n🌡 Temperature: **{temp}°C**\n💨 Wind Speed: **{wind} km/h**\n🌫 Air Quality (PM2.5): **{pm25} µg/m³**\n\n💡 **AI Recommendation:** {advice}",
        "error": "⚠️ Could not connect to the weather server. Please try again shortly."
    }
}

def get_smart_advice(temp, wind, pm25, lang):
    advice_list = []
    if lang == "uz":
        if temp < 5: advice_list.append("Havo sovuq, issiq kiyining.")
        elif temp > 30: advice_list.append("Havo issiq, ko'proq suv iching.")
        else: advice_list.append("Harorat sayr qilish uchun qulay.")
        if pm25 > 35: advice_list.append("Havoda chang zarralari (PM2.5) yuqori, niqob taqish tavsiya etiladi.")
        else: advice_list.append("Havo toza, nafas olish uchun xavfsiz.")
        if wind > 25: advice_list.append("Shamol kuchli bo'lishi kutilmoqda.")
    elif lang == "ru":
        if temp < 5: advice_list.append("Холодно, одевайтесь теплее.")
        elif temp > 30: advice_list.append("Жарко, пейте больше воды.")
        else: advice_list.append("Температура комфортная для прогулок.")
        if pm25 > 35: advice_list.append("Высокий уровень пыли (PM2.5), рекомендуется надеть маску.")
        else: advice_list.append("Воздух чистый и безопасный.")
        if wind > 25: advice_list.append("Ожидается сильный ветер.")
    else:
        if temp < 5: advice_list.append("It's cold outside, wear warm clothes.")
        elif temp > 30: advice_list.append("It's hot, stay hydrated.")
        else: advice_list.append("Temperature is comfortable for outdoor activities.")
        if pm25 > 35: advice_list.append("High PM2.5 dust levels detected, wearing a mask is advised.")
        else: advice_list.append("Air quality is clean and safe.")
        if wind > 25: advice_list.append("Strong winds expected.")
    return " ".join(advice_list)

def fetch_weather_report(lat, lon, lang):
    temp = None
    wind = None
    pm25 = 12.0

    # 1-manba: Open-Meteo
    try:
        base_w = "".join(["https", "://", "api.", "open-meteo", ".com/v1/forecast"])
        base_a = "".join(["https", "://", "air-quality-api.", "open-meteo", ".com/v1/air-quality"])
        w_res = session.get(base_w, params={"latitude": lat, "longitude": lon, "current": "temperature_2m,wind_speed_10m"}, timeout=8)
        if w_res.status_code == 200:
            w_data = w_res.json()
            temp = w_data["current"]["temperature_2m"]
            wind = w_data["current"]["wind_speed_10m"]
        a_res = session.get(base_a, params={"latitude": lat, "longitude": lon, "current": "pm2_5"}, timeout=8)
        if a_res.status_code == 200:
            pm25 = a_res.json().get("current", {}).get("pm2_5", 12.0)
    except Exception as e:
        print("Open-Meteo xato:", e, flush=True)

    # 2-manba (zaxira): MET Norway (yr.no)
    if temp is None:
        try:
            met_url = "".join(["https", "://", "api.", "met.no", "/weatherapi/locationforecast/2.0/compact"])
            m_res = session.get(met_url, params={"lat": round(lat, 4), "lon": round(lon, 4)}, timeout=10)
            if m_res.status_code == 200:
                details = m_res.json()["properties"]["timeseries"][0]["data"]["instant"]["details"]
                temp = details["air_temperature"]
                wind = round(details["wind_speed"] * 3.6, 1)
        except Exception as e:
            print("MET Norway xato:", e, flush=True)

    if temp is not None:
        advice = get_smart_advice(temp, wind, pm25, lang)
        return TEXTS[lang]["report"].format(temp=temp, wind=wind, pm25=pm25, advice=advice)
    return TEXTS[lang]["error"]

@bot.message_handler(commands=['start'])
def send_welcome(message):
    markup = types.InlineKeyboardMarkup(row_width=3)
    markup.add(
        types.InlineKeyboardButton("🇺🇿 O'zbek", callback_data="lang_uz"),
        types.InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
        types.InlineKeyboardButton("🇬🇧 English", callback_data="lang_en")
    )
    bot.send_message(message.chat.id, "Tilni tanlang / Выберите язык / Choose language:", reply_markup=markup)

@bot.message_handler(commands=['stats'])
def send_stats(message):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE lat IS NOT NULL")
    active_users = cursor.fetchone()[0]
    cursor.execute("SELECT lang, COUNT(*) FROM users GROUP BY lang")
    langs = dict(cursor.fetchall())
    conn.close()
    stats_text = (
        f"📊 **SkyCast AI — Foydalanuvchilar statistikasi:**\n\n"
        f"👥 Jami foydalanuvchilar: **{total_users} ta**\n"
        f"📍 Lokatsiya yuborganlar (faol): **{active_users} ta**\n\n"
        f"🌐 **Tillar bo'yicha taqsimot:**\n"
        f"🇺🇿 O'zbek: **{langs.get('uz', 0)} ta**\n"
        f"🇷🇺 Русский: **{langs.get('ru', 0)} ta**\n"
        f"🇬🇧 English: **{langs.get('en', 0)} ta**"
    )
    bot.send_message(message.chat.id, stats_text, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith("lang_"))
def callback_language(call):
    lang = call.data.split("_")[1]
    save_user_lang(call.message.chat.id, lang)
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton(TEXTS[lang]["btn_loc"], request_location=True))
    markup.add(types.KeyboardButton(TEXTS[lang]["btn_now"]))
    bot.send_message(call.message.chat.id, TEXTS[lang]["ask_loc"], reply_markup=markup)

@bot.message_handler(content_types=['location'])
def handle_location(message):
    chat_id = message.chat.id
    user = get_user(chat_id)
    lang = user[0] if user else "uz"
    lat, lon = message.location.latitude, message.location.longitude
    save_user_location(chat_id, lat, lon)
    report = fetch_weather_report(lat, lon, lang)
    bot.send_message(chat_id, f"{report}\n\n{TEXTS[lang]['saved_daily']}", parse_mode="Markdown")

@bot.message_handler(func=lambda message: message.text in ["🔄 Hozirgi ob-havo", "🔄 Текущая погода", "🔄 Current Weather"])
def handle_refresh(message):
    chat_id = message.chat.id
    user = get_user(chat_id)
    if user and user[1] is not None:
        report = fetch_weather_report(user[1], user[2], user[0])
        bot.send_message(chat_id, report, parse_mode="Markdown")

def send_daily_updates():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT chat_id, lang, lat, lon FROM users WHERE lat IS NOT NULL")
    users = cursor.fetchall()
    conn.close()
    for chat_id, lang, lat, lon in users:
        try:
            report = fetch_weather_report(lat, lon, lang)
            bot.send_message(chat_id, report, parse_mode="Markdown")
        except Exception as e:
            print(f"Xatolik ({chat_id}): {e}", flush=True)

schedule.every().day.at("02:30").do(send_daily_updates)

def run_scheduler():
    while True:
        schedule.run_pending()
        time.sleep(30)

def run_bot():
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Bot xatoligi:", e, flush=True)
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_scheduler, daemon=True).start()
    threading.Thread(target=run_bot, daemon=True).start()
    run_flask()
