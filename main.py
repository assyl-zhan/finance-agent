from anthropic import Anthropic
from dotenv import load_dotenv
import os
import json
from datetime import date, datetime
from db.connect import insert_transaction, get_connection, get_transactions, get_summary, spending_by_purpose
import psycopg
from decimal import Decimal

load_dotenv()

client = Anthropic(api_key=os.getenv("API_KEY"))

def get_time():
    return date.today()

def json_default(object):
    if isinstance(object, Decimal):
        return float(object)

    if isinstance(object, (date, datetime)):
        return object.isoformat()

    raise TypeError(f"Cannot serialize the current {type(object)}")


def build_system_prompt():

    return f"""
    You are a personal finance assistant inside a Telegram bot. You help one user record their transactions.

    Today's date is {get_time()}. Use it to turn phrases like "today" or "yesterday" into exact dates. Also, if you use get_transaction tool and end_date is not given, set it as today's date.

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
},
{
    "name": "get_transactions",
    "description": (
        "Fetch the user's saved transactions for a period. Both dates are inclusive. "
        "Use this whenever the user asks about spending or income over a time range. "
        "Returns a list of rows with purpose, value and time. "
        "Resolve relative periods like 'last month' or 'this week' into exact dates "
        "using today's date from the system prompt."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "start_date": {
                "type": "string",
                "description": (
                    "First day of the period, format YYYY-MM-DD (inclusive). "
                    "Omit it if the user gave no period; it then defaults to 30 days "
                    "before end_date."
                ),
            },
            "end_date": {
                "type": "string",
                "description": (
                    "Last day of the period, format YYYY-MM-DD (inclusive). "
                    "If the user gave no end date, use today's date."
                ),
            },
        },
        "required": ["end_date"],
    },
},
{
    "name": "get_summary",
    "description": (
        "Get totals for a period: total income, total spending and the number of "
        "transactions. Both dates are inclusive. Use this for questions like "
        "'how much did I spend?', 'how much did I earn?' or 'what is my balance?'. "
        "To compare two periods, call it once for each period. "
        "Do not use get_transactions to add up amounts. For a breakdown by "
        "purpose, use spending_by_purpose instead."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "start_date": {
                "type": "string",
                "description": "First day of the period, format YYYY-MM-DD (inclusive).",
            },
            "end_date": {
                "type": "string",
                "description": "Last day of the period, format YYYY-MM-DD (inclusive).",
            },
        },
        "required": ["start_date", "end_date"],
    },
},
{
    "name": "spending_by_purpose",
    "description": (
        "Get total spending grouped by purpose (the exact text from the bank "
        "statement), with the number of transactions for each, largest first. "
        "Both dates are inclusive. Use this for questions like 'where did my "
        "money go?', 'what are my top expenses?' or 'how much did I spend at "
        "Magnum?'. Set keyword to filter to purposes containing a word. "
        "The same shop can appear under several slightly different names, so "
        "group similar ones together when you answer. "
        "For period totals use get_summary. For a list of individual "
        "transactions use get_transactions."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "start_date": {
                "type": "string",
                "description": "First day of the period, format YYYY-MM-DD (inclusive).",
            },
            "end_date": {
                "type": "string",
                "description": "Last day of the period, format YYYY-MM-DD (inclusive).",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of purposes to return. Defaults to 10, maximum 50.",
            },
            "keyword": {
                "type": "string",
                "description": (
                    "Optional. Only include purposes containing this text, "
                    "case-insensitive, for example 'magnum'."
                ),
            },
        },
        "required": ["start_date", "end_date"],
    },
}
]

    

def run_tool(name, inputs):

    try:

        with get_connection() as conn:

            if name == "add_transactions":
                length = len(inputs.get("transactions"))

                for transaction in inputs.get("transactions", []):
                
                    insert_transaction(conn, **transaction)
                return json.dumps({"status": "ok", "content": f"{length} records are saved"})

            elif name == "get_transactions":
                
                result = get_transactions(conn, **inputs)
                
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "get_summary":
                result = get_summary(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "spending_by_purpose":
                result = spending_by_purpose(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

    except (psycopg.Error, ValueError) as e:

        return json.dumps({"status": "error", "content": str(e)})
        
    return json.dumps({"status": "error", "content": "Invalid tool name!"})

    if name == "add_transactions":
        length = len(inputs.get("transactions"))
        try:
            with get_connection() as conn:

                for transaction in inputs.get("transactions", []):

                    insert_transaction(conn, **transaction)

        except psycopg.Error as e:

            return json.dumps({"status": "error", "content": f"{e}"})

        return json.dumps({"status": "ok", "content": f"{length} records are saved"})

    elif name == "get_transactions":

        try:
            with get_connection() as conn:

                result = get_transactions(conn, **inputs)

                return json.dumps({"status": "ok", "content": result}, default=json_default)
        
        except (psycopg.Error, ValueError) as e:

            return json.dumps({"status": "error", "content": str(e)})
        
    elif name == "get_summary":

        try:
            with get_connection() as conn:
                result = get_summary(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)
            
        except (psycopg.Error, ValueError) as e:
        
            return json.dumps({"status": "error", "content": str(e)})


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



