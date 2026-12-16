import psycopg
import os
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()
pool = ConnectionPool(conninfo=os.getenv("DATABASE_URL"))

@contextmanager
def get_connection():
    with pool.connection() as conn:
        yield conn

def insert_transaction(conn, purpose, value, time):

    with conn.cursor() as cur:
        cur.execute("INSERT INTO transactions (purpose, value, time) VALUES (%s, %s, %s)", (purpose, value, time))


