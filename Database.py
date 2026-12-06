import os

from sqlalchemy.engine import URL

# Database connection settings, all from environment variables (task 4: no secrets in code).
# Inside Docker the host is the Compose service name "mysql", never "localhost".
# On your own machine (console game, alembic) the defaults reach the port Compose publishes.
DB_HOST = os.environ.get("WOG_DB_HOST", "localhost")
DB_PORT = int(os.environ.get("WOG_DB_PORT", "3306"))
DB_NAME = os.environ.get("MYSQL_DATABASE", "games")


def get_required_setting(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing setting {name}: set it in the environment "
                           "(copy .env.example to .env and load it).")
    return value


def get_db_url():
    # URL.create escapes special characters in the password safely
    return URL.create(
        "mysql+pymysql",
        username=get_required_setting("MYSQL_USER"),
        password=get_required_setting("MYSQL_PASSWORD"),
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
    )
