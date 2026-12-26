from sqlalchemy import text

from app.core.database import engine


def check_database():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text(
                    """
                    SELECT
                        current_database(),
                        current_user,
                        version()
                    """
                )
            )

            database, user, version = result.fetchone()

            print("DATABASE CONNECTION SUCCESSFUL")
            print(f"Database: {database}")
            print(f"User: {user}")
            print(f"PostgreSQL: {version.split(',')[0]}")

    except Exception as error:
        print("DATABASE CONNECTION FAILED")
        print(f"Error type: {type(error).__name__}")
        print(f"Error: {error}")
        raise

    finally:
        engine.dispose()


if __name__ == "__main__":
    check_database()
