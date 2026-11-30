from vespwood_generator.blocks.block import Block
from vespwood_generator.message import Message

from .merge_strategy import merge_strategy

@merge_strategy
def replace_with_new(_: list[Block], message: Message) -> Message:
    return message

@replace_with_new.on_update
def update(merged_message: Message, response: Message) -> Message:
    return response