from typing import Any
import uuid

from vespwood_generator import (
    Message
)
from vespwood_generator.blocks.block import Block

from vespwood._format_object import FormatKeys, to_format_object
from .prompt_unit import PromptUnit, block_to_dict
from .prompt_structure import PromptStructure


class MessageList(PromptStructure):
    _structures: list[PromptStructure]
    _format_keys: FormatKeys
    _extras: dict[str, Any]

    @classmethod
    def from_prompt_structure(cls, prompt_structure: PromptStructure, *, args: dict[str, Any] = {}, structures: list[PromptStructure] = [], extras: dict[str, Any] | None = None) -> "MessageList":
        self = cls(
            uuid.UUID(prompt_structure.id),
            prompt_list=prompt_structure.prompt_list,
            name=prompt_structure.name,
            description=prompt_structure.description,
            schemas=prompt_structure.schemas,
            tools=prompt_structure.tools,
            hooks=prompt_structure.hooks,
            validators=prompt_structure.validators,
            iterator=prompt_structure.iterator, 
            iter_key=prompt_structure.iter_key,
            initial=prompt_structure.initial,
            while_key=prompt_structure.while_key,
            if_key=prompt_structure.if_key,
            match=prompt_structure.match_key,
            else_list=prompt_structure.else_list,
            switch=prompt_structure.switch, 
            cases=prompt_structure.cases,
            params=prompt_structure.params
            
        )
        self._format_keys = to_format_object(args)
        self._extras = extras or {}
        self._structures = structures
        return self


    @property
    def args(self) -> dict[str, Any]:
        return self._format_keys.normalized

    @property
    def extras(self) -> dict[str, Any]:
        return self._extras

    @property
    def structures(self) -> list[PromptStructure]:
        return self._structures
    
    def get_messages(self) -> tuple[list[Message], dict[str, Any], PromptUnit | None]:
        msgs, awaited_prompt = self.hydrate(self._format_keys, structures={s.name: s for s in self._structures}, extras=self._extras)
        return msgs, self._format_keys.normalized, awaited_prompt

    def save_content(self, id: str, content: Block | list[Block], *, args: dict[str, Any] = {}):
        content = content if isinstance(content, list) else [content]
        self._format_keys.update({k: to_format_object(v) for k, v in args.items()})
        self._extras.update({ "content_" + id: [block_to_dict(block) for block in content] })

    def add_args(self, args: dict[str, Any]):
        args = to_format_object(args)
        self._format_keys.update(args)

    def __repr__(self):
        msgs, *_ = self.hydrate(self._format_keys, structures=self._structures)
        return str(msgs)
    
    def __str__(self):
        msgs, *_ = self.hydrate(self._format_keys, structures=self._structures)
        return str(msgs)        
