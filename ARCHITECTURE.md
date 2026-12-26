# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food discovery and ordering assistant built for the **India AI Open Challenge — Round 2, AI Engineer (Build)**.

Users can interact with the application using natural language to discover restaurants, explore menus, manage carts, preview orders, confirm purchases and track order status.

The system is organized into three main application layers:

1. **Twiggy Commerce API:** Manages users, profiles, restaurants, dishes, carts and orders.
2. **Twiggy MCP Server:** Exposes authenticated commerce operations through the Model Context Protocol (MCP).
3. **Genie Agent and Frontend:** Understands user requests, coordinates tool calls and provides the conversational ordering experience.

## 2. Component Architecture

### System Architecture Diagram

```mermaid
flowchart TD
    U[User] --> FE[React + TypeScript Frontend]

    FE --> API[FastAPI Application]

    API --> AUTH[Authentication and Profile APIs]
    API --> CHAT[Chat and Agent API]
    API --> GROUP[Group Ordering API]
    API --> COMMERCE[Twiggy Commerce Services]

    CHAT --> AGENT[LangGraph Agent]
    AGENT --> LLM[Google Gemini]

    AGENT --> MCPCLIENT[Authenticated MCP Tool Client]
    MCPCLIENT --> MCP[MCP Server - Streamable HTTP]
    MCP --> TOOLS[Eight Commerce MCP Tools]

    TOOLS --> COMMERCE

    AUTH --> DB[(PostgreSQL)]
    GROUP --> DB
    COMMERCE --> DB

    DATA[Restaurants and Dishes Dataset] --> SEED[Dataset Seed Script]
    SEED --> DB
```

### Main Components

| Component | Responsibility |
|---|---|
| React Frontend | User interface, chat, authentication and ordering experience |
| FastAPI Application | API routing, authentication, chat and application services |
| LangGraph Agent | Natural-language understanding and agent orchestration |
| Google Gemini | Language model used by the agent |
| MCP Client | Connects the agent to authenticated commerce tools |
| MCP Server | Exposes the eight commerce tools over Streamable HTTP |
| Commerce Services | Implements restaurant, menu, cart and order operations |
| PostgreSQL | Persistent application and commerce data |
| Seed Script | Validates and imports the supplied restaurant and dish dataset |

## 3. Backend Architecture

### FastAPI Application

Location: `backend/app/main.py`

Responsibilities:

- Creates the FastAPI application.
- Registers authentication, profile, evaluation, commerce, chat and group-order routes.
- Mounts the MCP Streamable HTTP application.
- Exposes the `/health` endpoint.

### Authentication and Profiles

Locations:

- `backend/app/api/auth.py`
- `backend/app/api/profile.py`
- `backend/app/api/eval.py`

Responsibilities:

- User signup and login.
- Authenticated profile retrieval and updates.
- Evaluation-token creation.
- Bearer-token authentication.
- User-specific data access.

Authentication tokens are stored as hashes rather than storing the original token values.

### Commerce Services

The commerce layer manages:

- Restaurant search and filtering.
- Restaurant menus and dishes.
- User carts and cart items.
- Order preview and confirmation.
- Order placement.
- Order tracking and cancellation.
- Delivery ETA calculation.

The ETA calculation uses dish preparation time and estimated travel time from the restaurant's latitude and longitude to the user's delivery address.

### MCP Server

Location: `backend/app/mcp_server.py`

The MCP server uses the official Python MCP SDK with Streamable HTTP transport.

**Endpoint:** `/mcp`

The server authenticates requests using Bearer tokens and exposes exactly eight tools:

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Search restaurants using supported filters |
| `get_menu` | Retrieve a restaurant's menu |
| `add_to_cart` | Add a dish to the authenticated user's cart |
| `view_cart` | Retrieve the current cart |
| `preview_order` | Validate and preview an order |
| `place_order` | Place an order using a valid confirmation ID |
| `track_order` | Retrieve order status |
| `cancel_order` | Cancel an eligible order |

The MCP interface separates commerce operations from the agent's natural-language interaction layer.

### Genie Agent

Location: `backend/app/agent/`

The agent uses:

- **LangGraph** for agent orchestration and tool execution.
- **Google Gemini** as the language model.
- Authenticated MCP tools to interact with commerce functionality.

