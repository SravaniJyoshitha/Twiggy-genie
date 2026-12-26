
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(
        String(10),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    city: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    cuisine: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    lat: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    lng: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    rating: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    open_hours: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    is_open: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    price_band: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "rating >= 0 AND rating <= 5",
            name="ck_restaurants_rating",
        ),
        CheckConstraint(
            "price_band BETWEEN 1 AND 4",
            name="ck_restaurants_price_band",
        ),
        Index("ix_restaurants_city", "city"),
        Index("ix_restaurants_cuisine", "cuisine"),
        Index("ix_restaurants_is_open", "is_open"),
        Index("ix_restaurants_rating", "rating"),
    )
