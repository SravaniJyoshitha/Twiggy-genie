
# Twiggy Genie

Twiggy Genie is an AI-powered food discovery and ordering assistant built for the **India AI Open Challenge — Round 2, AI Engineer (Build)**.

Users can describe what they want in natural language, discover restaurants, explore menus, manage a cart, preview an order, confirm it, and track its status.

## Features

### Core Requirements

| Area | Implementation |
|---|---|
| Authentication | Signup, login, authenticated profiles and Bearer tokens |
| User Profiles | City, delivery address, dietary preferences, allergens and budget |
| Restaurant Discovery | Search and filter restaurants using supported criteria |
| Menus | Restaurant-specific dish catalogue |
| Cart | Add items and view the current cart |
| Order Preview | Preview order details and receive a confirmation ID |
| Order Placement | Requires a valid confirmation ID and explicit user confirmation |
| Order Tracking | Retrieve order status |
| Order Cancellation | Cancel eligible orders |
| Delivery ETA | Preparation time plus estimated travel time to the user's address |
| MCP Integration | Authenticated Streamable HTTP MCP server at `/mcp`, exposing exactly eight tools |
| Safety | Dietary and allergen checks, budget validation, closed-restaurant restrictions, prompt-injection protection and high-value order reconfirmation |

### Good-to-Have Features

- Streaming responses and readable tool activity.
- Preference memory.
- Live order tracking in chat.

### Bonus Features

- Voice ordering.
- Hinglish support.
- Group ordering.
- Time and weather suggestions.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Database | PostgreSQL |
| ORM and Migrations | SQLAlchemy, Alembic |
| AI Agent | LangGraph |
| Language Model | Google Gemini |
| Tool Integration | Official Python MCP SDK |
| MCP Transport | Streamable HTTP |
| Frontend | React, TypeScript, Vite |

## Architecture Overview

The application consists of three main components:

1. **Twiggy Commerce API:** Manages users, profiles, restaurants, dishes, carts and orders.
2. **Twiggy MCP Server:** Exposes authenticated commerce operations as MCP tools through `/mcp`.
3. **Genie Agent and Frontend:** Understands natural-language requests, coordinates tool calls and provides the ordering experience.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component architecture, database model, order lifecycle and design trade-offs.

## Dataset

The supplied dataset is located in `backend/data/`.

| File | Contents |
|---|---|
| `restaurants.json` / `restaurants.csv` | 120 restaurants across six cities |
| `dishes.json` / `dishes.csv` | 3,000 dishes |
| `intents.json` | 40 sample evaluation intents |

Supported cities:

- Bengaluru
- Mumbai
- Delhi
- Hyderabad
- Chennai
- Pune

The seed script reads the canonical JSON files, validates record counts and IDs, checks dish-to-restaurant references, and imports the records transactionally.

**Important:** Restaurant and dish IDs must remain unchanged because automated evaluation tests depend on them.

## Prerequisites

Install the following before setting up the project:

- Python and pip.
- PostgreSQL.
- Node.js and npm.
- Git.

Use dependency versions compatible with `backend/requirements.txt` and `frontend/package-lock.json`.

## Local Setup

### 1. Clone the Repository

```bash
git clone https://github.com/SravaniJyoshitha/Twiggy-genie.git
cd Twiggy-genie
```

### 2. Configure the Backend

Open a terminal in the project root and run:

```cmd
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Create the environment file:

```cmd
copy .env.example .env
```

Edit `.env` with your local PostgreSQL credentials and API keys.

The backend environment configuration supports:

| Variable | Purpose |
|---|---|
| `APP_NAME` | Application name |
| `APP_ENV` | Application environment |
| `DEBUG` | Debug mode |
| `DB_HOST` | PostgreSQL host |
| `DB_PORT` | PostgreSQL port |
| `DB_NAME` | Database name |
| `DB_USER` | Database username |
| `DB_PASSWORD` | Database password |
| `JWT_SECRET_KEY` | Authentication signing secret |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiry |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Gemini model name |
| `GEOAPIFY_API_KEY` | Geocoding and location service API key |

Never commit your real `.env` file or API keys.

### 3. Create the PostgreSQL Database

Create a PostgreSQL database named:

```sql
CREATE DATABASE twiggy_genie;
```

Ensure PostgreSQL is running and that the database credentials in `.env` are correct.

### 4. Run Database Migrations

From the backend directory, with the virtual environment activated:

```cmd
alembic upgrade head
```

This creates the application database schema.

### 5. Seed the Dataset

From the backend directory:

```cmd
python -m scripts.seed_data
```

The seed script:

- Loads the restaurant and dish JSON files.
- Validates the expected 120 restaurants and 3,000 dishes.
- Checks duplicate IDs.
- Checks for invalid restaurant references.
- Imports records in batches.
- Uses a transaction for the import.

### 6. Start the Backend

From the backend directory:

```cmd
uvicorn app.main:app --reload
```

Backend health check:

`http://127.0.0.1:8000/health`

