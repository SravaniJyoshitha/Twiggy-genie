

import httpx
from fastapi import HTTPException, status

from app.core.config import settings


GEOCODING_URL = "https://api.geoapify.com/v1/geocode/search"


def geocode_delivery_address(
    address: str,
    city: str,
) -> tuple[float, float]:
    if not settings.geoapify_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Address lookup is not configured.",
        )

    query = f"{address.strip()}, {city.strip()}, India"

    try:
        response = httpx.get(
            GEOCODING_URL,
            params={
                "text": query,
                "format": "json",
                "limit": 5,
                "filter": "countrycode:in",
                "apiKey": settings.geoapify_api_key,
            },
            timeout=10.0,
        )
        response.raise_for_status()

    except (httpx.TimeoutException, httpx.RequestError, httpx.HTTPStatusError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Address lookup is temporarily unavailable. Please try again.",
        )

    results = response.json().get("results", [])

    if not results:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "We couldn't locate this delivery address. "
                "Please enter a more specific address or nearby landmark."
            ),
        )

    result = results[0]

    if result.get("country_code", "").lower() != "in":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a valid delivery address in India.",
        )

    if result.get("result_type") in {"country", "state", "city"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Please provide a more specific delivery address "
                "or nearby landmark."
            ),
        )

    result_city = result.get("city")
    if result_city and result_city.strip().casefold() != city.strip().casefold():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "The address appears to be in a different city. "
                "Please check your delivery address and city."
            ),
        )

    latitude = result.get("lat")
    longitude = result.get("lon")

    if latitude is None or longitude is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="We couldn't retrieve coordinates for this address.",
        )

    return float(latitude), float(longitude)
