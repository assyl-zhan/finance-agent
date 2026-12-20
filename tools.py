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
        "user as an image. Both dates are inclusive. Use this whenever a visual would help the user understand the answer, even if they did not ask for a chart. The image is sent "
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
        "as slices and groups all smaller ones into one 'Other' slice. Use this whenever a visual would help the user understand the answer, even if they did not ask for a chart:. "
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
},
{
    "name": "chart_spending_by_weekday",
    "description": (
        "Draw a chart with four panels comparing the days of the week (Monday "
        "to Sunday) and send it to the user as an image. The panels show: total "
        "spending, average amount per purchase, total income, and number of "
        "purchases for each weekday. Both dates are inclusive. Use this whenever a visual would help the user understand the answer, even if they did not ask for a chart. You also get the "
        "same rows as the weekdays analysis: weekday (1 = Monday ... 7 = "
        "Sunday), income and spendings (positive numbers), n (number of "
        "purchases) and average (spending per purchase, not per day). The "
        "totals add up everything in the period, so a weekday that occurs more "
        "often in the period (for example 5 Mondays against 4 Tuesdays) has an "
        "advantage; keep that in mind when you compare days. Weekdays with no "
        "transactions are missing from the rows but shown as zero in the "
        "chart. Use a period of at least a few weeks, because with a short "
        "period one unusual day can dominate. Do not use this for a trend over "
        "time (use chart_totals_by_period) or for a breakdown by purpose "
        "(use chart_spending_by_purpose)."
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
}
]