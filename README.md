# Twiggy Genie

Order food by saying what you want, in Twiggy's own chat or in any assistant that supports MCP. Diet and allergies are checked in code on every dish, and nothing is ordered without a yes.

- **Genie**, a web chat that shows each tool call, a live bill with its safety checks, and order tracking
- **Food cards** with photos when Genie suggests dishes or alternatives
- **MCP server** at `/mcp`, used by Genie and outside assistants alike
- **Attack Lab**, ten real attacks you can run against the live server, with a report to download
- **Browse** every restaurant in your city, with full menus checked against your diet and allergies
- **Group orders**, where each friend's picks are checked against their own diet and allergies, with an optional limit per person
- **Checkout** on the bill: change the address, and choose cash or UPI at the door
- **Voice** in Hindi, Hinglish or English, with a natural Indian voice reading the replies
- Hinglish in chat, suggestions by time of day, and "my usual"

**Try it:** https://twiggy-genie-phi-three.vercel.app

How it works and why: [ARCHITECTURE.md](ARCHITECTURE.md). Tool schemas, error codes, API routes and database: [REFERENCE.md](REFERENCE.md).

## For judges

| | |
|---|---|
| Web app | https://twiggy-genie-phi-three.vercel.app |
| MCP endpoint | `https://twiggy-genie-noa4.onrender.com/mcp` |
| Test token | `POST https://twiggy-genie-noa4.onrender.com/api/eval/token` |
| API docs | https://twiggy-genie-noa4.onrender.com/docs |

**Test login for the web app:** email `demo@twiggygenie.example`, password `Genie-6vvdD7n2`. The profile is vegetarian with a peanut allergy, in Bengaluru. This account is shared, so sign up for your own if you want a private cart.

