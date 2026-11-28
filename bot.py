import os
import time
import threading
from flask import Flask
import telebot
from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
ADMIN_ID = 782233406

bot = telebot.TeleBot(TELEGRAM_TOKEN)
client = genai.Client(api_key=GEMINI_API_KEY)

# Самые быстрые актуальные модели по приоритету
MODELS_PRIORITY = [
    'gemini-3.5-flash-lite',
    'gemini-3.5-flash',
    'gemini-3-flash-preview',
    'gemma-3-27b-it'
]
active_model = None

users = set()

app = Flask(__name__)

@app.route('/')
def home():
    return f"Turbo AI Bot is running! Model: {active_model or 'auto'}"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

FAST_CONFIG = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_budget=0)
)

def stream_and_reply(message, sent_msg):
    global active_model
    models_to_try = [active_model] + [m for m in MODELS_PRIORITY if m != active_model] if active_model else MODELS_PRIORITY
    
    last_error = None
    for model_name in models_to_try:
        for use_fast_config in (True, False):
            try:
                kwargs = {'model': model_name, 'contents': message.text}
                if use_fast_config:
                    kwargs['config'] = FAST_CONFIG
                    
                stream = client.models.generate_content_stream(**kwargs)
                
                full_text = ""
                last_update = time.time()
                
                for chunk in stream:
                    if chunk.text:
                        if not active_model:
                            active_model = model_name
                        full_text += chunk.text
                        if time.time() - last_update > 1.2 and len(full_text) < 4000:
                            try:
                                bot.edit_message_text(
                                    chat_id=message.chat.id,
                                    message_id=sent_msg.message_id,
                                    text=full_text + " ▌"
                                )
                                last_update = time.time()
                            except Exception:
                                pass
                
                if not full_text:
                    full_text = "ИИ не смог сгенерировать ответ на этот запрос."
                    
                bot.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=sent_msg.message_id,
                    text=full_text[:4000]
                )
                
                for i in range(4000, len(full_text), 4000):
                    bot.send_message(message.chat.id, full_text[i:i+4000])
                return
                
            except Exception as e:
                last_error = e
                err_str = str(e)
                # Если модель не поддерживает FAST_CONFIG, сразу пробуем её же без конфига
                if use_fast_config and ("400" in err_str or "INVALID_ARGUMENT" in err_str):
                    continue
                # Если модель не найдена (404) или перегружена (503), переходим к следующей модели
                if any(code in err_str for code in ["404", "NOT_FOUND", "503", "UNAVAILABLE"]):
                    break
                raise e
                
    raise last_error

@bot.message_handler(commands=['start'])
def send_welcome(message):
    users.add(message.from_user.id)
    bot.reply_to(
        message, 
        "Привет! Я быстрый ИИ-бот для всех. Задай мне любой вопрос — отвечу за секунду!"
    )

@bot.message_handler(commands=['stats'])
def send_stats(message):
    if message.from_user.id == ADMIN_ID:
        bot.reply_to(message, f"Пользователей: {len(users)}\nБыстрая модель: {active_model or 'ещё не выбрана'}")

@bot.message_handler(func=lambda message: True)
def handle_question(message):
    if not message.text:
        return
        
    users.add(message.from_user.id)
    sent_msg = bot.reply_to(message, "⚡")
    
    try:
        stream_and_reply(message, sent_msg)
    except Exception as e:
        err_text = f"Техническая ошибка ИИ:\n{e}" if message.from_user.id == ADMIN_ID else "Сейчас слишком много запросов, попробуй спросить через минуту!"
        try:
            bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=sent_msg.message_id,
                text=err_text
            )
        except Exception:
            bot.reply_to(message, err_text)

if __name__ == '__main__':
    threading.Thread(target=run_web, daemon=True).start()
    print("Турбо-бот запущен!")
    
    while True:
        try:
            bot.remove_webhook()
            bot.polling(none_stop=True, skip_pending=True, interval=0.5, timeout=20)
        except Exception as e:
            print(f"Перезапуск бота из-за ошибки: {e}")
            time.sleep(5)
