import asyncio

from app.reply_engine import classify, respond
from app.store import Store


def test_classifier_hindi_english_and_scenarios():
    assert classify("Thank you for contacting us! Our team will respond shortly.") == "AUTO_REPLY"
    assert classify("band karo, not interested") == "OPT_OUT"
    assert classify("This is useless spam") == "HOSTILE"
    assert classify("haan kar do") == "COMMIT"
    assert classify("kal baad mein baat karein") == "DEFER"


def test_auto_reply_detection_crosses_conversations():
    store = Store()
    message = "Thank you for contacting us! Our team will respond shortly."
    results = [
        asyncio.run(respond(store, f"conv_{i}", "m1", None, "merchant", message))
        for i in range(1, 4)
    ]
    assert [result["action"] for result in results] == ["send", "wait", "end"]


def test_commit_and_hostile_replies():
    store = Store()
    intent = asyncio.run(respond(
        store, "conv_intent", "m1", None, "merchant", "Ok lets do it. Whats next?"
    ))
    hostile = asyncio.run(respond(
        store, "conv_hostile", "m2", None, "merchant", "This is useless spam."
    ))
    assert intent["action"] == "send"
    assert any(word in intent["body"].lower() for word in ("draft", "proceed", "confirm"))
    assert not any(term in intent["body"].lower()
                   for term in ("would you", "do you", "what if", "how about"))
    assert hostile["action"] in {"send", "end"}
