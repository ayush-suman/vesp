from vespwood_generator.blocks.text import Text
from vespwood_generator.message import Message

from tests._utils.spread import spread

_PRE = "cases/"

cases = [
    *spread(("responses", "last_response_content"),[
        (
            [
                Message("assistant", Text("{\"analysis\": \"abc\", \"change_required\": true}")),
                Message("assistant", Text("{\"analysis\": \"abc\", \"change_required\": true}")),
                Message("assistant", Text("{\"analysis\": \"abc\", \"change_required\": false}"))
            ], [Text("Fail")]
        )
    ]) * { "file_name": _PRE + "test_agent_1.json", "args": { "change_required": True }},
    *spread(("args", "last_response_content"), [
        ({ "index": 1, "given_index": 1 }, [Text("Entered")]),
        ({ "index": 1, "given_index": 2 }, [Text("Skipped")])
    ]
    ) * { "file_name": _PRE + "test_agent_2.json", "responses": []}
]