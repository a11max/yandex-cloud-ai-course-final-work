from app.rag_service import _final_message_text


def test_final_message_ignores_intermediate_assistant_message():
    response = {
        "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "Сейчас найду нужные данные."}]},
            {"type": "function_call", "name": "get_schedule", "arguments": "{}"},
            {"type": "message", "content": [{"type": "output_text", "text": "Итоговый ответ."}]},
        ],
        "output_text": "Сейчас найду нужные данные.\nИтоговый ответ.",
    }
    assert _final_message_text(response) == "Итоговый ответ."


def test_final_message_supports_object_like_response():
    class Content:
        type = "output_text"
        text = "Ответ из SDK."

    class Item:
        type = "message"
        content = [Content()]

    class Response:
        output = [Item()]
        output_text = "Не используется, когда есть message."

    assert _final_message_text(Response()) == "Ответ из SDK."
