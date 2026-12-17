from vespwood_generator.blocks import Block
from vespwood_generator.message import Message


class MaxTokenLimitError(Exception):
    def __init__(self, response: Message):
        self.response = response
        super().__init__(response)