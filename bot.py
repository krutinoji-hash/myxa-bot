import os
import time
import threading
from flask import Flask
import telebot
from google import genai

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
ADMIN_ID = 782233406

bot = telebot.TeleBot(TELEGRAM_TOKEN)
client = genai.Client(api_key=GEMINI_API_KEY)

MODELS_PRIORITY = [
    'gemini-2.5-flash-lite',
    'gemini-3-flash-preview',
    'gemini-3.8-flash',
    'gemini-2.0-flash',
    'gemini-2.0-flash-lite',
    'gemma-3-27b-it'
]

users = set()

app = Flask(__name__)

@app.route('/')
def home():
    return "Public AI Bot is running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def ask_gemini(prompt):
    last_error = None
    for model_name in MODELS_PRIORITY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt
            )
            return response.text
        except Exception as e:
            last_error = e
            err_str = str(e)
            if "404" in err_str or "NOT_FOUND" in err_str or "503" in err_str or "UNAVAILABLE" in err_str:
                continue
            raise e
            
    raise last_error

@bot.message_handler(commands=['start'])
def send_welcome(message):
    users.add(message.from_user.id)
    bot.reply_to(
        message, 
        "Привет! Я бесплатный ИИ-бот для всех. Задай мне любой вопрос — и я отвечу!"
    )

@bot.message_handler(commands=['stats'])
def send_stats(message):
    if message.from_user.id == ADMIN_ID:
        bot.reply_to(message, f"Уникальных пользователей с момента запуска: {len(users)}")

@bot.message_handler(commands=['models'])
def list_models(message):
    if message.from_user.id == ADMIN_ID:
        try:
            names = [m.name.replace('models/', '') for m in client.models.list() if 'gemini' in m.name or 'gemma' in m.name]
            bot.reply_to(message, "Доступные модели:\n" + "\n".join(names[:25]))
        except Exception as e:
            bot.reply_to(message, f"Ошибка: {e}")

@bot.message_handler(func=lambda message: True)
def handle_question(message):
    if not message.text:
        return
        
    users.add(message.from_user.id)
    bot.send_chat_action(message.chat.id, 'typing')
    
    try:
        answer = ask_gemini(message.text) or "ИИ не смог сгенерировать ответ на этот запрос."
        
        for i in range(0, len(answer), 4000):
            bot.reply_to(message, answer[i:i+4000])
            
    except Exception as e:
        if message.from_user.id == ADMIN_ID:
            bot.reply_to(message, f"Техническая ошибка ИИ:\n{e}")
        else:
            bot.reply_to(message, "Сейчас слишком много запросов, попробуй спросить через минуту!")

if __name__ == '__main__':
    threading.Thread(target=run_web, daemon=True).start()
    print("Публичный бот запущен!")
    
    while True:
        try:
            bot.remove_webhook()
            bot.polling(none_stop=True, skip_pending=True, interval=1, timeout=20)
        except Exception as e:
            print(f"Перезапуск бота из-за ошибки: {e}")
            time.sleep(5)
