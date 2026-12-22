"""Private PostgreSQL storage for the hosted Ledgerly service."""
import psycopg
from psycopg.rows import dict_row


class Store:
    def __init__(self, url):
        self.conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10,
                                    prepare_threshold=None, sslmode='require')
        self.conn.execute("SET search_path TO ledgerly, pg_catalog")
        self.conn.execute("SET TIME ZONE 'UTC'")
        self.conn.commit()

    def initialize(self):
        self.conn.execute("""
            CREATE SCHEMA IF NOT EXISTS ledgerly;
            REVOKE ALL ON SCHEMA ledgerly FROM PUBLIC;
            CREATE TABLE IF NOT EXISTS ledgerly.businesses(
                id serial PRIMARY KEY, name text UNIQUE, note text);
            CREATE TABLE IF NOT EXISTS ledgerly.users(
                id serial PRIMARY KEY, name text UNIQUE, pw text,
                b integer REFERENCES ledgerly.businesses, active integer DEFAULT 1);
            CREATE UNIQUE INDEX IF NOT EXISTS username_ci ON ledgerly.users(lower(name));
            CREATE TABLE IF NOT EXISTS ledgerly.sessions(
                token text PRIMARY KEY, u integer REFERENCES ledgerly.users, expires bigint);
            CREATE TABLE IF NOT EXISTS ledgerly.records(
                id serial PRIMARY KEY, b integer REFERENCES ledgerly.businesses, k integer,
                u integer REFERENCES ledgerly.users, data text,
                created text DEFAULT to_char(now(),'YYYY-MM-DD HH24:MI:SS'));
            CREATE INDEX IF NOT EXISTS business_records ON ledgerly.records(b,k);
            CREATE TABLE IF NOT EXISTS ledgerly.failures(ip text,t bigint);
            REVOKE ALL ON ALL TABLES IN SCHEMA ledgerly FROM PUBLIC;
        """)

    def execute(self, sql, args=()):
        if sql == 'BEGIN IMMEDIATE':
            # Serialize writes, including the check and lock of a submitted day.
            return self.conn.execute('SELECT pg_advisory_xact_lock(71349001)')
        if sql == 'BEGIN':
            return self.conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        sql = sql.replace("json_extract(data,'$.date')", "(data::jsonb->>'date')")
        sql = sql.replace('? is null', 'CAST(? AS integer) is null')
        return self.conn.execute(sql.replace('?', '%s'), args)

    def __enter__(self):
        return self

    def __exit__(self, error, *_):
        if error:
            self.conn.rollback()
        else:
            self.conn.commit()

    def close(self):
        self.conn.close()
