import telebot
from dotenv import load_dotenv
import os
import json
from pathlib import Path
import tempfile

from vision import extract_transactions
from main import run_turn, conversations
load_dotenv()


bot = telebot.TeleBot(token=os.environ["TELEGRAM_TOKEN"], threaded=False)

ALLOWED_IDS = {int(x) for x in os.environ.get("ALLOWED_IDS", "").split(",") if x.strip()}

def is_allowed(message):
    return message.chat.type == "private" and message.from_user.id in ALLOWED_IDS

ALLOWED_FILES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf"}
MAX_SIZE = 20 * 1024 * 1024

def send(chat_id, message):

    if not message or not message.strip():
        message = "empty text"

    bot.send_message(chat_id, message)


@bot.message_handler(commands=["start"], func=is_allowed)
def start_conversation(message):

    send(message.chat.id, "Yo! I am your finance tracker! I can help you to analyse your spendings and create visuals. Only thing you have to do is to provide me with your checks, and screenshots will do too.")

@bot.message_handler(commands=["reset"], func=is_allowed)
def reset_history(message):

    conversations.pop(message.from_user.id, None)
    send(message.chat.id, "Message history reset!")


@bot.message_handler(content_types=["text"], func=is_allowed)
def reply_to_text(message):

    bot.send_chat_action(message.chat.id, "typing")
    send(message.chat.id, run_turn(message.from_user.id, message.chat.id, message.text))



@bot.message_handler(content_types=["photo", "document"], func=is_allowed)
def file_handler(message):

    if message.content_type == "photo":
        file_id = message.photo[-1].file_id
        suffix = ".jpg"
    else:
        file_id = message.document.file_id 
        suffix = Path(message.document.file_name or "").suffix.lower()

        if message.document.file_size and message.document.file_size > MAX_SIZE:
            send(message.chat.id, "Maximum file size surpassed! Please compress your file, then try again!")
            return

    if suffix not in ALLOWED_FILES:
        send(message.chat.id, "Unsupported file type!")
        return


    bot.send_chat_action(message.chat.id, "typing")

    try:

        telegram_file = bot.get_file(file_id)
        file_bytes = bot.download_file(telegram_file.file_path)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / f"telegram_upload{suffix}"
            path.write_bytes(file_bytes)

            result = extract_transactions(path)

    except Exception as e:
        send(message.chat.id, "I could not work with the provided file. Please try again!")
        print(repr(e))
        return


    prompt = "The user uploaded a file. Transactions: \n"
    prompt += json.dumps(result, ensure_ascii=False)

    if message.caption:
        prompt = f"{message.caption}\n{prompt}"

    send(message.chat.id, run_turn(message.from_user.id, message.chat.id, prompt))

@bot.message_handler(func= lambda m: m.chat.type == "private" and not is_allowed(m), content_types=["text", "photo", "document"])
def reject_user(message):

    bot.send_message(message.chat.id, f"Your id is {message.from_user.id}. You are not included in allowed users, contact the owner to access this bot!")

if __name__ == "__main__":

    print("Bot is running...")

    bot.infinity_polling(skip_pending=True)