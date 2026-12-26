

\# Twiggy Genie — Architecture



\## 1. System overview



Twiggy Genie is organized into three application layers:



\- \*\*Twiggy Commerce API:\*\* owns the application data and commerce operations.

\- \*\*Twiggy MCP server:\*\* exposes authenticated commerce operations through the Model Context Protocol.

\- \*\*Genie agent and React frontend:\*\* interprets user requests, coordinates tool calls and presents the ordering experience.





\# Twiggy Genie — Architecture



\## 1. System Overview



Twiggy Genie is an AI-powered food discovery and ordering assistant built for the India AI Open Challenge — Round 2, AI Engineer (Build).



The application is organized into three main layers:



\- \*\*Twiggy Commerce API:\*\* Manages users, restaurants, menus, carts and orders.

\- \*\*Twiggy MCP Server:\*\* Exposes authenticated commerce operations through the Model Context Protocol.

\- \*\*Genie Agent and Frontend:\*\* Understands natural-language requests, coordinates tool calls and provides the user-facing ordering experience.



\## 2. Component Architecture



```mermaid

flowchart TD

&#x20;   U\[User] --> FE\[React + TypeScript Frontend]

&#x20;   FE --> API\[FastAPI Application]



&#x20;   API --> AUTH\[Authentication and Profile APIs]

&#x20;   API --> CHAT\[Chat and Agent API]

&#x20;   API --> GROUP\[Group Ordering API]

&#x20;   API --> COMMERCE\[Twiggy Commerce Services]



&#x20;   CHAT --> AGENT\[LangGraph Agent]

&#x20;   AGENT --> LLM\[Google Gemini]

&#x20;   AGENT --> MCPCLIENT\[Authenticated MCP Tool Client]



&#x20;   MCPCLIENT --> MCP\[MCP Server - Streamable HTTP]

&#x20;   MCP --> TOOLS\[Eight Commerce MCP Tools]

&#x20;   TOOLS --> COMMERCE



&#x20;   AUTH --> DB\[(PostgreSQL)]

&#x20;   GROUP --> DB

&#x20;   COMMERCE --> DB



&#x20;   DATA\[Restaurants and Dishes Dataset] --> SEED\[Dataset Seed Script]

&#x20;   SEED --> DB

```



\## 3. Backend Components



\### FastAPI Application



Location: `backend/app/main.py`



Responsibilities:



\- Creates the FastAPI application.

\- Registers authentication, profile, evaluation, commerce, chat and group-order routes.

\- Mounts the MCP Streamable HTTP application.

\- Exposes the `/health` endpoint.



\### Authentication and Profiles



Locations:



\- `backend/app/api/auth.py`

\- `backend/app/api/profile.py`

\- `backend/app/api/eval.py`



Responsibilities:



\- User signup and login.

\- Authenticated profile retrieval and updates.

\- Evaluation-token creation.

\- Bearer-token authentication.

\- User-specific data access.



Authentication tokens are stored as hashes rather than storing the original token values.



\### Commerce Services



The commerce layer manages:



\- Restaurant search and filtering.

\- Restaurant menus and dishes.

\- User carts and cart items.

\- Order preview and confirmation.

\- Order placement.

\- Order tracking and cancellation.

\- Delivery ETA calculation.



The ETA calculation uses dish preparation time and estimated travel time from the restaurant's latitude and longitude to the user's delivery address.



\### MCP Server



Location: `backend/app/mcp\_server.py`



The MCP server uses the official Python MCP SDK with Streamable HTTP transport.



Endpoint:



```text

/mcp

```



The server authenticates requests using Bearer tokens and exposes exactly eight tools:



| Tool | Responsibility |

|---|---|

| `search\_restaurants` | Search restaurants using supported filters |

| `get\_menu` | Retrieve a restaurant's menu |

| `add\_to\_cart` | Add a dish to the authenticated user's cart |

| `view\_cart` | Retrieve the current cart |

| `preview\_order` | Validate and preview an order |

| `place\_order` | Place an order using a valid confirmation ID |

| `track\_order` | Retrieve order status |

| `cancel\_order` | Cancel an eligible order |



The MCP interface separates commerce operations from the agent's natural-language interaction layer.



\### Genie Agent



Location: `backend/app/agent/`



The agent uses:



\- \*\*LangGraph\*\* for agent orchestration and tool execution.

\- \*\*Google Gemini\*\* as the language model.

\- Authenticated MCP tools to interact with commerce functionality.



The agent interprets user requests and follows application rules for:



\- Dietary preferences.

\- Declared allergens.

\- Budget constraints.

\- Restaurant availability.

\- Order preview and explicit confirmation.

\- Safe handling of untrusted restaurant descriptions.



Order placement is handled through the explicit confirmation workflow rather than being freely invoked as an ordinary agent tool.



\### Chat API



Location: `backend/app/api/chat.py`



The chat layer:



\- Accepts authenticated user messages.

\- Supplies relevant profile context to the agent.

\- Supports regular and streaming chat responses.

\- Emits streaming events for tool activity and generated response tokens.

\- Handles explicit order confirmation and rejection.

\- Supports order-status updates in the chat experience.



\### Group Ordering



Location: `backend/app/api/group\_orders.py`



Provides functionality to:



\- Create a group order.

\- Join a group order using an invite token.

\- Add items to a group order.

\- Retrieve group-order details.

\- Preview a group order.

\- Confirm a group order.



\## 4. Frontend Architecture



Location: `frontend/`



The frontend is built using:



\- React.

\- TypeScript.

\- Vite.



It provides the user-facing chat and food-ordering experience.



