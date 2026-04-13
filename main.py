import time
import requests
import threading
from bs4 import BeautifulSoup
import re
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
import json
import os
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# === НАСТРОЙКИ ===
BOT_TOKEN = "8608955449:AAF4QlTP15itGDAu5iPB2xupG-sPD1tHkuk"
# Укажите ваш URL (например, через ngrok или деплой)
WEB_APP_URL = "https://your-domain.com" 

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_settings.json")
REGIONS = {
    "Kyiv (city)": "649725", "Vinnytsia": "622232", "Volyn": "622240",
    "Dnipropetrovsk": "622248", "Donetsk": "622256", "Zhytomyr": "622264",
    "Zakarpattia": "622272", "Zaporizhzhia": "622280", "Ivano-Frankivsk": "622288",
    "Kyiv oblast": "622296", "Kirovohrad": "622304", "Luhansk": "622312",
    "Lviv": "622320", "Mykolaiv": "622328", "Odesa": "622336",
    "Poltava": "622344", "Rivne": "622352", "Sumy": "622360",
    "Ternopil": "622368", "Kharkiv": "622376", "Kherson": "622384",
    "Khmelnytskyi": "622392", "Cherkasy": "622400", "Chernivtsi": "622408",
    "Chernihiv": "622416", "Crimea": "622424"
}

BASE_URL_TEMPLATE = "https://www.uz.gov.ua/about/activity/electropostachannia/electro_consumers/temporary_shutdown/grafikiobmezhen/{}/"
MONTHS = ["січня","лютого","березня","квітня","травня","червня","липня","серпня","вересня","жовтня","листопада","грудня"]

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__, static_folder='.')
CORS(app)

# === СЕРВЕРНАЯ ЧАСТЬ ===
@app.route('/')
def index():
    # Файл должен называться webapp.html или переименуйте его в index.html
    return send_from_directory('.', 'webapp.html')

@app.route('/api/get_schedule')
def api_get_schedule():
    region_id = request.args.get('region_id')
    if not region_id:
        return jsonify({"error": "Missing region_id"}), 400
    
    schedule, date_text = get_schedule_data(region_id)
    
    # Находим имя региона по ID
    region_name = "Невідомий регіон"
    for name, rid in REGIONS.items():
        if rid == region_id:
            region_name = name
            break
            
    return jsonify({
        "schedule": schedule,
        "date": date_text if date_text else "Дата не вказана",
        "region_name": region_name
    })

def run_flask():
    # Поток для Flask
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

# === ЛОГИКА ПАРСИНГА ===
def normalize_time(text):
    return re.sub(r'(\d{1,2})[.,](\d{2})', r'\1:\2', text)

def is_time_slot(text):
    return bool(re.search(r'\d{1,2}[.,]\d{2}\s*[-–]\s*\d{1,2}[.,]\d{2}', text))

def get_schedule_data(region_id):
    url = BASE_URL_TEMPLATE.format(region_id)
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.encoding = 'utf-8'
        soup = BeautifulSoup(response.text, "html.parser")
        body = soup.find('div', class_='body') or soup.find('div', class_='content')
        if not body: return "⚠️ Графік не знайдено.", None

        date_elements = []
        for p in body.find_all(['p', 'span', 'h2']):
            text = p.get_text(strip=True)
            if any(m in text for m in MONTHS) and any(c.isdigit() for c in text):
                date_elements.append(text)

        tables = body.find_all('table')
        last_date = date_elements[-1] if date_elements else "дата невідома"

        result_a = []
        for table in tables:
            rows = table.find_all('tr')
            for i in range(len(rows) - 1):
                header_texts = [c.get_text(strip=True).lower() for c in rows[i].find_all('td')]
                data_cells = rows[i+1].find_all('td')
                
                if any('черга' in t for t in header_texts) and len(data_cells) == len(header_texts):
                    for col_idx, queue_name in enumerate(header_texts):
                        if 'черга' not in queue_name: continue
                        times = [normalize_time(p.get_text(strip=True)) for p in data_cells[col_idx].find_all('p') if is_time_slot(p.get_text(strip=True))]
                        clean_name = queue_name.replace('черга', '').strip()
                        result_a.append(f"{clean_name}. черга".ljust(11) + f" — {', '.join(times) if times else 'немає'}")
        
        if result_a: return "\n".join(result_a).strip(), last_date
        return "📊 Графік на сайті поки порожній або має новий формат.", last_date
    except Exception as e:
        return f"❌ Помилка: {str(e)}", None

# === КОМАНДЫ БОТА ===
@bot.message_handler(commands=['start'])
def start_command(message):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📱 Відкрити графік", web_app=WebAppInfo(url=WEB_APP_URL)))
    
    bot.send_message(
        message.chat.id, 
        "<b>Бот запущений!</b>\nНатисніть кнопку нижче, щоб відкрити графік відключень.", 
        reply_markup=markup, 
        parse_mode="HTML"
    )

# === ЗАПУСК ===
if __name__ == "__main__":
    # 1. Запуск Flask
    print("🌐 Запуск API сервера...")
    threading.Thread(target=run_flask, daemon=True).start()
    
    # 2. Запуск бота
    print("🤖 Бот запущений...")
    bot.infinity_polling()
