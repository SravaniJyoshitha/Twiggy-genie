
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]

    allergens: list[str] = Field(default_factory=list)

    city: str = Field(min_length=1, max_length=100)

    budget: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )

    lat: float | None = Field(default=None, ge=-90, le=90)

    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("City cannot be empty")

        return value

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, values: list[str]) -> list[str]:
        cleaned = []

        for value in values:
            value = value.strip().lower()

            if not value:
                raise ValueError("Allergen names cannot be empty")

            cleaned.append(value)

        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Latitude and longitude must be provided together"
            )

        return self


class EvalTokenResponse(BaseModel):
    token: str
