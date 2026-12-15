from typing import TypeAlias

from vespwood_generator.blocks.text import Text

from .file import File
from .image import Image
from .tool_call import ToolCall
from .thinking import Thinking


Block: TypeAlias = Text | ToolCall | Image | File | Thinking