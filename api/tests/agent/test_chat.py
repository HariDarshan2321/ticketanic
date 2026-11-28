ANNA = "rsv-3eeb36b503f1"


def test_chat_reuses_the_guest_agent(client):
    body = client.post(f"/chat/{ANNA}", json={"text": "Any news? It is getting colder."}).json()
    assert not body["handover"]
    assert body["case_id"] == "c-3b9f04e1d2a7"
    assert "Kowalczyk" in body["reply"]
    assert [m["sender"] for m in body["messages"]] == ["guest", "agent"]


def test_chat_hotel_request_hands_over(client):
    body = client.post(f"/chat/{ANNA}", json={"text": "Can you book us a hotel?"}).json()
    assert body["handover"]
    assert "handover_request" in body["guardrail_flags"]
