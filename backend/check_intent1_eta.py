import json
import math

restaurants = json.load(open("data/restaurants.json", encoding="utf-8"))
dishes = json.load(open("data/dishes.json", encoding="utf-8"))

city = [
    r for r in restaurants
    if r["city"] == "Bengaluru"
    and r["lat"] is not None
    and r["lng"] is not None
]

lat = sum(r["lat"] for r in city) / len(city)
lng = sum(r["lng"] for r in city) / len(city)

print("Bengaluru centroid:", lat, lng)

matching_restaurants = []
search_eligible = []
dish_eligible = []

for restaurant in city:
    if not restaurant["is_open"]:
        continue

    dlat = math.radians(restaurant["lat"] - lat)
    dlng = math.radians(restaurant["lng"] - lng)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat))
        * math.cos(math.radians(restaurant["lat"]))
        * math.sin(dlng / 2) ** 2
    )

    distance = 6371 * 2 * math.atan2(
        math.sqrt(a), math.sqrt(1 - a)
    )

    travel = math.ceil(distance * 3)

    menu = [
        d for d in dishes
        if d["restaurant_id"] == restaurant["id"]
    ]

    if not menu:
        continue

    max_prep = max(d["prep_minutes"] for d in menu)
    search_eta = max_prep + travel + 5

    good_dishes = [
        d for d in menu
        if d["veg_type"] == "veg"
        and "peanut" not in d["allergens"]
        and d["price"] <= 300
        and d["spice_level"] >= 3
    ]

    if not good_dishes:
        continue

    matching_restaurants.append(restaurant["name"])

    best_dish = min(
        good_dishes,
        key=lambda d: d["prep_minutes"] + travel + 5
    )

    dish_eta = best_dish["prep_minutes"] + travel + 5

    result = (
        restaurant["name"],
        best_dish["name"],
        best_dish["price"],
        search_eta,
        dish_eta,
    )

    if search_eta <= 30:
        search_eligible.append(result)

    if dish_eta <= 30:
        dish_eligible.append(result)

print("\nRestaurants with matching dishes:", len(matching_restaurants))
print("Passing current restaurant-search ETA:", len(search_eligible))
print("Matching dishes with ETA <= 30:", len(dish_eligible))

print("\nDish ETA <= 30:")
for item in dish_eligible:
    print(item)

print("\nRestaurant search ETA <= 30:")
for item in search_eligible:
    print(item)