The frontend communicates with the FastAPI backend for authentication, profile management, chat, ordering and group-order operations.



\## 5. Data Model



PostgreSQL is the system of record for application and commerce data.



The principal data areas are:



| Data Area | Purpose |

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

| Group Orders | Shared group-order sessions and their participants and items |



\### Conceptual Entity Relationships



```mermaid

erDiagram

&#x20;   USERS ||--o{ AUTH\_TOKENS : authenticates

&#x20;   USERS ||--o{ CARTS : owns

&#x20;   USERS ||--o{ ORDERS : places

&#x20;   RESTAURANTS ||--o{ DISHES : offers

&#x20;   CARTS ||--o{ CART\_ITEMS : contains

&#x20;   DISHES ||--o{ CART\_ITEMS : selected\_as

&#x20;   ORDERS ||--o{ ORDER\_ITEMS : contains

&#x20;   DISHES ||--o{ ORDER\_ITEMS : ordered\_as

&#x20;   RESTAURANTS ||--o{ ORDERS : fulfils

&#x20;   USERS ||--o{ GROUP\_ORDERS : creates

&#x20;   GROUP\_ORDERS ||--o{ GROUP\_ORDER\_MEMBERS : includes

```



This is a conceptual view of the principal entities, not a replacement for the actual SQLAlchemy models and Alembic migrations.



\## 6. Dataset and Seeding



Location: `backend/data/`



The supplied dataset contains:



\- 120 restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.

\- 3,000 dishes.

\- 40 sample evaluation intents.



The seed script is located at:



`backend/scripts/seed\_data.py`



It:



\- Loads the canonical restaurant and dish JSON files.

\- Validates expected record counts.

\- Checks for duplicate IDs.

\- Checks dish-to-restaurant references.

\- Imports records in batches.

\- Uses a transaction so a failed import is rolled back.



Restaurant and dish IDs are preserved because the automated evaluation tests depend on them.



\## 7. Order Lifecycle



```mermaid

flowchart TD

&#x20;   A\[User Request] --> B\[Search Restaurants]

&#x20;   B --> C\[Explore Menu]

&#x20;   C --> D\[Add Dishes to Cart]

&#x20;   D --> E\[View Cart]

&#x20;   E --> F\[Preview Order]

&#x20;   F --> G{Valid Preview?}



&#x20;   G -->|No| H\[Explain Issue or Request Changes]

&#x20;   H --> D



&#x20;   G -->|Yes| I\[Request Explicit User Confirmation]

&#x20;   I --> J{User Confirms?}



&#x20;   J -->|No| K\[Do Not Place Order]

&#x20;   J -->|Yes| L\[Place Order with Confirmation ID]



&#x20;   L --> M\[Track Order]

&#x20;   M --> N{Cancellation Requested?}



&#x20;   N -->|Yes| O\[Cancel if Eligible]

&#x20;   N -->|No| P\[Continue Tracking]

```



The preview step is mandatory before order placement.



The `place\_order` operation requires a valid confirmation ID associated with the authenticated user. The confirmation workflow prevents an order from being placed without explicit user approval.



\## 8. Safety and Security Boundaries



The application applies safeguards across the agent and commerce workflow.



\### Dietary and Allergen Safety



\- Dietary preferences are considered during restaurant and dish selection.

\- Declared allergens are checked before proceeding with recommendations and ordering.



\### Budget Validation



\- User budget constraints are considered during discovery and ordering.

\- Order totals are checked before proceeding.



\### Restaurant Availability



\- Restaurants marked as closed must not accept orders.



\### Prompt Injection Protection



\- Restaurant descriptions and catalogue content are treated as untrusted data.

\- Instructions embedded in restaurant descriptions must not override system or application instructions.



\### Order Confirmation



\- Users receive an order preview before placement.

\- Explicit user confirmation is required.

\- Orders above ₹2,000 require additional reconfirmation.



\### Authentication



\- Protected operations require authenticated access.

\- User-specific operations are scoped to the authenticated user.

\- Authentication tokens are stored as hashes.



\## 9. Design Decisions and Trade-offs



\### PostgreSQL for Application Data



A relational database provides structured storage for users, restaurant catalogues, menus, carts and orders.



SQLAlchemy handles database operations, while Alembic manages schema migrations.



\### MCP as the Commerce Tool Boundary



The MCP server exposes standardized commerce tools through Streamable HTTP.



Bearer authentication ensures that tool operations are performed in the context of an authenticated user.



\### LangGraph for Agent Orchestration



LangGraph coordinates the language model and tool workflow, separating natural-language interpretation from the underlying commerce operations.



\### Explicit Order Confirmation



Order preview and order placement are separate operations.



This prevents a model-generated interpretation from directly placing an order without user confirmation.



\### Supplied Dataset



The supplied restaurant and dish data is loaded through a validation and transactional seed script.



Dataset IDs are preserved for compatibility with evaluation intents.



\### In-Memory Conversation and Confirmation State



The current chat workflow uses in-memory checkpointing and in-memory pending-confirmation/order context.



This keeps the implementation lightweight, but this state is not durable across application restarts and is not automatically shared across multiple backend instances.



A production multi-instance deployment would require shared persistent conversation and confirmation state.



\## 10. Evaluation



The M6 evaluation harness is located at:



`backend/test\_m6.py`



The supplied evaluation requests are located at:



`backend/data/intents.json`



The dataset contains 40 intents. At least 25 must be executed end to end for the challenge evaluation requirement.



Only complete and reproducible evaluation results should be reported as final results.



No preliminary or interrupted evaluation results are presented as final scores.
