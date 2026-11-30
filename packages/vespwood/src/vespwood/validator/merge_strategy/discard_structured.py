from vespwood_generator.blocks.block import Block
from vespwood_generator.message import Message

from .merge_strategy import merge_strategy

@merge_strategy
def discard_structured(_: list[Block], message: Message) -> Message:
    return message

@discard_structured.on_update
def update(merged_message: Message, response: Message) -> Message:
    return response