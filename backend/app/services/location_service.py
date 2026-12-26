
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.restaurant import Restaurant


def get_city_centroid(
    db: Session,
    city: str,
) -> tuple[float, float] | None:
    """
    Calculate the mean latitude and longitude of restaurants
    in a city. Return None if the dataset has no coordinates
    for that city.
    """

    statement = select(
        func.avg(Restaurant.lat),
        func.avg(Restaurant.lng),
    ).where(
        Restaurant.city.ilike(city.strip())
    )

    latitude, longitude = db.execute(statement).one()

    if latitude is None or longitude is None:
        return None

    return float(latitude), float(longitude)
