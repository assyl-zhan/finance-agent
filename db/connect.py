import psycopg
import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from contextlib import contextmanager
from dotenv import load_dotenv
from datetime import date, timedelta

load_dotenv()
pool = ConnectionPool(conninfo=os.getenv("DATABASE_URL"))

@contextmanager
def get_connection():
    with pool.connection() as conn:
        yield conn

def insert_transaction(conn, purpose, value, time):

    with conn.cursor() as cur:
        cur.execute("INSERT INTO transactions (purpose, value, time) VALUES (%s, %s, %s)", (purpose, value, time))


def get_transactions(conn, start, end):

    if start:
        fixed_end = date.fromisoformat(end) + timedelta(days=1)
    else:
        fixed_end = date.fromisoformat(end) + timedelta(days=1)
        start = fixed_end - timedelta(days=30)
    

    with conn.cursor(row_factory=dict_row) as cur:
        result = cur.execute("SELECT * FROM transactions WHERE time >= %s AND time < %s ORDER BY time", (start, fixed_end))
        response = result.fetchall()
        return response


def get_summary(conn, start_date, end_date):

    with conn.cursor(row_factory=dict_row) as cur:
        query = """
            SELECT
                SUM(value) FILTER (WHERE value > 0) AS income,
                SUM(value) FILTER (WHERE value < 0) AS spendings,
                COUNT(*) AS n
            FROM transactions
            WHERE time >= %s AND time < %s
        """
        result = cur.execute(query, (start_date, end_date))
        return result.fetchone()

def spending_by_purpose(conn, start_date, end_date, limit=15, keyword=None):

    end_date = date.fromisoformat(end_date) + timedelta(days=1)
    with conn.cursor(row_factory=dict_row) as cur:
        if keyword:
            query = """
                SELECT purpose, SUM(value) AS sum_value, COUNT(*) AS n
                FROM transactions
                WHERE time >= %s AND time < %s AND purpose ILIKE "%s"
                GROUP BY purpose
                ORDER BY sum_value ASC
                LIMIT %s
                """
            
            result = cur.execute(query, (start_date, end_date, f"%{keyword}%", limit))
            return result.fetchall()
        else:
            query = """SELECT purpose, SUM(value) AS sum_value, COUNT(*) AS n
                FROM transactions
                WHERE time >= %s AND time < %s
                GROUP BY purpose
                ORDER BY sum_value ASC
                LIMIT %s;
                """
            
            result = cur.execute(query, (start_date, end_date, limit))
            return result.fetchall()

        



    
