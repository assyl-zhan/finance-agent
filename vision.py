
import json
import os
import anthropic
from anthropic import Anthropic

from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

client = Anthropic(api_key=os.getenv("API_KEY"))


MODEL = "claude-sonnet-5"
BETA = "files-api-2025-04-14"

MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
}

SYSTEM_PROMPT = """
You extract financial transactions from bank statements, receipts, and tables.

For every transaction you find, return these fields:

- "purpose": the transaction description exactly as it appears in the document
  (merchant name or details). Copy it character for character. Do not categorize, rename,
  translate, or shorten it.
- "value": the amount as a number with no currency symbol or thousands separators.
  Use a negative number for money spent and a positive number for money received (income, refunds).
- "time": the transaction date as YYYY-MM-DD.

Rules:
- Return only a JSON array of objects, with no explanation and no markdown fences.
- If the document has no transactions, return [].
- If a date has no year, use the year of the statement period. If there is no date at all, use null.
- Never invent transactions. Only include rows that appear in the document.
- Recurring merchants such as streaming services, gyms, and phone plans are "Subscriptions".
- Ignore balances, totals, and account summary lines. They are not transactions.

"""


EXTRACT_TRANSACTIONS_TOOL = {
    "name": "extract_transactions",
    "description": (
        "Record every financial transaction found in the document, exactly as written. "
        "Call this once with all transactions. Use an empty list if there are none."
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
                            "description": "The transaction description exactly as it appears in the document (merchant name or details). Do not rename, shorten, or categorize it.",
                        },
                        "value": {
                            "type": "number",
                            "description": "Amount exactly as shown, without currency symbol. Negative for money spent, positive for money received.",
                        },
                        "time": {
                            "type": ["string", "null"],
                            "description": "Transaction date as YYYY-MM-DD, or null if the document has no date.",
                        },
                    },
                    "required": ["purpose", "value", "time"],
                },
            }
        },
        "required": ["transactions"],
    },
}


def _error(message):
    return {"status": "error", "message": f"{message}"}

def extract_transactions(file_path):

    """
    Extract all of the transactions from the uploaded pdf file
    Always return the status 'ok' or 'error'
    """
    path = Path(str(file_path).strip().strip("'").strip('"')).expanduser()

    if not path.is_file():
        return _error("path does not exists")

    media_type = MEDIA_TYPES.get(path.suffix.lower())

    if not media_type:
        return _error("unsupported media type!")

    if media_type == "application/pdf":
        document_type = "document"
    else:
        document_type = "image"

    file_id = None

    try:

        with open(path, "rb") as file:
            uploaded = client.beta.files.upload(file=(path.name, file, media_type))

        file_id = uploaded.id

        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=[BETA],
            system=SYSTEM_PROMPT,
            tools=[EXTRACT_TRANSACTIONS_TOOL],
            tool_choice={"type":"tool", "name": "extract_transactions"},
            messages=[{
                "role": "user",
                "content": [
                    {"type": f"{document_type}", "source": {"type": "file", "file_id": file_id}},
                    {"type": "text", "text": "Can you extract every transactions from the given file/image?"}
                ]
            }]
        )
        print(response.stop_reason, response.usage.output_tokens)

        for block in response.content:
            if block.type == "tool_use":
                return {"status": 'ok', "transactions": block.input.get("transactions", [])}

        return _error("model did not return any message!")

    except (anthropic.APIConnectionError, OSError) as e:
       return  _error(e)

    finally:
        if file_id:
            try:
                client.beta.files.delete(file_id)

            except anthropic.APIError:
                pass


if __name__ == "__main__":
    import sys

    result = extract_transactions(sys.argv[1])
    print(json.dumps(result, indent=2, ensure_ascii=False))