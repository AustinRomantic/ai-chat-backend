from uuid import uuid4

import pytest

from app.services.llm_service import llm_service


def test_conversations_and_chat_require_token(client) -> None:
    conversation_id = str(uuid4())
    path = f"/conversations/{conversation_id}"
    chat_payload = {"conversation_id": conversation_id, "message": "测试消息"}
    cases = [
        ("GET", "/conversations", None),
        ("POST", "/conversations", {"title": "测试会话"}),
        ("GET", path, None),
        ("PATCH", path, {"title": "新标题"}),
        ("DELETE", path, None),
        ("GET", f"{path}/messages", None),
        ("POST", "/chat", chat_payload),
        ("POST", "/chat/stream", chat_payload),
    ]
    for method, url, payload in cases:
        response = client.request(method, url, json=payload)
        assert response.status_code == 401, (method, url)
        assert response.headers.get("www-authenticate") == "Bearer"


def test_users_can_only_access_their_own_conversations(
    client, bearer_headers, monkeypatch
) -> None:
    headers_a = bearer_headers("day26-a@example.com")
    headers_b = bearer_headers("day26-b@example.com")

    def unexpected_model_call(*args, **kwargs):
        pytest.fail("越权请求不应调用模型")

    monkeypatch.setattr(llm_service, "chat_with_messages", unexpected_model_call)
    monkeypatch.setattr(llm_service, "chat_with_messages_stream", unexpected_model_call)

    created_a = client.post(
        "/conversations", headers=headers_a, json={"title": "A 的会话"}
    )
    created_b = client.post(
        "/conversations", headers=headers_b, json={"title": "B 的会话"}
    )
    assert created_a.status_code == created_b.status_code == 201
    id_a = created_a.json()["id"]
    id_b = created_b.json()["id"]

    for headers, expected_id in [(headers_a, id_a), (headers_b, id_b)]:
        response = client.get("/conversations", headers=headers)
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert [item["id"] for item in response.json()["items"]] == [expected_id]

    path_a = f"/conversations/{id_a}"
    chat_payload = {"conversation_id": id_a, "message": "测试消息"}
    cases = [
        ("GET", path_a, None),
        ("PATCH", path_a, {"title": "新标题"}),
        ("DELETE", path_a, None),
        ("GET", f"{path_a}/messages", None),
        ("POST", "/chat", chat_payload),
        ("POST", "/chat/stream", chat_payload),
    ]
    for method, url, payload in cases:
        response = client.request(method, url, json=payload, headers=headers_b)
        assert response.status_code == 404, (method, url)
        assert response.json()["error_code"] == "CONVERSATION_NOT_FOUND"

    detail = client.get(path_a, headers=headers_a)
    assert detail.status_code == 200
    assert detail.json()["title"] == "A 的会话"

    history = client.get(f"{path_a}/messages", headers=headers_a)
    assert history.status_code == 200
    assert history.json()["total"] == 0