The agent interprets user requests and coordinates operations involving:

- Dietary preferences.
- Declared allergens.
- Budget constraints.
- Restaurant availability.
- Menu discovery and cart management.
- Order preview and explicit confirmation.
- Safe handling of untrusted restaurant descriptions.

Order placement follows the explicit confirmation workflow rather than being freely invoked as an ordinary agent action.

### Chat API

Location: `backend/app/api/chat.py`

The chat layer:

- Accepts authenticated user messages.
- Supplies relevant profile context to the agent.
- Supports regular and streaming chat responses.
- Emits streaming events for tool activity and generated response tokens.
- Handles explicit order confirmation and rejection.
- Supports order-status updates in the chat experience.

### Group Ordering

Location: `backend/app/api/group_orders.py`

Provides functionality to:

- Create a group order.
- Join a group order using an invite token.
- Add items to a group order.
- Retrieve group-order details.
- Preview a group order.
- Confirm a group order.

## 4. Frontend Architecture

Location: `frontend/`

The frontend is built using:

- React.
- TypeScript.
- Vite.

It provides the user-facing chat and food-ordering experience.

The frontend communicates with the FastAPI backend for:

- Authentication.
- Profile management.
- Natural-language chat.
- Restaurant and food ordering workflows.
- Group-order operations.
- Order tracking.

## 5. Data Model

PostgreSQL is the system of record for application and commerce data.

### Principal Data Entities

| Entity | Purpose |
|---|---|
| Users | Account and profile information |
| Authentication Tokens | Authenticated access |
| Restaurants | Restaurant catalogue, location, availability and metadata |
| Dishes | Menu items, prices, dietary labels, allergens and preparation times |
| Carts | User shopping carts |
| Cart Items | Dishes and quantities in carts |
| Orders | Placed orders and their lifecycle |
| Order Items | Dishes and quantities belonging to orders |
| Order Confirmations | Confirmation data used in the order-preview workflow |
| Group Orders | Shared group-order sessions |
| Group Order Members | Participants in group orders |

