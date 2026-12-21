import psycopg
import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from contextlib import contextmanager
from dotenv import load_dotenv
from datetime import date, timedelta

load_dotenv()
pool = ConnectionPool(conninfo=os.environ["DATABASE_URL"], kwargs={"options": "-c timezone=Asia/Almaty"})

@contextmanager
def get_connection():
    with pool.connection() as conn:
        yield conn

def ensure_user(conn, user_id):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO users (telegram_user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id, ))


def insert_transaction(conn, user_id, purpose, value, time):

    with conn.cursor() as cur:
        cur.execute("INSERT INTO transactions (user_id, purpose, value, time) VALUES (%s, %s, %s, %s)", (user_id, purpose, value, time))


def get_transactions(conn, user_id, start_date, end_date):

    if start_date:
        fixed_end = date.fromisoformat(end_date) + timedelta(days=1)
    else:
        fixed_end = date.fromisoformat(end_date) + timedelta(days=1)
        start_date = fixed_end - timedelta(days=30)
    

    with conn.cursor(row_factory=dict_row) as cur:
        result = cur.execute("SELECT id, purpose, value, time FROM transactions WHERE user_id = %s AND time >= %s AND time < %s ORDER BY time", (user_id, start_date, fixed_end))
        response = result.fetchall()
        return response


def get_summary(conn, user_id, start_date, end_date):
    end_date = date.fromisoformat(end_date) + timedelta(days=1)

    with conn.cursor(row_factory=dict_row) as cur:
        query = """
            SELECT
                SUM(value) FILTER (WHERE value > 0) AS income,
                -SUM(value) FILTER (WHERE value < 0) AS spendings,
                COUNT(*) AS n
            FROM transactions
            WHERE user_id = %s AND time >= %s AND time < %s
        """
        result = cur.execute(query, (user_id, start_date, end_date))
        return result.fetchone()

def spending_by_purpose(conn, user_id, start_date, end_date, limit=15, keyword=None):

    end_date = date.fromisoformat(end_date) + timedelta(days=1)
    with conn.cursor(row_factory=dict_row) as cur:
        if keyword:
            query = """
                SELECT purpose, -SUM(value) AS sum_value, COUNT(*) AS n
                FROM transactions
                WHERE user_id = %s AND time >= %s AND time < %s AND purpose ILIKE %s AND value < 0
                GROUP BY purpose
                ORDER BY sum_value DESC
                LIMIT %s
                """
            
            result = cur.execute(query, (user_id, start_date, end_date, f"%{keyword}%", limit))
            return result.fetchall()
        else:
            query = """SELECT purpose, -SUM(value) AS sum_value, COUNT(*) AS n
                FROM transactions
                WHERE user_id = %s AND time >= %s AND time < %s AND value < 0
                GROUP BY purpose
                ORDER BY sum_value DESC
                LIMIT %s;
                """
            
            result = cur.execute(query, (user_id, start_date, end_date, limit))
            return result.fetchall()


def totals_by_period(conn, user_id, start_date, end_date, granularity):

    if granularity not in ("week", 'day', 'month'):
        raise ValueError("Invalid granularity!")

    end_date = date.fromisoformat(end_date) + timedelta(days=1)

    with conn.cursor(row_factory=dict_row) as cur:

        query = """SELECT 
            date_trunc(%s, time)::date AS period,
            -COALESCE(SUM(value) FILTER(WHERE value < 0), 0) AS spendings,
            COALESCE(SUM(value) FILTER(WHERE value > 0), 0) AS income,
            COUNT(*) FILTER(WHERE value < 0) AS n_spendings,
            COUNT(*) FILTER(WHERE value > 0) AS n_income
            FROM transactions
            WHERE user_id = %s AND time >= %s AND time < %s
            GROUP BY 1
            ORDER BY 1;
            """

        result = cur.execute(query, (granularity, user_id, start_date, end_date))
        return result.fetchall()


def find_patterns(conn, user_id, start_date, end_date):

    end_date = date.fromisoformat(end_date) + timedelta(days=1)
    with conn.cursor(row_factory=dict_row) as cur:

        query = """
                SELECT 
                    purpose, 
                    COUNT(DISTINCT date_trunc('month', time)) AS months,
                    COUNT(*) AS n,
                    -AVG(value) AS average,
                    -MAX(value) AS max,
                    -MIN(value) AS min
                FROM transactions
                WHERE user_id = %s AND time >= %s AND time < %s AND value < 0
                GROUP BY purpose
                HAVING COUNT(DISTINCT date_trunc('month', time)) >= 2;
                """

        result = cur.execute(query, (user_id, start_date, end_date))
        return result.fetchall()

def weekdays(conn, user_id, start_date, end_date):
    end_date = date.fromisoformat(end_date) + timedelta(days=1)

    with conn.cursor(row_factory=dict_row) as cur:

        query = """
                SELECT 
                    EXTRACT(isodow FROM time AT TIME ZONE 'Asia/Almaty')::int AS weekday,
                    COALESCE(SUM(value) FILTER(WHERE value > 0), 0) AS income,
                    COALESCE(-SUM(value) FILTER(WHERE value < 0), 0) AS spendings,
                    COUNT(*) FILTER(WHERE value < 0) AS n,
                    -AVG(value) FILTER(WHERE value < 0) AS average
                FROM transactions
                WHERE user_id = %s AND time >= %s AND time < %s
                GROUP BY 1
                ORDER BY 1
                """

        result = cur.execute(query, (user_id, start_date, end_date))
        return result.fetchall()