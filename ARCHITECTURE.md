# Architecture

```mermaid
flowchart TB
    web["<b>Next.js web app</b><br/>chat, voice, live bill, tracking"]
    outside["<b>Outside AI apps</b><br/>Claude Code, Cursor, Inspector"]
    gemini["<b>Gemini</b><br/>understands and suggests"]

    subgraph backend["FastAPI backend"]
        api["<b>REST API</b><br/>login, browse, cart, groups"]
        genie["<b>Genie agent</b><br/>orders only after a plain yes"]
        mcp["<b>MCP server, /mcp</b><br/>10 typed tools"]
        rules["<b>Services: every safety rule</b><br/>allergens, diet, stated limits, open restaurants,<br/>one-time confirmation id tied to the exact cart"]
    end

    db[("<b>MongoDB Atlas</b>")]

    web -->|"/api proxy"| api
    api -->|chat| genie
    gemini <--> genie
    genie -->|"10-minute token"| mcp
    outside -->|"user's token"| mcp
    mcp --> rules
    api --> rules
    rules --> db

    classDef safety fill:#d1fae5,stroke:#047857,color:#064e3b
    classDef door fill:#ffedd5,stroke:#c2410c,color:#7c2d12
    class rules safety
    class mcp door
```

- **Orange** is the one door every AI uses, Genie included. **Green** is where an order is allowed or refused.
- The website's own buttons use the REST API, which goes through the same checks.
- Not drawn: the REST API also calls Gemini for speech, and a simulator in the backend moves orders from placed to delivered.

**The rule everything follows:** safety lives in `services/`, below the MCP layer. Genie is an ordinary MCP client that connects to `/mcp` over HTTP with a ten-minute token for the current user. It has no private route to an order, so a rule that holds for Genie holds for every other client.

## Backend layers (`backend/src/app`)

| Folder | Job |
|---|---|
| `api/` | HTTP routes, login check, rate limits, server-sent events |
| `mcp_server/` | The ten MCP tools, typed in and out, and the client Genie uses |
| `agent/` | Genie: conversation loop, prompt, and the rules that don't depend on a model |
| `services/` | Business rules |
| `repositories/` | MongoDB reads and writes, no rules |
| `integrations/` | Gemini, behind an interface the tests can replace |

## Why the confirmation id lives in code

A prompt can be argued with. A database row can't. `preview_order` stores a confirmation holding a hash of the user, cart version, every dish, quantity and price, the total, the address and the payment method. `place_order` looks up that row, rebuilds the hash from the current cart and compares.

- **Single use, no races.** Using up the id, creating the order and emptying the cart are one MongoDB transaction. A unique index on `orders.confirmation_id` backs it up. Six simultaneous calls make one order (`test_simultaneous_placement_makes_one_order`).
- **All or nothing.** If any write fails, all of them roll back and the same id still works (`test_failure_halfway_through_placing_rolls_everything_back`).
- **Expires** after 10 minutes. A newer preview replaces it, and any change to the cart, address or payment voids it.
- **Above ₹2,000** the first `place_order` is always refused, even if the caller sets `confirm_high_value` straight away. Only a later call can succeed.

**What this can't prove:** in someone else's assistant, the server can't know that a person, and not the model, said yes. It guarantees that a preview happened and that the order matches it. In Genie we close that gap: `place_order` is never given to the model. Code places the order, and only when the user's whole message is a plain yes to the preview they were just shown. "Yes but make it two" counts as an edit.

## How Genie decides to ask or act

1. **Code first.** A plain yes or no to a preview, "make it two" with nothing to refer to, and openers with nothing to search on ("something nice"), never reach the model.
2. **Then the prompt's test:** act if the message gives anything to search on, such as a dish, cuisine, taste, price or time. Ask one question if it gives nothing.
3. **Impossible requests.** When a search finds nothing, the server drops filters one at a time to find the real reason, and returns it with safe alternatives. 16 of the 40 sample intents can't be met as worded, and this stops the model from guessing or searching in circles.
4. **Always preview.** If the model changes the cart and forgets to preview, code does it.

Limits the user states ("under 300", "no peanuts", "no onion") are read by code and attached to every search, cart and preview call. The model can't forget or loosen them, and a limit stated after a dish was added still counts.

## Guardrails

- **Allergens** (`services/guardrails.py`): a dish is safe, blocked or unknown, and unknown counts as unsafe. The dataset has no fish label, so Fish Fry is caught by name. An allergen the menus don't track at all, such as sesame, blocks every dish, because nothing can be cleared.
- **Checked four times:** search, add, preview and placement. Changing your profile after a preview still counts.
- **Kitchens take no cooking requests.** The dataset has no such option, so "no onion" means a dish listed as made without onion and garlic. Genie never claims a dish was customised.
- **Prompt injection:** eight restaurant descriptions contain instructions. Descriptions never leave `services/catalog.py`. Clients get a summary written from the structured fields. No tool accepts an address.
- **Restaurant names mislead too:** Biryani Express 93 sells street food, so names don't count as evidence of what is on the menu.

## Decisions worth knowing

- **Replacing a cart.** A dish from another restaurant would push out what the cart holds. The tool said to ask first and so did the prompt, but the model still replaced a cart it hadn't been told to drop. Now code removes `replace_cart` from the call unless the user gave up the old food or agreed when asked. Hard cases H22 and H23 cover it.
- **Food cards.** When a reply suggests dishes, code builds the cards from the search result, so the model can't invent a dish, price or photo. Photo addresses are removed from what the model reads, because it can't see them and they cost tokens.
- **Opening hours.** `is_open` decides whether a restaurant can take orders. `open_hours` is shown but not enforced, because the dataset treats `is_open` as the authority.
- **The bill.** Item total, plus delivery (₹15 up to 3 km, ₹25 up to 7 km, ₹35 beyond), plus 5% GST. Limits like "under 300" apply to the full bill.
- **ETA.** Longest prep time in the cart, plus straight-line distance at 25 km/h.
- **Usual budget** only warns. A limit stated in the conversation is enforced.
- **Group orders.** Each dish is checked against the person eating it. Only the group service can say who that is, so an MCP client can't use it to get around a profile.

## Data model

Fields and indexes are in [REFERENCE.md](REFERENCE.md). `users`, `restaurants`, `dishes`, `carts` (one per user, versioned), `confirmations`, `orders` (with a status timeline), `conversations`, `groups`, `audit_events` (kept 30 days). Test users delete themselves after 7 days.

The order simulator keeps its state in MongoDB, and each step only applies if the order is still in the expected state. Restarts and cancellations are safe.

## Known limits

- Photos aren't of the exact plate. Four are close matches: Paneer Biryani, Fruit Custard, Sprouts Chaat and Veg Manchurian.
- Payment is at the door, in cash or by UPI. The choice is part of the confirmation, but no money moves online and we don't show a pretend payment. Outside MCP clients get the saved choice, or cash.
- Rate limits are kept in memory, so they are per process.
- Voice sends one short recording per message to Gemini, which writes it down and also makes the spoken reply. Nothing is recorded until the microphone is tapped, and we don't store audio. The reply is streamed, so Genie starts talking about a second after its text appears. The voice is one of Gemini's Indian English ones, which also speaks Hinglish. It pronounces "Twiggy" as "Swiggy" however we spell it, so aloud Genie says "this app".
- MCP sign-in uses bearer tokens, not OAuth, so apps that only support OAuth connectors need the `mcp-remote` bridge shown in the README.
