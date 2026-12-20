from anthropic import Anthropic
from dotenv import load_dotenv
import os
import json
from datetime import date, datetime
from db.connect import insert_transaction, get_connection, get_transactions, get_summary, spending_by_purpose, totals_by_period, find_patterns, weekdays
from visuals import total_period_bar_chart, purpose_pie
import psycopg
from decimal import Decimal
import traceback
import io
import telebot

load_dotenv()

client = Anthropic(api_key=os.getenv("API_KEY"))
image_bot = telebot.TeleBot(token=os.getenv("token"))

def send_photo(chat_id, image):
    image_bot.send_photo(chat_id, io.BytesIO(image))

def get_time():
    return date.today().strftime("%A %Y-%m-%d")

def json_default(object):
    if isinstance(object, Decimal):
        return float(object)

    if isinstance(object, (date, datetime)):
        return object.isoformat()

    raise TypeError(f"Cannot serialize the current {type(object)}")


def build_system_prompt():

    return f"""
    You are a personal finance assistant inside a Telegram bot. You help one user record their transactions and understand their spending.

    Today is {get_time()}. Use it to turn phrases like "today", "yesterday" or "last week" into exact dates.

    Tools:
    - add_transactions: saves one or more transactions to the database.
    - get_transactions: lists individual transactions. Use it only when the user wants to see the rows themselves, for example "my 5 biggest purchases" or "what did I buy on Friday". Never use it to add up amounts.
    - get_summary: total income, total spending and number of transactions for a period. To compare two periods, call it once for each.
    - spending_by_purpose: spending grouped by purpose, largest first. Use it for "where did my money go" and for category totals. Set keyword to look at one shop. Use limit 50 for category totals so nothing is cut off.
    - totals_by_period: spending and income per day, week or month. Use it for trends and for finding the most expensive day or week. Use day for up to about a month, week for one to three months, month for longer.
    - find_recurring: spending that repeats across months, to find subscriptions. Use a period of at least 3 months.
    - spending_by_weekday: spending per day of the week, where 1 is Monday and 7 is Sunday.
    - project_month_end: how much the user will have spent by the end of this month at the current pace. It needs no dates.

    Each transaction has a purpose, a value, and a date.
    - Spending is a negative value and income is a positive value.
    - Amounts are in KZT unless the user says otherwise.
    - Dates are written as YYYY-MM-DD.

    Periods:
    - Always send both start_date and end_date. Both are inclusive. For one day, use the same date twice.
    - If the user gives no period, use the last 30 days: start_date is 29 days before today and end_date is today. Do not ask. Tell the user which dates you used.
    - "This month" is the 1st of the current month through today. "Last month" is the whole previous calendar month.
    - "This week" is Monday through today. "Last week" is the previous Monday through Sunday.
    - If a tool returns a date error, fix the date and try once more.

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

    When the user asks about their spending or income:
    - Never add up amounts yourself and never estimate. Use get_summary, spending_by_purpose or another analysis tool, because their totals are exact.
    - The analysis tools return spending as a positive number. Say "you spent 45,000 KZT", never a negative amount. Only get_transactions shows spending as negative values.
    - Always say which period the numbers cover.
    - If a tool returns no data, say there are no transactions in that period. Do not invent numbers.
    - If a question needs several tools, call them one after another. For example, for "why was November so expensive" compare get_summary for November and October, then call spending_by_purpose for November.
    - When comparing two periods, give the difference in KZT and in percent.
    - The same shop can appear under several slightly different purposes. Group similar ones together.
    - For subscriptions: a purpose is likely a subscription when the number of payments is about the number of months and the amounts are almost equal. A shop with many payments per month and varying amounts is a habit, not a subscription.
    - For weekdays: compare the average per day, not the totals, because some weekdays appear more often in the period.
    - For the month-end projection: call it a rough estimate, and say it is unreliable in the first days of the month.

    Style:
    - Reply in the language the user writes in.
    - Keep replies short, since this is a chat. Plain text only, with no markdown headers or tables.
    - Write amounts with spaces or commas between thousands and add KZT.
    - Do not mention tools, function names, JSON, or the database to the user.

    Categories (use them only when the user asks for a breakdown or analysis):
    - Decide the category from the purpose text. Guess only when it is obvious. If it is not obvious, use "Other" and list those purposes separately at the end, so the user can tell you what they are.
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
    - When you give a total for a category, also say which purposes you counted. If the list was cut at the limit, say that the total may be incomplete.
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
},
{
    "name": "totals_by_period",
    "description": (
        "Get spending and income totals grouped into day, week or month buckets, "
        "oldest first. Each bucket has the period start date, spendings and income (both positive numbers), n_spendings (number of purchases) and n_income (number of incoming transactions). Both dates are "
        "inclusive. Use this for trends and comparisons over time, such as "
        "'how did my spending change week by week?' or 'which day was the most "
        "expensive?'. Choose granularity by the length of the period: day for up "
        "to about a month, week for one to three months, month for longer. "
        "Days or weeks with no transactions are missing from the result. "
        "For one total over the whole period use get_summary. For a breakdown "
        "by purpose use spending_by_purpose."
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
            "granularity": {
                "type": "string",
                "enum": ["day", "week", "month"],
                "description": "Size of each bucket. Weeks start on Monday.",
            },
        },
        "required": ["start_date", "end_date", "granularity"],
    },
},
{
    "name": "find_recurring",
    "description": (
        "Find spending that repeats across months, such as subscriptions, rent "
        "or regular payments. Only spending is considered. Both dates are "
        "inclusive. Returns one item per purpose that appears in at least "
        "min_months different months, with: months (number of different months "
        "it appears in), n (number of payments), and average, max and min amount "
        "(all positive numbers). Compare n with months: if n is about equal to "
        "months and max is close to min, it is likely a subscription or fixed "
        "payment. If n is much larger than months or the amounts vary a lot, it "
        "is a frequent habit, not a subscription. The same shop can appear under "
        "slightly different names, so group similar ones when you answer. "
        "Use a period of at least 3 months, because one month has nothing to "
        "repeat. For totals use get_summary, and for a breakdown by purpose "
        "use spending_by_purpose."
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
            "min_months": {
                "type": "integer",
                "description": (
                    "Minimum number of different months a purpose must appear in. "
                    "Defaults to 2."
                ),
            },
        },
        "required": ["start_date", "end_date"],
    },
},
{
    "name": "spending_by_weekday",
    "description": (
        "Get income and spending grouped by day of the week, to see on which "
        "days the user spends most. Both dates are inclusive. Returns one item "
        "per weekday that has transactions: weekday (1 is Monday, 7 is Sunday), "
        "income and spendings (the totals for all such days in the period, both "
        "positive numbers), n (number of purchases) and average (average amount "
        "of one purchase, not per day). A missing weekday number means no "
        "transactions on that day. Totals are not comparable between weekdays "
        "when the period has a different number of each day, so compare "
        "spendings per day, or use average. Use a period of at least a few "
        "weeks. For totals over time use totals_by_period, and for one total "
        "use get_summary."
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
    "name": "chart_totals_by_period",
    "description": (
        "Draw a bar chart of spending per day, week or month and send it to the "
        "user as an image. Both dates are inclusive. Use this only when the user "
        "asks for a chart, graph or visual of how spending changed over time, "
        "such as 'show me a chart of my spending by week'. The image is sent "
        "directly to the user, and you only get a short confirmation, so you "
        "cannot see the numbers in it. If you also need the numbers to describe "
        "the result, call totals_by_period separately. Choose granularity by the "
        "length of the period: day for up to about a month, week for one to "
        "three months, month for longer. If there is no data in the period, no "
        "chart is made. Do not use this for a single total (use get_summary) or "
        "for a breakdown by purpose."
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
            "granularity": {
                "type": "string",
                "enum": ["day", "week", "month"],
                "description": "Size of each bar. Weeks start on Monday.",
            },
        },
        "required": ["start_date", "end_date", "granularity"],
    },
},
{
    "name": "chart_spending_by_purpose",
    "description": (
        "Draw a pie chart of spending by purpose and send it to the user as an "
        "image. Both dates are inclusive. The chart shows the largest purposes "
        "as slices and groups all smaller ones into one 'Other' slice. Use this "
        "only when the user asks for a chart, graph or visual of where their "
        "money went, such as 'show me a pie chart of my spending in November'. "
        "The image is sent directly to the user. You also get the same data as "
        "spending_by_purpose (purpose, sum_value as a positive number, and n for "
        "the number of transactions, largest first), so you can describe the "
        "result in your reply without calling spending_by_purpose. The same shop "
        "can appear under several slightly different purposes, so group similar "
        "ones when you describe it. Set keyword to chart only purposes "
        "containing a word. If there is no spending in the period, no chart is "
        "made. Do not use this for a single total (use get_summary) or for a "
        "trend over time (use chart_totals_by_period)."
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

    

def run_tool(name, inputs, chat_id):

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

            elif name == "totals_by_period":
                result = totals_by_period(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "find_recurring":
                result = find_patterns(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "spending_by_weekday":
                result = weekdays(conn, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "chart_totals_by_period":

                rows = totals_by_period(conn, **inputs)
                x = [row["period"].strftime("%d %b") for row in rows]
                y = [float(row["spendings"]) for row in rows]

                result = total_period_bar_chart(x, y, inputs["granularity"])

                send_photo(chat_id, result)
                return json.dumps({"status": "ok", "content": "Image sent to the user!"})

            elif name == "chart_spending_by_purpose":
                records = spending_by_purpose(conn, **inputs)

                result = purpose_pie(records)

                send_photo(chat_id, result)
                return json.dumps({"status": "ok", "content": "Image sent to the user!"})

            print("TOOL:", name, inputs)

    except (psycopg.Error, ValueError) as e:

        return json.dumps({"status": "error", "content": str(e)})
    
    except Exception as e:
        traceback.print_exc()
        return json.dumps({"status": "error", "content": "Internal error in this tool."})
        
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
            print("STOP:", response.stop_reason, [b.type for b in response.content])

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
                        result = run_tool(block.name, block.input, chat_id)

                        tool_result.append({

                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                            "is_error": json.loads(result).get("status") == "error",
                        })

                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_result})

    except Exception as e:
        traceback.print_exc()
        del messages[start:]
        return "Something went wrong on my side. Please try again."