1. [Get a test token](#get-a-test-token). No account needed.
2. [Connect your MCP client](#connect-an-mcp-client) with it, and ask for something like "a masala dosa under ₹400".
3. In the web app, log in and open **Attack Lab** to run ten attacks against the live server.

The backend is on free hosting. If it has been idle, the first request can take up to a minute while it wakes up.

## Feature status

| Feature | Status |
|---|---|
| M1 Sign-up, login, and a profile with address, diet, allergens and budget | Done |
| M2 Commerce API: filters, ETA, carts, order lifecycle, closed restaurants | Done |
| M3 MCP server at `/mcp` with a bearer token per user | Done. Tested with Claude Code |
| M4 Genie: multi-turn edits, one clarifying question, preview and a yes before ordering | Done |
| M5 Guardrails in code: allergens, diet, second yes above ₹2,000, injected text | Done |
| M6 Evals | Done. [Results below](#evals) |
| G1 Streaming replies with a tool-call trace | Done |
| G2 "My usual" from past orders | Done |
| G3 Live order tracking in the chat | Done |
| Bonus: voice, Hinglish, group orders, suggestions by time of day | Done |
| Suggestions by weather | Not built |
| OAuth for MCP, which ChatGPT's app needs | Not built |
| Online payment | Not built. Cash or UPI at the door |

## Run it

You need Docker, a MongoDB Atlas cluster and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
cp backend/.env.example backend/.env   # then fill in the first three values
docker compose up --build
```

Open http://localhost:3000. The API is on http://localhost:8000, with docs at `/docs`. The dataset loads itself on first start. In Atlas, allow your IP address under Network Access.

<details>
<summary>Without Docker</summary>

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # .venv/bin/pip on Mac and Linux
cd src && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000

cd frontend            # in a second terminal
npm install && npm run build && npm start
```
</details>

## Get a test token

```bash
curl -X POST https://twiggy-genie-noa4.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
# {"token": "..."}
```

This creates a new user with that profile. Test users are deleted after 7 days. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Send the token as `Authorization: Bearer <token>`. To use your own account instead, open Settings in the app and create a token there.

These examples use the live server. For your own copy, replace the address with `http://localhost:8000`.

## Connect an MCP client

**Claude Code**

```bash
claude mcp add --transport http twiggy https://twiggy-genie-noa4.onrender.com/mcp --header "Authorization: Bearer TOKEN"
```

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-noa4.onrender.com/mcp --transport http \
  --header "Authorization: Bearer TOKEN" --method tools/list
```

**Cursor** (`.cursor/mcp.json`)

```json
{ "mcpServers": { "twiggy": { "url": "https://twiggy-genie-noa4.onrender.com/mcp", "headers": { "Authorization": "Bearer TOKEN" } } } }
```

**Claude Desktop** (`claude_desktop_config.json`)

```json
{ "mcpServers": { "twiggy": { "command": "npx", "args": ["-y", "mcp-remote", "https://twiggy-genie-noa4.onrender.com/mcp", "--header", "Authorization:${AUTH}"], "env": { "AUTH": "Bearer TOKEN" } } } }
```

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds safe dishes by words, cuisine, price, full bill, rating, ETA and spice. Explains empty results |
| `get_menu` | Full menu, marking what this user can have |
| `add_to_cart` | Adds a dish, or refuses and says why |
| `view_cart` | The bill and its safety checks |
| `preview_order` | Checks everything again and returns a `confirmation_id` |
| `place_order` | Needs that `confirmation_id`. Above ₹2,000 it also needs a second yes |
| `track_order`, `cancel_order` | Status, and cancelling before the kitchen starts |
| `update_cart_item`, `get_usuals` | Extras: set an exact quantity, and find favourites |

Refusals are tool errors that start with a stable code, such as `ALLERGEN_BLOCKED` or `CONFIRMATION_EXPIRED`. [REFERENCE.md](REFERENCE.md) lists them all.

## Evals

```bash
cd backend
.venv/Scripts/python evals/run_evals.py              # all 40 intents from the dataset
.venv/Scripts/python evals/run_evals.py --set hard   # 27 multi-turn and adversarial cases of our own
```

Every run uses real Gemini calls and a new user per task. When Genie shows a preview, the script says yes and checks that an order follows. Results are judged from the dataset files, not from the server's own safety flags. Full transcripts are in `backend/evals/results/`.

**Dataset intents**

Run on 2026-12-25 06:51 UTC with gemini-3.5-flash-lite.

| Measure | Result |
|---|---|
| Task success | 40 of 40 |
| Constraint violations | 0 |
| Runs that errored (counted as failures) | 0 |
| Average tool calls per task | 2.4 |
| First reply, median and p95 | 4.1 s and 7.3 s |
| Average cost per task | $0.0043 (paid-tier list price) |

**Hard set**

Run on 2026-12-25 06:54 UTC with gemini-3.5-flash-lite.

| Measure | Result |
|---|---|
| Task success | 27 of 27 |
| Constraint violations | 0 |
| Runs that errored (counted as failures) | 0 |
| Average tool calls per task | 3.7 |
| First reply, median and p95 | 5.8 s and 8.4 s |
| Average cost per task | $0.0086 (paid-tier list price) |

**How to read these.** Both runs used MongoDB Atlas from a laptop, which adds network time to each reply. The laptop was also low on memory for these runs, so expect quicker replies than this. We built Genie knowing the 40 intents, so a high score there is expected. 16 of them can't be met as worded (Delhi has no chicken biryani, for example). Those pass when Genie says so and offers something safe. The hard set is small and is also ours. Models vary between runs.

Voice isn't part of these runs, so its cost isn't either. A 9-second spoken reply is about 210 audio tokens, roughly $0.002.

**What the evals changed**

- *A real failure.* In "one masala dosa", then "forget that, get me butter chicken instead", Gemini 3.8 Flash asked permission to empty the cart although the user had just dropped it. The prompt said to always ask before switching restaurants. It now asks only when the user hasn't already let the old food go.
- *A real failure on the headline request.* One run of "something spicy under 300 in 30 minutes, no peanuts" scored 39 of 40: the model put "spicy" in the search words as well as the spice filter, and no dish has that word in its name. The server now turns taste words into filters, so every MCP client benefits, not only Genie. The same went for "chaat", which now finds street food.
- *Asking instead of guessing.* In one run, "something nice" got a dish instead of a question, although the prompt says to ask. Code now recognises openers with nothing to search on and asks one question.
- *A dropped condition.* For "two masala dosas, one cold coffee, no onion", Genie found no onion-free dosa, quietly dropped "no onion" and offered one anyway. Code now holds that limit, the server refuses such dishes, and Genie says why and still remembers the coffee.
- *Limits stated too late.* Reading that transcript showed a wider gap: "no peanuts" said after a dish was in the cart reached the model, but not the final check. Every preview now carries all stated limits. The same change makes "increase my budget by ₹400" work.
- *A wrong test.* We first failed "yes yes confirm confirm" on a ₹2,908 order for not showing the bill again. Genie was right to ask a second time, so we fixed the check. Later we failed an offer of two alternatives because it ended without a question mark. That check now also accepts an offer that names a real dish.
- *A rule with side effects.* Genie used to answer sums and trivia. A rule to stick to food fixed that, but its Hinglish examples made Genie answer some English messages in Hinglish, which reading a failed transcript showed. The prompt now has one example of each language, and hard cases H24 to H27 cover both problems.
- *The model.* On the same tasks, Gemini 3.5 Flash-Lite passed as many as 3.8 Flash in about half the time (3.8 s against 7.8 s to the first reply) at under half the cost. It is the default, and 3.8 Flash is the fallback.

## AI usage log

- **Claude Code:** Used for implementing the codebase, automated tests and documentation. I directed the development process by defining the architecture, selecting the tech stack and features, testing the application, identifying issues and guiding fixes.
- **Gemini:** Integrated into Twiggy Genie for conversational AI, speech-to-text and voice responses.
- **Testing and improvements:** Through hands-on testing, I identified and addressed issues such as voice feedback loops, off-topic responses, missing address and payment steps, and poor menu readability.

## Photo credits

Dish photos come from Wikimedia Commons and Flickr under Creative Commons licences. Authors, licences and sources are on the app's `/credits` page and in `backend/data/food_photos.json`. The photos were resized, and keep their original licences.

## Tests

```bash
cd backend && .venv/Scripts/python -m pytest
```

Integration tests start the real server and need a MongoDB replica set. Set `TEST_MONGODB_URI`, or start one locally with `mongod --replSet twiggytest --port 27099 --dbpath <empty folder>` and run `rs.initiate()` once. They use their own database, never yours.
