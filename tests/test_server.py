from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from bottom_line.config import Settings
from bottom_line.llm import ScriptedLLM, call, say
from bottom_line.server import create_app
from bottom_line.store import Store


def client_for(turns=(), **overrides):
    settings = Settings(public_host="example.test", **overrides)
    return TestClient(create_app(settings, ScriptedLLM(list(turns)), Store(":memory:", "salt"))), settings


def token_from(twiml: str) -> str:
    return ET.fromstring(twiml).find("./Connect/ConversationRelay/Parameter").get("value")


def test_twiml_points_conversation_relay_at_the_websocket():
    client, _ = client_for()
    response = client.post("/twiml")
    relay = ET.fromstring(response.text).find("./Connect/ConversationRelay")

    assert response.headers["content-type"].startswith("text/xml")
    assert relay.get("url") == "wss://example.test/ws"
    assert relay.get("welcomeGreeting").startswith("This is Bottom Line")
    assert relay.find("Parameter").get("name") == "token"


def test_twiml_rejects_unsigned_requests_when_an_auth_token_is_set():
    client, settings = client_for(twilio_auth_token="secret")
    form = {"CallSid": "CA123", "From": "+15550001"}
    assert client.post("/twiml", data=form).status_code == 403

    signature = RequestValidator("secret").compute_signature("https://example.test/twiml", form)
    signed = client.post("/twiml", data=form, headers={"X-Twilio-Signature": signature})
    assert signed.status_code == 200


def test_a_call_runs_from_setup_to_the_counterparts_first_line():
    client, _ = client_for([
        say("Putting you through.", call("start_round", subject="salary", counterpart="hiring manager",
                                        unit="thousand dollars a year", current_offer=120, target=150)),
        say("Maya here. One twenty is fair."),
    ])
    token = token_from(client.post("/twiml").text)

    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "setup", "callSid": "CA1", "from": "+15550001", "customParameters": {"token": token}})
        ws.send_json({"type": "prompt", "voicePrompt": "quick round", "lang": "en-US", "last": True})
        received, finished = [], 0
        while finished < 2:
            message = ws.receive_json()
            received.append(message)
            finished += message["type"] == "text" and message["last"]

    kinds = [m["type"] for m in received]
    assert "config" in kinds
    speech = "".join(m["token"] for m in received if m["type"] == "text")
    assert "Putting you through." in speech and "Maya here." in speech


def test_websocket_refuses_a_missing_or_reused_token():
    client, _ = client_for()
    token = token_from(client.post("/twiml").text)

    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "setup", "callSid": "CA1", "from": "+1", "customParameters": {"token": token}})

    for bad in ("", token):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type": "setup", "callSid": "CA2", "from": "+1", "customParameters": {"token": bad}})
                ws.receive_json()