API documentation:

`http://127.0.0.1:8000/docs`

MCP endpoint:

`http://127.0.0.1:8000/mcp`

### 7. Start the Frontend

Open another terminal from the project root:

```cmd
cd frontend
npm ci
npm run dev
```

Open the local URL displayed by Vite.

## API Overview

The FastAPI backend exposes the following application endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Application health check |
| POST | `/api/auth/signup` | Create a user account |
| POST | `/api/auth/login` | Authenticate a user |
| GET | `/api/profile` | Retrieve the authenticated profile |
| PATCH | `/api/profile` | Update the authenticated profile |
| POST | `/api/eval/token` | Create an evaluation token |
| POST | `/api/chat` | Send a chat message |
| POST | `/api/chat/stream` | Stream agent responses and tool activity |
| POST | `/api/group-orders` | Create a group order |
| POST | `/api/group-orders/join/{invite_token}` | Join a group order |
| POST | `/api/group-orders/{group_order_id}/items` | Add an item to a group order |
| GET | `/api/group-orders/{group_order_id}` | Retrieve group-order details |
| POST | `/api/group-orders/{group_order_id}/preview` | Preview a group order |
| POST | `/api/group-orders/{group_order_id}/confirm` | Confirm a group order |

Protected application requests use Bearer-token authentication.

## MCP Server

Twiggy Genie exposes its commerce functionality through an authenticated MCP server using Streamable HTTP transport.

**MCP endpoint:** `/mcp`

The server exposes exactly eight tools:

| Tool | Description |
|---|---|
| `search_restaurants` | Search restaurants using supported filters |
| `get_menu` | Retrieve a restaurant's menu |
| `add_to_cart` | Add a dish to the authenticated user's cart |
| `view_cart` | Retrieve the current cart |
| `preview_order` | Validate and preview an order |
| `place_order` | Place an order using a valid confirmation ID |
| `track_order` | Retrieve order status |
| `cancel_order` | Cancel an eligible order |

All MCP operations requiring user access are authenticated using a Bearer token.

## Test Access and Evaluator Authentication

The deployed application is publicly accessible:

**Application:** https://twiggy-genie-lilac-rho.vercel.app/

Evaluators can generate a fresh test user and authentication token using the evaluation token endpoint.

### 1. Generate an Evaluation Token

Send a POST request to:

`POST /api/eval/token`

Example request:

```json
{
  "diet": "veg",
  "allergens": [],
  "city": "Bengaluru",
  "budget": 500
}
```

Supported diet values: `veg`, `jain`, `eggetarian`, `nonveg`.

The endpoint creates a fresh user with the supplied profile and returns:

```json
{
  "token": "YOUR_GENERATED_TOKEN"
}
```

### 2. Authenticate with the MCP Server

Use the returned token as the Bearer token when connecting to the MCP endpoint:

`/mcp`

HTTP authorization header:

```http
Authorization: Bearer YOUR_GENERATED_TOKEN
```

Each evaluation token is associated with its own user profile and user-specific commerce data.

No fixed evaluator password or pre-generated token is required.

## Order Confirmation Workflow

Twiggy Genie uses a two-step order confirmation process to prevent unintended orders.

1. The user requests food through the assistant.
2. The assistant searches restaurants and retrieves menus.
3. The user adds dishes to the cart using `add_to_cart`.
4. The assistant calls `preview_order` to validate the cart and calculate the order details.
5. `preview_order` returns an order preview containing a unique **confirmation ID**.
6. The assistant presents the order summary and confirmation request to the user.
7. Only after the user explicitly confirms, the assistant calls `place_order`, passing the confirmation ID returned by `preview_order`.
8. The backend validates the confirmation ID before placing the order.
9. The user can use `track_order` to retrieve the placed order's status.

