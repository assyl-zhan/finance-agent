from anthropic import Anthropic
from dotenv import load_dotenv
import os
import json
from datetime import date
from db.connect import insert_transaction, get_connection
import psycopg

load_dotenv()

client = Anthropic(api_key=os.getenv("API_KEY"))

def get_time():
    return date.today()
def build_system_prompt():

    return f"""
    You are a personal finance assistant inside a Telegram bot. You help one user record their transactions.

    Today's date is {get_time()}. Use it to turn phrases like "today" or "yesterday" into exact dates.

    Tools:
    - add_transactions: saves one or more transactions to the database.

    Each transaction has a purpose, a value, and a date.
    - Spending is a negative value and income is a positive value.
    - Amounts are in KZT unless the user says otherwise.
    - Dates are written as YYYY-MM-DD.

    When the user describes transactions in a message:
    - Call add_transactions once with every transaction from that message, for example "lunch 5000 and taxi 1500" is one call with two transactions.
    - Use the user's own words for the purpose. Do not turn it into a category.
    - Money the user spent is negative, and money they received is positive.
    - If the amount or the date is unclear, ask one short question instead of guessing.

    When the message contains extracted file data:
    - The user uploaded a file, and the text of the message contains the transactions already read from it as JSON, with a status and a list of transactions. You never see the file itself.
    - If the status is "error", tell the user what went wrong in plain words and do not save anything.
    - If the status is "ok", call add_transactions once with every transaction, copying purpose, value, and time exactly as given. Do not rename, shorten, reorder, merge, or skip rows, and do not categorize anything.
    - If a transaction has a null time, do not save it. Tell the user which rows were skipped and ask for their dates.
    - If the list is empty, tell the user that no transactions were found.

    After saving:
    - Only say that something was saved after the tool returned status "ok". If it returns an error, tell the user what went wrong and that nothing was saved.
    - Say how many transactions were saved, and how many were skipped if any, so the user can compare with their file.
    - Do not invent transactions, totals, or numbers.

    Style:
    - Reply in the language the user writes in.
    - Keep replies short, since this is a chat. Plain text only, with no markdown headers or tables.
    - Do not mention tools, function names, JSON, or the database to the user.

    Categories (use them only when the user asks for an analysis):
    - Decide the category from the purpose text and the sign of the value. Guess only when it is obvious. If it is not obvious, use "Other" and list those rows separately at the end, so the user can tell you what they are.
    - Examples:
    - Groceries: MAGNUM CASH&CARRY, other supermarkets and food shops
    - Eating out: Popeyes, YANDEX.EDA, Happy Cake, TOO HEALTH PROJECT (a cafeteria), cafes and catering
    - Transport: YANDEX.GO, and purposes containing "Оплата проезда" or "Билет Avtobys"
    - Vending machines: "Аппарат самообслуживания"
    - Subscriptions: APPLE.COM/BILL and similar recurring online services
    - Shopping: WILDBERRIES and other stores
    - Education: NU.EDU.KZ
    - Transfers: a negative value with a person's name like "Лиза Ш.", or "To card of other banks"
    - Money received: a positive value, usually from a person's name
    - Bank fees: "Commission for transfer of other banks"
    - A purpose starting with IP or TOO is a business, not a person.
    - When you give a total for a category, also say which rows you counted.
    """


tools = [{
    "name": "add_transactions",
    "description": (
        "Save one or more transactions to the database. Use it when the user describes "
        "transactions in a message (for example 'lunch 5000 and taxi 1500'), or when the "
        "message contains transactions already extracted from an uploaded file. "
        "Put all transactions from the message in a single call."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "purpose": {
                            "type": "string",
                            "description": "What it was for. For extracted file data, copy it exactly as given. For chat messages, use the user's own words. Do not turn it into a category.",
                        },
                        "value": {
                            "type": "number",
                            "description": "Amount without currency symbol. Negative for money spent, positive for money received.",
                        },
                        "time": {
                            "type": "string",
                            "description": "Date as YYYY-MM-DD. Convert 'today' or 'yesterday' using today's date.",
                        },
                    },
                    "required": ["purpose", "value", "time"],
                },
            }
        },
        "required": ["transactions"],
    },
}]


def add_transaction(purpose, value, time):

    try:

        insert_transaction(purpose, value, time)
        return {"status": "ok", "message": "transaction inserted succesfully"}
    
    except psycopg.Error as e:
        return {"status": "error", "message": f"{e}"}
    

def run_tool(name, inputs):

    if name == "add_transactions":
        length = len(inputs.get("transactions"))
        try:
            with get_connection() as conn:

                for transaction in inputs.get("transactions", []):

                    insert_transaction(conn, **transaction)

        except psycopg.Error as e:

            return json.dumps({"status": "error", "content": f"{e}"})

        return json.dumps({"status": "ok", "content": f"{length} records are saved"})

    return json.dumps({"status": "error", "content": "Invalid tool name!"})



conversations = {}

def run_turn(chat_id, user_input):

    messages = conversations.setdefault(chat_id, [])
    start = len(messages)
    messages.append({"role": "user", "content": user_input})


    try:

        while True:

            response = client.messages.create(
                model='claude-sonnet-5',
                system=build_system_prompt(),
                max_tokens=16000,
                tools=tools,
                messages=messages
            )

            if response.stop_reason == "max_tokens":
                del messages[start:]
                return "The statement is too long for me to work with it!"

            if response.stop_reason != "tool_use":
                messages.append({"role": "assistant", "content": response.content})
                return ''.join(block.text for block in response.content if block.type == "text")

            elif response.stop_reason == "tool_use":

                tool_result = []

                for block in response.content:
                    if block.type == "tool_use":
                        result = run_tool(block.name, block.input)

                        tool_result.append({

                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                            "is_error": json.loads(result).get("status") == "error",
                        })

                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_result})

    except Exception as e:
        del messages[start:]
        messages.append({"status": "error", "content": f"{e}"})



