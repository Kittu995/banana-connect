import os
import pymysql
from pymysql.cursors import DictCursor
from flask import current_app, g


def get_db():
    """Return a per-request MySQL connection using DictCursor."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=current_app.config["MYSQL_HOST"],
            port=current_app.config["MYSQL_PORT"],
            user=current_app.config["MYSQL_USER"],
            password=current_app.config["MYSQL_PASSWORD"],
            database=current_app.config["MYSQL_DATABASE"],
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql, params=None):
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchall()


def query_one(sql, params=None):
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchone()


def execute_db(sql, params=None):
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, params or ())
        last_id = cur.lastrowid
    db.commit()
    return last_id


def init_database_from_schema(app):
    """Create database and tables from database/schema.sql if needed."""
    schema_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "database", "schema.sql"
    )
    with open(schema_path, "r", encoding="utf-8") as f:
        sql_script = f.read()

    conn = pymysql.connect(
        host=app.config["MYSQL_HOST"],
        port=app.config["MYSQL_PORT"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        statements = [s.strip() for s in sql_script.split(";") if s.strip()]
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
    finally:
        conn.close()