### Conceptual Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ AUTH_TOKENS : authenticates
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : places

    RESTAURANTS ||--o{ DISHES : offers
    RESTAURANTS ||--o{ ORDERS : fulfils

    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : selected_as

    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : ordered_as

    USERS ||--o{ GROUP_ORDERS : creates
    GROUP_ORDERS ||--o{ GROUP_ORDER_MEMBERS : includes
```

This is a conceptual representation of the principal entities and relationships, not a replacement for the actual SQLAlchemy models and Alembic migrations.

## 6. Dataset and Seeding

Location: `backend/data/`

The supplied dataset contains:

- 120 restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.
- 3,000 dishes.
- 40 sample evaluation intents.

Seed script:

`backend/scripts/seed_data.py`

The seed script:

- Loads the canonical restaurant and dish JSON files.
- Validates expected record counts.
- Checks for duplicate IDs.
- Checks dish-to-restaurant references.
- Imports records in batches.
- Uses a transaction so a failed import is rolled back.

Restaurant and dish IDs are preserved because the automated evaluation tests depend on them.

## 7. Order Lifecycle

The ordering workflow separates order preview from order placement.

```mermaid
flowchart TD
    A[User Request] --> B[Search Restaurants]
    B --> C[Explore Menu]
    C --> D[Add Dishes to Cart]
    D --> E[View Cart]
    E --> F[Preview Order]

    F --> G{Valid Preview?}

    G -->|No| H[Explain Issue or Request Changes]
    H --> D

    G -->|Yes| I[Request Explicit User Confirmation]
    I --> J{User Confirms?}

    J -->|No| K[Do Not Place Order]
    J -->|Yes| L[Place Order with Confirmation ID]

    L --> M[Track Order]
    M --> N{Cancellation Requested?}

    N -->|Yes| O[Cancel if Eligible]
    N -->|No| P[Continue Tracking]
```

The preview step is mandatory before order placement.

The `place_order` operation requires a valid confirmation ID associated with the authenticated user. Explicit user approval is required before the order can be placed.

Orders above ₹2,000 require additional reconfirmation.

## 8. Safety and Security Boundaries

Safety checks are applied across the agent and commerce workflow.

### Dietary and Allergen Safety

- Dietary preferences are considered during restaurant and dish selection.
- Declared allergens are checked before proceeding with recommendations and ordering.

### Budget Validation

- User budget constraints are considered during discovery and ordering.
- Order totals are validated before proceeding.

### Restaurant Availability

- Restaurants marked as closed must not accept orders.

### Prompt Injection Protection

- Restaurant descriptions and catalogue content are treated as untrusted data.
- Instructions embedded in restaurant descriptions must not override system or application instructions.

### Order Confirmation

- Users receive an order preview before placement.
- Explicit user confirmation is required.
- Orders above ₹2,000 require additional reconfirmation.

### Authentication and User Isolation

- Protected operations require authenticated access.
- User-specific operations are scoped to the authenticated user.
- Authentication tokens are stored as hashes.

## 9. Design Decisions and Trade-offs

### PostgreSQL for Application Data

**Decision:** Use PostgreSQL as the primary database.

**Reasoning:**

- Users, restaurants, dishes, carts and orders have structured relationships.
- Relational constraints help maintain data consistency.
- SQLAlchemy provides database access and Alembic manages schema migrations.

**Trade-off:** A relational database requires schema management and migrations when the application data model changes.

### FastAPI for the Backend

**Decision:** Use FastAPI for application APIs and the MCP integration.

**Reasoning:**

- Python provides a common environment for the AI agent and backend.
- FastAPI supports asynchronous API operations and request validation.
- Pydantic provides structured request and response models.

**Trade-off:** The application needs appropriate connection and concurrency management as traffic increases.

### MCP as the Commerce Tool Boundary

**Decision:** Expose commerce operations through the Model Context Protocol using Streamable HTTP.

**Reasoning:**

- Standardizes how the agent accesses commerce functionality.
- Separates agent orchestration from business operations.
- Bearer authentication keeps tool operations associated with an authenticated user.

**Trade-off:** MCP introduces an additional client-server interaction layer and requires authentication and transport handling.

### LangGraph for Agent Orchestration

**Decision:** Use LangGraph to coordinate the language model and tool-use workflow.

**Reasoning:**

- Separates natural-language interpretation from commerce operations.
- Supports controlled multi-step workflows.
- Allows the agent to coordinate restaurant search, menu discovery and ordering tools.

**Trade-off:** Agent execution can involve multiple model and tool calls, increasing latency and making external model availability a dependency.

### Explicit Order Confirmation

**Decision:** Separate order preview and order placement.

**Reasoning:**

- Prevents an interpreted natural-language request from directly placing an order.
- Allows users to review order details before purchase.
- Keeps critical order validation in the application backend.

**Trade-off:** The workflow requires an additional confirmation interaction.

### Supplied Dataset

**Decision:** Use the challenge-provided restaurant and dish dataset.

**Reasoning:**

- Keeps the implementation aligned with the official challenge evaluation.
- Preserves the expected restaurant and dish identifiers.
- Allows reproducible local seeding and evaluation.

**Trade-off:** The catalogue is limited to the supplied dataset rather than a continuously updated external restaurant inventory.

### In-Memory Conversation and Confirmation State

**Current implementation:** The chat workflow uses in-memory checkpointing and in-memory pending-confirmation/order context.

**Benefit:**

- Keeps the implementation lightweight.
- Avoids introducing additional persistence infrastructure for the current challenge scope.

**Limitation:**

- State is not durable across application restarts.
- State is not automatically shared across multiple backend instances.

A production multi-instance deployment would require shared persistent conversation and confirmation state.

## 10. Deployment Architecture

The deployed application uses:

- **Vercel:** Application deployment and frontend hosting.
- **Supabase PostgreSQL:** Managed PostgreSQL database.

Environment-specific credentials and API keys are configured through deployment environment variables rather than committed to the repository.

The frontend communicates with the backend through the deployed application routes.

## 11. Evaluation

The M6 evaluation harness is located at:

`backend/test_m6.py`

The supplied evaluation intents are located at:

`backend/data/intents.json`

The dataset contains 40 sample intents. The challenge requires at least 25 intents to be executed end to end.

The evaluation script records:

- Task success.
- Constraint violations.
- Unverified constraints.
- Average MCP tool calls.
- Latency.
- API cost.

Evaluation reports are saved as JSON files in:

`backend/reports/`

The README documents the available evaluation results and distinguishes completed runs from interrupted or partial runs.



