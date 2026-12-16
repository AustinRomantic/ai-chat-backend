from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import BizException
from app.services.llm_service import llm_service

pytestmark = pytest.mark.usefixtures("authenticate_client")


def create_conversation(
    client: TestClient,
) -> str:
    response = client.post(
        "/conversations",
        json={
            "title": "Chat 自动化测试",
            "system_prompt": "你是测试助手。",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


def test_non_stream_chat_persists_history(
    client: TestClient,
    monkeypatch,
) -> None:
    conversation_id = create_conversation(client)

    captured_calls: list[list[dict[str, str]]] = []

    def fake_chat(
        messages: list[dict[str, str]],
    ) -> str:
        captured_calls.append(messages)

        return f"第 {len(captured_calls)} 次模拟回答"

    monkeypatch.setattr(
        llm_service,
        "chat_with_messages",
        fake_chat,
    )

    first_response = client.post(
        "/chat",
        json={
            "conversation_id": conversation_id,
            "message": "请记住我喜欢 TypeScript。",
        },
    )

    assert first_response.status_code == 200
    assert first_response.json()["reply"] == "第 1 次模拟回答"

    second_response = client.post(
        "/chat",
        json={
            "conversation_id": conversation_id,
            "message": "我喜欢什么语言？",
        },
    )

    assert second_response.status_code == 200
    assert second_response.json()["reply"] == "第 2 次模拟回答"

    assert len(captured_calls) == 2

    second_llm_messages = captured_calls[1]

    assert [item["role"] for item in second_llm_messages] == [
        "system",
        "user",
        "assistant",
        "user",
    ]

    history_response = client.get(
        f"/conversations/{conversation_id}/messages",
        params={
            "page": 1,
            "page_size": 20,
        },
    )

    assert history_response.status_code == 200

    history = history_response.json()

    assert history["total"] == 4

    assert [item["role"] for item in history["items"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_stream_chat_persists_complete_answer(
    client: TestClient,
    monkeypatch,
) -> None:
    conversation_id = create_conversation(client)

    def fake_stream(
        messages: list[dict[str, str]],
    ) -> Generator[str, None, None]:
        yield "这是"
        yield "一条"
        yield "流式回答"

    monkeypatch.setattr(
        llm_service,
        "chat_with_messages_stream",
        fake_stream,
    )

    with client.stream(
        "POST",
        "/chat/stream",
        json={
            "conversation_id": conversation_id,
            "message": "请流式回答。",
        },
    ) as response:
        response_body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: message" in response_body
    assert "event: done" in response_body

    history_response = client.get(
        f"/conversations/{conversation_id}/messages",
        params={
            "page": 1,
            "page_size": 20,
        },
    )

    history = history_response.json()

    assert history["total"] == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][1]["role"] == "assistant"
    assert history["items"][1]["content"] == "这是一条流式回答"


def test_archived_conversation_rejects_chat(
    client: TestClient,
    monkeypatch,
) -> None:
    conversation_id = create_conversation(client)

    update_response = client.patch(
        f"/conversations/{conversation_id}",
        json={
            "status": "archived",
        },
    )

    assert update_response.status_code == 200

    response = client.post(
        "/chat",
        json={
            "conversation_id": conversation_id,
            "message": "归档后继续聊天。",
        },
    )

    assert response.status_code == 409
    assert response.json()["error_code"] == "CONVERSATION_ARCHIVED"

    history_response = client.get(
        f"/conversations/{conversation_id}/messages",
        params={
            "page": 1,
            "page_size": 20,
        },
    )

    assert history_response.json()["total"] == 0


def test_missing_conversation_returns_404(
    client: TestClient,
) -> None:
    response = client.post(
        "/chat",
        json={
            "conversation_id": ("00000000-0000-0000-0000-000000000000"),
            "message": "不存在的会话。",
        },
    )

    assert response.status_code == 404
    assert response.json()["error_code"] == "CONVERSATION_NOT_FOUND"


def assert_only_user_message(
    client: TestClient,
    conversation_id: str,
    question: str,
) -> None:
    response = client.get(f"/conversations/{conversation_id}/messages")
    assert response.status_code == 200

    history = response.json()
    assert history["total"] == 1
    assert [(item["role"], item["content"]) for item in history["items"]] == [
        ("user", question)
    ]


def test_non_stream_failure_keeps_user_message(client: TestClient, monkeypatch) -> None:
    conversation_id = create_conversation(client)
    question = "普通 Chat 失败测试"

    def fail_chat(messages: list[dict[str, str]]) -> str:
        raise BizException(
            message="模型服务网络连接失败，请检查网络或稍后重试",
            code=502,
            error_code="LLM_CONNECTION_FAILED",
        )

    monkeypatch.setattr(llm_service, "chat_with_messages", fail_chat)

    response = client.post(
        "/chat",
        json={"conversation_id": conversation_id, "message": question},
    )

    assert response.status_code == 502
    assert response.json()["error_code"] == "LLM_CONNECTION_FAILED"
    assert_only_user_message(client, conversation_id, question)


def test_stream_interruption_keeps_user_message(
    client: TestClient, monkeypatch
) -> None:
    conversation_id = create_conversation(client)
    question = "SSE 中断测试"

    def interrupted_stream(
        messages: list[dict[str, str]],
    ) -> Generator[str, None, None]:
        yield "还没说完"
        raise BizException(
            message="模型流式输出中断，请稍后重试",
            code=502,
            error_code="LLM_STREAM_INTERRUPTED",
        )

    monkeypatch.setattr(llm_service, "chat_with_messages_stream", interrupted_stream)

    response = client.post(
        "/chat/stream",
        json={"conversation_id": conversation_id, "message": question},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "还没说完" in response.text

    event_lines = [
        line for line in response.text.splitlines() if line.startswith("event: ")
    ]
    assert event_lines == ["event: message", "event: error"]
    assert "LLM_STREAM_INTERRUPTED" in response.text
    assert_only_user_message(client, conversation_id, question)


def test_stream_empty_response_keeps_user_message(
    client: TestClient, monkeypatch
) -> None:
    conversation_id = create_conversation(client)
    question = "SSE 空回复测试"

    monkeypatch.setattr(
        llm_service, "chat_with_messages_stream", lambda messages: iter(())
    )

    response = client.post(
        "/chat/stream",
        json={"conversation_id": conversation_id, "message": question},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    event_lines = [
        line for line in response.text.splitlines() if line.startswith("event: ")
    ]
    assert event_lines == ["event: error"]
    assert "LLM_EMPTY_RESPONSE" in response.text
    assert_only_user_message(client, conversation_id, question)
