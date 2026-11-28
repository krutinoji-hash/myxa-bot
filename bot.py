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

MODELS_PRIORITY = [
    'gemini-2.5-flash-lite',
    'gemini-2.0-flash-lite',
    'gemini-2.0-flash',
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

# Отключаем долгие "размышления" ИИ для мгновенного старта ответа
FAST_CONFIG = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_budget=0)
)

def stream_gemini(prompt):
    global active_model
    models_to_try = [active_model] + [m for m in MODELS_PRIORITY if m != active_model] if active_model else MODELS_PRIORITY
    
    last_error = None
    for model_name in models_to_try:
        try:
            # Используем стриминг (ответ идёт по частям в реальном времени)
            response_stream = client.models.generate_content_stream(
                model=model_name,
                contents=prompt,
                config=FAST_CONFIG
            )
            active_model = model_name
            return response_stream
        except Exception as e:
            last_error = e
            err_str = str(e)
            if any(code in err_str for code in ["404", "NOT_FOUND", "503", "UNAVAILABLE", "400"]):
                # Если модель не поддерживает thinking_config, пробуем без него
                try:
                    response_stream = client.models.generate_content_stream(
                        model=model_name,
                        contents=prompt
                    )
                    active_model = model_name
                    return response_stream
                except Exception as e2:
                    last_error = e2
                    continue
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
    
    # Мгновенно отвечаем, чтобы пользователь сразу видел реакцию
    sent_msg = bot.reply_to(message, "⚡ Думаю...")
    
    try:
        stream = stream_gemini(message.text)
        full_text = ""
        last_update = time.time()
        
        for chunk in stream:
            if chunk.text:
                full_text += chunk.text
                # Обновляем сообщение в Telegram каждые 1.2 секунды (чтобы не словить лимит Telegram)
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
            
        # Финальное обновление готовым текстом
        bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=sent_msg.message_id,
            text=full_text[:4000]
        )
        
        # Если ответ длиннее 4000 символов — досылаем остаток
        for i in range(4000, len(full_text), 4000):
            bot.send_message(message.chat.id, full_text[i:i+4000])
            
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
