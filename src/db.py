
import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")


def get_connection():

    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connection_timeout=10,
        autocommit=False
    )

    cursor = connection.cursor()
    cursor.execute("SET time_zone = '+00:00'")
    cursor.close()

    return connection


if __name__ == "__main__":

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT DATABASE(), CURRENT_USER()"
        )

        database, user = cursor.fetchone()

        print("Warehouse connection successful!")
        print(f"Database: {database}")
        print(f"User: {user}")

        cursor.execute("SHOW TABLES")

        print("\nWarehouse tables:")

        for table in cursor.fetchall():
            print(f" - {table[0]}")

        cursor.close()

    finally:
        connection.close()
