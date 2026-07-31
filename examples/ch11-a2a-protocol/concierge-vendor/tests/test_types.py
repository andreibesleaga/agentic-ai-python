"""Port of the TypeScript `tests/a2a.test.ts` — the A2A schema/shape suite.

TypeScript checks these at compile time (`tsc --noEmit`); Python checks them at
runtime, so the assertions are on the constructed values rather than on the
type checker's silence. Same two cases, same fields.
"""

from __future__ import annotations

from a2a_types import AgentCard, Message, Part


def test_message_structure_conforms_to_a2a_spec() -> None:
    text_part: Part = {"kind": "text", "text": "Hello, Agent!"}
    data_part: Part = {"kind": "data", "data": {"key": "value"}}

    message: Message = {
        "messageId": "msg-123",
        "role": "user",
        "parts": [text_part, data_part],
    }

    assert message["messageId"] == "msg-123"
    assert message["role"] == "user"
    assert len(message["parts"]) == 2
    assert message["parts"][0]["kind"] == "text"
    assert message["parts"][1]["kind"] == "data"


def test_agent_card_structure() -> None:
    card: AgentCard = {
        "name": "Inventory Concierge",
        "description": "Finds inventory",
        "protocolVersion": "1.0",
        "url": "http://localhost/a2a",
        "capabilities": {"streaming": True, "pushNotifications": False},
        "skills": [
            {
                "id": "inventory_check",
                "name": "Inventory Checker",
                "description": "Checks inventory count",
                "tags": ["stock", "warehouse"],
                "inputModes": ["text"],
                "outputModes": ["data"],
            }
        ],
        "additionalInterfaces": [],
    }

    assert card["name"] == "Inventory Concierge"
    assert card["skills"][0]["id"] == "inventory_check"
