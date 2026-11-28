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

# Автоматически находим рабочую модель Gemini в твоём аккаунте
def get_working_model():
    try:
        for m in client.models.list():
            if 'gemini' in m.name and 'flash' in m.name and 'lite' not in m.name:
                return m.name.replace('models/', '')
    except Exception as e:
        print(f"Ошибка списка моделей: {e}")
    return 'gemini-3-flash-preview'

MODEL_NAME = get_working_model()
print(f"Выбрана модель: {MODEL_NAME}")

users = set()

app = Flask(__name__)

@app.route('/')
def home():
    return f"Public AI Bot is running! Model: {MODEL_NAME}"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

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
        bot.reply_to(message, f"Пользователей: {len(users)}\nАктивная модель: {MODEL_NAME}")

@bot.message_handler(func=lambda message: True)
def handle_question(message):
    if not message.text:
        return
        
    users.add(message.from_user.id)
    bot.send_chat_action(message.chat.id, 'typing')
    
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=message.text
        )
        answer = response.text or "ИИ не смог сгенерировать ответ на этот запрос."
        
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