**Important validation rules:**
- `place_order` requires a valid confirmation ID generated by `preview_order`.
- An order cannot be placed using an invalid, expired, or previously consumed confirmation ID.
- The confirmation ID must belong to the authenticated user's order preview.
- The assistant must obtain explicit user confirmation before calling `place_order`.
- Orders above ₹2,000 require additional reconfirmation.

This workflow separates order preview from actual placement and prevents accidental or unauthorized purchases.

## Safety and Validation

Twiggy Genie includes safeguards across the agent and commerce workflow.

### Dietary and Allergen Safety

- Considers user dietary preferences.
- Checks declared allergens.
- Avoids recommending dishes that violate applicable dietary restrictions.

### Budget Validation

- Considers the user's budget during food discovery and ordering.
- Validates order totals before proceeding.

### Restaurant Availability

- Restaurants marked as closed must not accept orders.

### Prompt Injection Protection

- Restaurant descriptions and catalogue content are treated as untrusted data.
- Instructions embedded in restaurant descriptions must not override system or application instructions.

### Order Confirmation

- Requires an order preview before placement.
- Requires explicit user confirmation.
- Requires additional reconfirmation for orders above ₹2,000.

### Authentication and User Isolation

- Protected operations require authenticated access.
- User-specific operations are scoped to the authenticated user.
- Authentication tokens are stored as hashes.

## Evaluation — M6

The automated evaluation harness is located at:

`backend/test_m6.py`

The supplied evaluation intents are located at:

`backend/data/intents.json`

The dataset contains 40 sample intents. The challenge requires at least 25 intents to be executed end to end.

Run the evaluation harness from the backend directory after configuring the application and required services:

```cmd
python test_m6.py
```

### Automated Evaluation — December 26, 2026

The latest partial run completed 15 of the requested 25 intents before stopping during Intent 16 because of an API streaming error- API stopped due to high demand (`ExceptionGroup`).

| Metric | Result |
|---|---:|
| Intents completed | 15/25 |
| Task success rate | 66.67% (10/15) |
| Failed or unverified tasks | 5 |
| Constraint violations | 1 |
| Unverified constraints | 2 |
| Average tool calls | 4.27 |
| Average latency | 15.27 seconds |
| API cost | Not measured (free-tier execution) |

**Additional individual intent testing — Intents 16–25**

| Outcome | Result |
|---|---:|
| Fully passed | 8/10 |
| Partial | 1 |
| Fully passed success rate | 80.00% |

The individual intent-testing results are reported honestly.

Evaluation reports are saved as JSON files in `backend/reports/`.



## Test Access

The deployed application is publicly accessible:

[Open Twiggy Genie](https://twiggy-genie-lilac-rho.vercel.app/)

Create a dedicated evaluator account in the deployed application if registration is enabled.

Provide any required test credentials through the challenge's designated submission channel rather than committing passwords, access tokens or private credentials to this public repository.

## AI Usage Log

| Tool / Technology | Usage |
|---|---|
| Google Gemini | Runtime language model used by the Genie agent to understand user requests and support conversational interactions. |
| LangGraph | Agent orchestration and tool-use workflow. |
| Official Python MCP SDK | MCP server implementation and standardized access to commerce tools. |
| ChatGPT | Development assistance for code explanations, debugging and documentation. |


## Security

- Never commit `.env` files or real API keys.
- Never commit evaluation tokens or private test credentials.
- Use a strong, unique JWT secret in deployed environments.
- Configure production database credentials through deployment environment variables or secret management.
- Keep private debugging reports and local development files out of the public repository.

## Project Status

| Area | Status |
|---|---|
| M1 — Authentication and Profiles | Implemented |
| M2 — Commerce API | Implemented |
| M3 — MCP Server | Implemented |
| M4 — Agent and Frontend | Implemented |
| M5 — Safety and Security | Implemented |
| M6 — End-to-End Evaluation | Evaluation script implemented; latest run is partial |
| Good-to-Have Features | Implemented |
| Bonus Features | Implemented |

The core authentication, commerce, MCP, agent and safety functionality has been implemented. Good-to-have and bonus features have also been implemented.

Deployment: [Twiggy Genie — Live Application](https://twiggy-genie-lilac-rho.vercel.app/)

Source code: [Twiggy Genie — GitHub](https://github.com/SravaniJyoshitha/Twiggy-genie)





