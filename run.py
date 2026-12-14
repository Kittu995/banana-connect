import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    if app.config.get("MYSQL_PASSWORD") == "your_mysql_password":
        print(
            "\n[WARNING] MYSQL_PASSWORD in .env is still 'your_mysql_password'. "
            "Edit .env with your real MySQL root password and restart.\n"
        )
    else:
        print(
            f"[Banana Connect] MySQL config -> host={app.config['MYSQL_HOST']} "
            f"user={app.config['MYSQL_USER']} db={app.config['MYSQL_DATABASE']} "
            f"password_set={bool(app.config.get('MYSQL_PASSWORD'))}"
        )
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True)
