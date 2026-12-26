
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.database import SessionLocal
from app.models import Restaurant, Dish


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

RESTAURANTS_FILE = DATA_DIR / "restaurants.json"
DISHES_FILE = DATA_DIR / "dishes.json"

EXPECTED_RESTAURANTS = 120
EXPECTED_DISHES = 3000
BATCH_SIZE = 500


def load_json(file_path: Path) -> list[dict]:
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"{file_path.name} must contain a JSON list")

    return data


def validate_data(restaurants: list[dict], dishes: list[dict]) -> None:
    if len(restaurants) != EXPECTED_RESTAURANTS:
        raise ValueError(
            f"Expected {EXPECTED_RESTAURANTS} restaurants, "
            f"found {len(restaurants)}"
        )

    if len(dishes) != EXPECTED_DISHES:
        raise ValueError(
            f"Expected {EXPECTED_DISHES} dishes, found {len(dishes)}"
        )

    restaurant_ids = [item["id"] for item in restaurants]
    dish_ids = [item["id"] for item in dishes]

    if len(restaurant_ids) != len(set(restaurant_ids)):
        raise ValueError("Duplicate restaurant IDs found")

    if len(dish_ids) != len(set(dish_ids)):
        raise ValueError("Duplicate dish IDs found")

    valid_restaurant_ids = set(restaurant_ids)

    orphan_dishes = [
        dish["id"]
        for dish in dishes
        if dish["restaurant_id"] not in valid_restaurant_ids
    ]

    if orphan_dishes:
        raise ValueError(
            f"Found dishes referencing unknown restaurants: "
            f"{orphan_dishes[:10]}"
        )

    print("Dataset validation passed.")
    print(f"Restaurants: {len(restaurants)}")
    print(f"Dishes: {len(dishes)}")
    print("No duplicate IDs or orphan dish references.")


def upsert_records(session, model, records: list[dict]) -> None:
    if not records:
        return

    for start in range(0, len(records), BATCH_SIZE):
        batch = records[start:start + BATCH_SIZE]

        statement = insert(model).values(batch)

        update_values = {
            column.name: getattr(statement.excluded, column.name)
            for column in model.__table__.columns
            if column.name != "id"
        }

        statement = statement.on_conflict_do_update(
            index_elements=[model.id],
            set_=update_values,
        )

        session.execute(statement)


def seed_database() -> None:
    print("Loading canonical dataset files...")

    restaurants = load_json(RESTAURANTS_FILE)
    dishes = load_json(DISHES_FILE)

    # Convert prices to exact decimal values.
    for dish in dishes:
        dish["price"] = Decimal(str(dish["price"]))

    validate_data(restaurants, dishes)

    print("\nStarting database import...")

    # Both imports happen in one transaction.
    # Any failure rolls back the entire import.
    with SessionLocal.begin() as session:
        upsert_records(session, Restaurant, restaurants)
        print("Restaurant records imported.")

        upsert_records(session, Dish, dishes)
        print("Dish records imported.")

        restaurant_count = session.scalar(
            select(func.count()).select_from(Restaurant)
        )

        dish_count = session.scalar(
            select(func.count()).select_from(Dish)
        )

        if restaurant_count != EXPECTED_RESTAURANTS:
            raise ValueError(
                f"Unexpected restaurant count: {restaurant_count}"
            )

        if dish_count != EXPECTED_DISHES:
            raise ValueError(
                f"Unexpected dish count: {dish_count}"
            )

    print("\nDATABASE SEEDING SUCCESSFUL")
    print(f"Restaurants in database: {restaurant_count}")
    print(f"Dishes in database: {dish_count}")


if __name__ == "__main__":
    seed_database()
