import requests
import uuid
import getpass

BASE_URL = "http://127.0.0.1:8000"

print("Creating a fresh test user...")

response = requests.post(
    f"{BASE_URL}/api/eval/token",
    json={
        "diet": "veg",
        "city": "Bengaluru",
        "allergens": [],
        "budget": 500,
    },
    timeout=30,
)
response.raise_for_status()

data = response.json()
token = data.get("token") or data.get("access_token")

if not token:
    raise RuntimeError("Token missing from API response")

headers = {"Authorization": f"Bearer {token}"}
conversation_id = str(uuid.uuid4())


def chat(message):
    print(f"\nYOU: {message}")

    result = requests.post(
        f"{BASE_URL}/api/chat",
        headers=headers,
        json={
            "message": message,
            "conversation_id": conversation_id,
        },
        timeout=120,
    )

    print("HTTP:", result.status_code)
    result.raise_for_status()

    reply = result.json()["reply"]
    print("\nGENIE:", reply)
    return reply


print("\n--- M4 ORDER CONFIRMATION TEST ---")

chat("Add one Idli Sambar from Chaat Hub 1 to my cart.")

chat("Preview my order and show me the complete total and ETA.")

answer = input(
    "\nCheck the preview above. Type YES to place this test order, "
    "or NO to stop: "
).strip().lower()

if answer == "yes":
    chat("yes")
else:
    chat("no")

print("\nM4 confirmation test finished.")
