"""Initialize the MySQL database and tables from database/schema.sql."""
import sys
import pymysql
from app import create_app
from app.db import init_database_from_schema

if __name__ == "__main__":
    app = create_app()
    if app.config.get("MYSQL_PASSWORD") == "your_mysql_password":
        print("ERROR: Please replace 'your_mysql_password' in .env with your actual MySQL password first.")
        sys.exit(1)

    try:
        init_database_from_schema(app)
        print(f"Database '{app.config['MYSQL_DATABASE']}' initialized successfully.")
    except pymysql.MySQLError as exc:
        print(f"MySQL initialization failed: {exc}")
        print("Check MYSQL_HOST, MYSQL_PORT, MYSQL_USER, and MYSQL_PASSWORD in .env, and ensure MySQL Server is running.")
        sys.exit(1)
