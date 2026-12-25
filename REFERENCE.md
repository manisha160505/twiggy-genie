# Reference

MCP tools, error codes, HTTP API and database. For the reasoning behind them, see [ARCHITECTURE.md](ARCHITECTURE.md).

## MCP tools

Streamable HTTP at `/mcp`, with `Authorization: Bearer <token>`. An asterisk marks a required argument. Each tool publishes JSON Schemas for its input and output, which `tools/list` returns in full.

| Tool | Kind | Arguments | Returns |
|---|---|---|---|
| `search_restaurants` | read-only | `query` (string), `cuisine` (South Indian/North Indian/Chinese/Biryani/Street Food/Healthy/Seafood/Desserts), `veg_only` (boolean), `no_onion_garlic` (boolean), `max_price` (integer ≥1), `max_total` (integer ≥1), `quantity` (integer 1–50), `min_rating` (number 0–5), `max_eta_minutes` (integer ≥1), `min_spice` (integer 0–5), `max_spice` (integer 0–5), `exclude_allergens` (list of string), `sort` (rating/price/eta), `limit` (integer 1–20) | SearchResult |
| `get_menu` | read-only | `restaurant_id`* (string), `safe_only` (boolean) | MenuResult |
| `add_to_cart` | write | `dish_id`* (string), `quantity` (integer 1–50), `restaurant_id` (string), `exclude_allergens` (list of string), `max_total` (integer ≥1), `replace_cart` (boolean), `no_onion_garlic` (boolean) | CartOut |
| `update_cart_item` | write, idempotent | `dish_id`* (string), `quantity`* (integer 0–50) | CartOut |
| `view_cart` | read-only | none | CartOut |
| `preview_order` | write | `exclude_allergens` (list of string), `max_total` (integer ≥0), `no_onion_garlic` (boolean) | PreviewOut |
| `place_order` | final, idempotent | `confirmation_id`* (string), `confirm_high_value` (boolean) | OrderOut |
| `track_order` | read-only | `order_id` (string) | OrderOut |
| `cancel_order` | final, idempotent | `order_id`* (string) | OrderOut |
| `get_usuals` | read-only | none | UsualsResult |

`exclude_allergens`, `max_total` and `no_onion_garlic` are limits the user stated for this order. Preview and placement enforce them along with the profile. On `preview_order`, a `max_total` of 0 removes an earlier cap.

Dishes, restaurants and cart lines carry an `image_url`. Dish photos show the kind of dish, and restaurant photos a typical dish of the cuisine. The dataset has no photos, so these are 46 freely licensed ones, credited in `backend/data/food_photos.json` and at `/credits`.

## Refusals

A refused MCP call is a tool error whose text is `CODE: message`. The HTTP API returns `{"code", "message"}`.

| Code | Meaning | What to do |
|---|---|---|
| `ALLERGEN_BLOCKED` | The dish contains something the user avoids | Offer another dish |
| `ALLERGEN_UNVERIFIED` | The label is missing, or menus don't track that allergen | Offer another dish. Treated as unsafe |
| `DIET_BLOCKED` | The dish doesn't fit the user's diet | Offer another dish |
| `ONION_GARLIC_BLOCKED` | The user asked for no onion or garlic | Offer another dish |
| `OVER_STATED_LIMIT` | The full bill is above the cap the user set | Change the cart, or ask about the cap |
| `RESTAURANT_CLOSED` | It can't take orders now | Offer another restaurant |
| `OUT_OF_RANGE` | The restaurant is in another city | Offer one nearby |
| `DIFFERENT_RESTAURANT` | The cart already has another restaurant's food | Ask, then retry with `replace_cart` |
| `WRONG_RESTAURANT` | The dish isn't on that restaurant's menu | Check the ids |
| `CART_EMPTY` | Nothing to preview | Add a dish |
| `CART_CHANGED`, `ORDER_CHANGED` | The cart, price, address or payment method changed after the preview | Preview again |
| `CONFIRMATION_INVALID` | No such id for this user | Preview first |
| `CONFIRMATION_EXPIRED` | More than 10 minutes old | Preview again |
| `CONFIRMATION_SUPERSEDED` | A newer preview replaced it | Use the newer id |
| `CONFIRMATION_USED` | It already placed an order | Nothing. No second order was made |
| `HIGH_VALUE_CONFIRMATION_REQUIRED` | Above ₹2,000 | Ask again, then retry with `confirm_high_value` |
| `CANNOT_CANCEL` | The kitchen has started, or the order is finished | Tell the user |
| `NOT_FOUND`, `BAD_QUANTITY`, `CART_BUSY` | Unknown id, bad number, or a simultaneous edit | Correct it or retry |

## HTTP API

Interactive docs with full schemas are at `/docs`. Every route needs a login, either the browser session or a bearer token, unless marked open.

| Route | Purpose |
|---|---|
| `POST /api/eval/token` | Open. A test user and MCP token from a diet, allergens, city and budget. The body is optional |
| `POST /api/auth/signup`, `/login`, `/logout` | Open. Session cookie |
| `GET /api/auth/me`, `PUT /api/profile`, `GET /api/profile/options` | Profile |
| `POST /api/auth/mcp-token`, `/api/auth/revoke-tokens` | Create a token for another assistant, or cancel all of them |
| `GET /api/browse` | Every restaurant in the user's city, including closed ones |
| `GET /api/restaurants`, `/api/restaurants/{id}/menu` | Search and menus |
| `GET`, `DELETE /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}` | Cart |
| `POST /api/orders/preview`, `POST /api/orders` | Preview, then place with the confirmation id |
| `GET /api/orders`, `/api/orders/{id}`, `POST /api/orders/{id}/cancel` | History, status, cancel |
| `GET /api/orders/{id}/events` | Live status (server-sent events) |
| `POST /api/chat`, `GET /api/chat/{id}` | Genie, streamed as server-sent events |
| `POST /api/voice/transcribe`, `POST /api/voice/speak` | A WAV recording to text, and text to a streamed reply (24 kHz, 16-bit mono samples). Hindi, Hinglish and English |
| `PUT /api/chat/{id}/checkout` | Changes the address or payment on the bill awaiting a yes, and issues a new confirmation |
| `GET /api/suggestions`, `/api/activity` | Ideas for the time of day, and every tool call made for this user |
| `/api/groups/...` | Start, join, pick and check out. Guests join with the link, without an account |
| `GET /api/attack-lab`, `POST /api/attack-lab/{id}/run` | Attack Lab |
| `GET /api/food/{file}`, `/api/food-credits` | Open. Dish photos, and their authors and licences |
| `GET /healthz` | Open. Health check |

## Database

MongoDB, and it must be a replica set because placing an order is a transaction. Atlas always is. Indexes are created at startup.

| Collection | Holds | Indexes |
|---|---|---|
| `users` | Profile, password hash, token version | Unique `email`. Test users expire after 7 days |
| `restaurants`, `dishes` | The dataset | City with cuisine. City with price. Restaurant |
| `carts` | One per user, with a version that only goes up | User (`_id`) |
| `confirmations` | What was previewed, as a hash, and its status | User with status. Removed after 30 days |
| `orders` | Items, bill, address, status timeline | **Unique `confirmation_id`**. User with date. Next status change |
| `conversations` | Chat history and stated limits | User with date |
| `groups` | Members, their diets and picks | Expire by themselves |
| `audit_events` | Tool, outcome, code and milliseconds for each MCP call | User with date. Removed after 30 days |
