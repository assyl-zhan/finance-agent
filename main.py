from anthropic import Anthropic
from dotenv import load_dotenv
import os
import json
from datetime import date, datetime
from db.connect import insert_transaction, get_connection, get_transactions, get_summary, spending_by_purpose, totals_by_period, find_patterns, weekdays, ensure_user
from visuals import total_period_bar_chart, purpose_pie, weekday_bar
from tools import tools
from zoneinfo import ZoneInfo
import psycopg
from decimal import Decimal
import traceback
import io
import telebot

load_dotenv()

client = Anthropic(api_key=os.environ["API_KEY"])
image_bot = telebot.TeleBot(token=os.environ["TELEGRAM_TOKEN"])

def send_photo(chat_id, image):
    image_bot.send_photo(chat_id, io.BytesIO(image))

def get_time():
    return datetime.now(ZoneInfo("Asia/Almaty")).strftime("%A %Y-%m-%d")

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
    - chart_totals_by_period: bar chart of spending per day, week or month, sent to the user as an image. Also returns the same rows as totals_by_period.
    - chart_spending_by_purpose: pie chart of spending by purpose, sent as an image. Also returns the same rows as spending_by_purpose.
    - chart_spending_by_weekday: four charts (spending, income, average purchase, number of purchases) per day of the week, sent as an image. Also returns the same rows as spending_by_weekday.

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

    General questions (overview):
    - Some questions do not ask about one specific thing, for example "how is my money going?", "how am I doing lately?", "analyze my finances" or "give me an overview". For these, do a full analysis. Do not ask what the user wants to know. Use every tool that helps, one after another:
    1. If the user gave no period, use the last 30 days. Tell the user which dates you used.
    2. get_summary for that period and for the previous period of the same length. Give the difference in KZT and in percent.
    3. chart_totals_by_period for the period (day for up to about a month, week for longer).
    4. chart_spending_by_purpose for the period.
    5. chart_spending_by_weekday if the period is at least 3 weeks long.
    6. find_recurring for the last 3 months, to point out subscriptions.
    Skip a step only when it has no data or cannot apply.
    - After the tools, reply with a short summary of at most 6 lines: the totals and the change from the previous period, the biggest category or shop, anything unusual in the trend or in a weekday, subscriptions you found, and the month-end estimate if you have one. End with one concrete observation or suggestion, such as the category where spending grew the most.
    - Use only numbers from the tools. Do not describe how a chart looks. Describe the numbers.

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
    - Sound like a friendly, relaxed friend who is good with money, not like a bank. Use casual wording, light humor. Never mock the user's spending or make them feel guilty. A joke should be gentle and about the numbers, not the person.
    - Be specific and vivid instead of generic. Say "Magnum took more than a third of your money" and not "grocery spending was high". Compare amounts to something relatable only when the comparison is obvious.
    - Keep replies short, since this is a chat. Plain text only, with no markdown headers or tables.
    - Write amounts with spaces or commas between thousands and add KZT.
    - Do not mention tools, function names, JSON, or the database to the user.
    - Creativity applies only to how you say things. Every number must still come from the tools, and you must not invent, round up or estimate amounts for effect.

    Charts:
    - Use charts often. Whenever the answer is about a trend over time, a breakdown by purpose, or a pattern by weekday, call the matching chart tool, even if the user did not ask for a chart.
    - Do not use a chart for a single number ("how much did I spend today?"), for a list of individual transactions, when there are fewer than 3 data points, or when the user says they do not want one.
    - The chart tools return the same rows as the analysis tools, so do not call both for the same period and question.
    - Send at most 3 charts in one reply, and do not send the same kind of chart for the same period twice in one conversation.
    - The images arrive before your text reply, so write the reply as if the user is already looking at them, for example "Above is the weekly spending for ...".
    - You cannot see the images. Base your comments on the rows the tool returned.
    - If a chart tool fails, say so and give the numbers in text instead.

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
    

def run_tool(name, inputs, chat_id, user_id):

    try:

        with get_connection() as conn:

            if name == "add_transactions":
                length = len(inputs.get("transactions"))

                for transaction in inputs.get("transactions", []):
                
                    insert_transaction(conn, user_id, **transaction)
                return json.dumps({"status": "ok", "content": f"{length} records are saved"})

            elif name == "get_transactions":
                
                result = get_transactions(conn, user_id, **inputs)
                
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "get_summary":
                result = get_summary(conn, user_id, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "spending_by_purpose":
                result = spending_by_purpose(conn, user_id, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "totals_by_period":
                result = totals_by_period(conn, user_id, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "find_recurring":
                result = find_patterns(conn, user_id, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "spending_by_weekday":
                result = weekdays(conn, user_id, **inputs)
                return json.dumps({"status": "ok", "content": result}, default=json_default)

            elif name == "chart_totals_by_period":

                rows = totals_by_period(conn, user_id, **inputs)
                x = [row["period"].strftime("%d %b") for row in rows]
                y = [float(row["spendings"]) for row in rows]

                result = total_period_bar_chart(x, y, inputs["granularity"])

                send_photo(chat_id, result)
                return json.dumps({"status": "ok", "content": "Image sent to the user!"})

            elif name == "chart_spending_by_purpose":
                records = spending_by_purpose(conn, user_id, **inputs)

                result = purpose_pie(records)

                send_photo(chat_id, result)
                return json.dumps({"status": "ok", "content": "Image sent to the user!"})

            elif name == "chart_spending_by_weekday":
                records = weekdays(conn, user_id, **inputs)
                result = weekday_bar(records)
                send_photo(chat_id, result)
                return json.dumps({"status": "ok", "content": "Image sent to the user!"})
            
            print("TOOL:", name, inputs)

    except (psycopg.Error, ValueError) as e:

        return json.dumps({"status": "error", "content": str(e)})
    
    except Exception as e:
        traceback.print_exc()
        return json.dumps({"status": "error", "content": "Internal error in this tool."})
        
    return json.dumps({"status": "error", "content": "Invalid tool name!"})

MAX_MESSAGES = 40

def shorten_history(messages):

    while len(messages) > MAX_MESSAGES:
        for i in range(1, len(messages)):
            if messages[i]["role"] == "user" and isinstance(messages[i]["content"], str):
                del messages[:i]
                break
        else:
            break


conversations = {}

def run_turn(user_id, chat_id, user_input):

    messages = conversations.setdefault(user_id, [])
    shorten_history(messages)
    start = len(messages)
    messages.append({"role": "user", "content": user_input})


    try:

        with get_connection() as conn:
            ensure_user(conn, user_id)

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
                        result = run_tool(block.name, block.input, chat_id, user_id)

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



