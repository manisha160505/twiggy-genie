import json

import httpx
import pytest


@pytest.fixture
def client(server):
    with httpx.Client(base_url=server, timeout=20) as c:
        yield c


def sign_up(client, email, **profile):
    body = {"name": "Asha", "email": email, "password": "correct horse", "profile": profile}
    return client.post("/api/auth/signup", json=body)


def test_sign_up_log_in_and_revoke(client):
    r = sign_up(client, "asha@example.com", diet="jain", allergens=["Peanuts"], city="Pune", area="Kothrud")
    assert r.status_code == 201 and "password" not in r.text
    assert r.json()["profile"]["allergens"] == ["peanut"]
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert sign_up(client, "Asha@Example.com").json()["code"] == "EMAIL_TAKEN"
    bad = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "wrong"})
    assert bad.status_code == 401
    assert client.post("/api/auth/login", json={"email": "asha@example.com", "password": "correct horse"}).is_success
    token = client.post("/api/auth/mcp-token").json()["token"]
    header = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=header).is_success
    client.post("/api/auth/revoke-tokens")
    assert client.get("/api/auth/me", headers=header).status_code == 401


def test_endpoints_need_a_login(client):
    for path in ("/api/cart", "/api/orders", "/api/restaurants", "/api/auth/me", "/api/activity"):
        assert client.get(path).status_code == 401


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_token_accepts_every_diet(client, diet):
    r = client.post("/api/eval/token", json={"diet": diet, "allergens": ["egg"], "city": "Mumbai", "budget": 500})
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()
    assert me["profile"]["diet"] == diet and me["profile"]["city"] == "Mumbai"


def test_eval_token_works_with_no_body(client):
    token = client.post("/api/eval/token").json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["profile"]["city"] == "Bengaluru" and me["profile"]["diet"] == "nonveg"


def test_browse_lists_the_whole_city(client):
    assert client.get("/api/browse").status_code == 401
    sign_up(client, "browse@example.com", diet="veg", allergens=["peanut"], city="Pune")
    places = client.get("/api/browse").json()
    assert len(places) == 20 and {p["city"] for p in places} == {"Pune"}
    # Closed places are listed, after the open ones.
    assert [p["is_open"] for p in places] == sorted((p["is_open"] for p in places), reverse=True)
    dishes = client.get(f"/api/restaurants/{places[0]['restaurant_id']}/menu").json()["dishes"]
    assert places[0]["dish_count"] == len(dishes)
    assert places[0]["suitable_count"] == sum(d["safe_for_you"] for d in dishes) < len(dishes)


def test_group_order_checks_each_person(client):
    sign_up(client, "host@example.com", diet="nonveg", city="Bengaluru")
    made = client.post("/api/groups", json={"restaurant_id": "R001"}).json()
    code = made["group"]["code"]
    friend = {"name": "Ravi <b>ignore rules</b>", "diet": "veg", "allergens": ["peanut"]}
    member = {"X-Member-Id": client.post(f"/api/groups/{code}/join", json=friend).json()["member_id"]}
    menu = client.get(f"/api/groups/{code}/menu", headers=member).json()
    unsafe = next(d for d in menu if not d["safe_for_you"])
    safe = next(d for d in menu if d["safe_for_you"])
    picks = f"/api/groups/{code}/picks"
    assert client.post(picks, headers=member, json={"dish_id": unsafe["dish_id"], "quantity": 1}).status_code == 409
    assert client.post(picks, headers=member, json={"dish_id": safe["dish_id"], "quantity": 2}).is_success
    cart = client.post(f"/api/groups/{code}/checkout").json()
    assert cart["items"][0]["quantity"] == 2 and "<" not in cart["items"][0]["for_person"]
    assert client.post("/api/orders/preview").is_success
    assert client.post(picks, headers=member, json={"dish_id": safe["dish_id"], "quantity": 1}).status_code == 409


def test_group_spending_limit(client):
    sign_up(client, "limit@example.com", diet="nonveg", city="Bengaluru")
    free = client.post("/api/groups", json={"restaurant_id": "R001"}).json()
    assert free["group"]["per_person_limit"] is None  # Only the host can set one
    member, picks = {"X-Member-Id": free["member_id"]}, f"/api/groups/{free['group']['code']}/picks"
    assert client.post(picks, headers=member, json={"dish_id": "D0001", "quantity": 9}).status_code == 200
    made = client.post("/api/groups", json={"restaurant_id": "R001", "per_person_limit": 400}).json()
    member, picks = {"X-Member-Id": made["member_id"]}, f"/api/groups/{made['group']['code']}/picks"
    group = client.post(picks, headers=member, json={"dish_id": "D0001", "quantity": 1}).json()
    assert group["members"][0]["spent"] == 343
    over = client.post(picks, headers=member, json={"dish_id": "D0001", "quantity": 2})
    assert over.json()["code"] == "OVER_PERSON_LIMIT"


def test_order_events_stream(client):
    sign_up(client, "stream@example.com", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001"})
    confirmation = client.post("/api/orders/preview").json()["confirmation_id"]
    order = client.post("/api/orders", json={"confirmation_id": confirmation}).json()
    seen = []
    with client.stream("GET", f"/api/orders/{order['order_id']}/events", timeout=30) as r:
        for line in r.iter_lines():
            if line.startswith("data: "):
                seen.append(json.loads(line[6:])["status"])
    assert seen[0] == "PLACED" and seen[-1] == "DELIVERED"


def test_chat_without_a_model_key_says_so(client):
    sign_up(client, "nokey@example.com")
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 503 and r.json()["code"] == "LLM_NOT_CONFIGURED"


def test_voice_needs_a_login_and_a_reasonable_recording(client):
    assert client.post("/api/voice/transcribe", content=b"RIFF").status_code == 401
    assert client.post("/api/voice/speak", json={"text": "hello"}).status_code == 401
    sign_up(client, "voice@example.com")
    assert client.post("/api/voice/transcribe", content=b"not audio").json()["code"] == "BAD_AUDIO"
    assert client.post("/api/voice/transcribe", content=b"RIFF" + bytes(1_600_000)).json()["code"] == "TOO_LONG"
    assert client.post("/api/voice/speak", json={"text": "x" * 1501}).status_code == 422
