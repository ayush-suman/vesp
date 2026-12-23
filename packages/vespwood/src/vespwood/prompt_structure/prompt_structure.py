from __future__ import annotations
import copy
import uuid

from typing import Any, overload, TypeAlias

from vespwood.errors import MissingStructureError
from vespwood.matchables.mstring import MString

from .prompt_unit import PromptUnit, block_to_dict
from vespwood._format_object import FormatInt, FormatList, FormatKeys
from vespwood_generator import Message

from vespwood._utils import format_map, get_arg, parse_bool
from vespwood.types import (
    Params,
    SchemasList, 
    ToolsList, 
    HooksList, 
    ValidatorsList
)
from vespwood.matchables import Matchable, Expression, Logic


PromptStructureDataUnit: TypeAlias = dict[str, Any]
PromptStructureData: TypeAlias = list[PromptStructureDataUnit]

class PromptStructure:
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        prompt_list: list[PromptUnit | PromptStructure | str],
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None
        
    ): ...
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        iterator: str, 
        prompt_list: list[PromptUnit | PromptStructure | str],
        initial: list[PromptUnit | PromptStructure | str] | None = None,
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        iter_key: str | None = None,
        index_key: str | None = None,
        params: Params | None = None
    ): ...
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        while_key: str,
        prompt_list: list[PromptUnit | PromptStructure | str],
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        initial: list[PromptUnit | PromptStructure | str] | None = None,
        match: str | int | bool | dict | Logic | Expression | None = None,
        index_key: str | None = None,
        params: Params | None = None
    ): ...
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        if_key: str,
        prompt_list: list[PromptUnit | PromptStructure | str],
        else_list: list[PromptUnit | PromptStructure | str],
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        match: str | int | bool | dict | Logic | Expression | None = None,
        params: Params | None = None
    ): ...
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        cases: list[PromptStructure | str],
        prompt_list: list[PromptUnit | PromptStructure | str],
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        switch: str | None = None, 
        params: Params | None = None
    ): ...
    @overload
    def __init__(
        self,
        id: uuid.UUID,
        *,
        match: str | int | bool | dict | Logic | Expression | None,
        prompt_list: list[PromptUnit | PromptStructure | str],
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        params: Params | None = None
    ): ...
    def __init__(
        self,
        id: uuid.UUID,
        *,
        prompt_list: list[PromptUnit | PromptStructure | str],
        iterator: str | None = None,
        while_key: str | None = None,
        if_key: str | None = None,
        cases: list[PromptStructure | str] | None = None,
        match: str | int | bool | dict | Logic | Expression | None = None,
        else_list: list[PromptUnit | PromptStructure | str] | None = None,
        initial: list[PromptUnit | PromptStructure | str] | None = None,
        iter_key: str | None = None,
        index_key: str | None = None,
        switch: str | None = None,
        name: str,
        description: str | None = None,
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        structures: list[str] | None = None,
        params: Params | None = None
        
    ):
        self._prompt_list = prompt_list
        self._id = id
        self._name = name
        self._description = description

        self._schemas = schemas
        self._tools = tools
        self._hooks = hooks
        self._validators = validators
        self._structures = structures

        self._iterator = iterator
        self._iter_key = iter_key
        self._index_key = index_key
        
        self._while = while_key

        self._initial = initial
        
        self._if = if_key
        self._else = else_list

        if isinstance(match, str):
            match = Logic.try_parse(match)
            if match is None:
                match = Expression.try_parse(match)
                if match is None:
                    match = MString(match)
        self._match: int | bool | Logic | Expression | MString | None = match
        
        self._switch = switch
        self._cases = cases
        self._params = params


    def match(self, value: Any, format_keys: FormatKeys) -> bool:
        if self._match is None:
            return bool(value)
        if isinstance(self._match, Matchable):
            mapping = format_keys.get_params(self._params) if self._params else {}
            formatted_match = self._match.format_map(mapping)
            return formatted_match.match(value)    
        if isinstance(self._match, bool):
            try:
                value = parse_bool(value)
            except:
                raise ValueError("Match constraint is boolean but value is not parseable to boolean")
            return value == self._match
        if isinstance(self._match, int):
            try:
                value = int(value)
            except:
                raise ValueError("Match constraint is integer but value is not pareable to integer")
            return value == self._match
    

    @staticmethod
    def to_prompt_list(id: uuid.UUID, data: PromptStructureData) -> list[PromptUnit | PromptStructure]:
        prompt_list = []
        for idx, prompt in enumerate(data):
            id = uuid.uuid5(id, str(idx))
            if any(key in prompt for key in ("iterator", "in", "when", "switch", "if", "while", "structure")):
                prompt_list.append(PromptStructure.load_from_dict(id, prompt))
            else:
                prompt_list.append(PromptUnit.load_from_dict(id, prompt))
        return prompt_list
    

    @staticmethod
    def _load_iterator(id: uuid.UUID, data: PromptStructureDataUnit) -> PromptStructure:
        name = data.get("name", id.hex)
        description = data.get("description")
        structures = data.get("structures")
        schemas = data.get("schemas")
        tools = data.get("tools")
        iterator = data.get("iterator") or data.get("in")
        iter_key: str = data.get("for") or data.get("iter_key", "it")
        index_key: str = data.get("index_key", "index")

        initial = data.get("initial")
        if initial and not isinstance(initial, list): initial = [initial]

        structure = data["structure"]
        if not isinstance(structure, list): structure = [structure]

        params = data.get("params")

        return PromptStructure(
            id,
            iterator=iterator, 
            prompt_list=PromptStructure.to_prompt_list(id, structure), 
            initial=PromptStructure.to_prompt_list(uuid.uuid5(id, "initial"), initial) if initial else None,
            name=name, 
            description=description, 
            structures=structures,
            schemas=schemas, 
            tools=tools,
            iter_key=iter_key, 
            index_key=index_key,
            params=params
        )


    @staticmethod
    def _load_case(id: uuid.UUID, data: PromptStructureDataUnit) -> PromptStructure:
        name = data.get("name", id.hex)
        description = data.get("description")
        structures = data.get("structures")
        schemas = data.get("schemas")
        tools = data.get("tools")
        matchkey = data.get("match") or data.get("case")

        structure = data["structure"]
        if not isinstance(structure, list): structure = [structure]

        params = data.get("params")

        return PromptStructure(
            id,
            match=matchkey,
            prompt_list=PromptStructure.to_prompt_list(id, structure),
            name=name,
            description=description,
            structures=structures,
            schemas=schemas,
            tools=tools,
            params=params
        )
        

    @staticmethod
    def _load_switch(id: uuid.UUID, data: PromptStructureDataUnit) -> PromptStructure:
        name = data.get("name", id.hex)
        description = data.get("description")
        structures = data.get("structures")
        schemas = data.get("schemas")
        tools = data.get("tools")
        switch = data.get("switch") or data.get("when")
        params = data.get("params")
        cases = data["cases"]

        default = data.get("default", [])
        if not isinstance(default, list): default = [default]

        return PromptStructure(
            id,
            switch=switch, 
            prompt_list=PromptStructure.to_prompt_list(id, default), 
            cases=list(map(lambda case: PromptStructure._load_case(uuid.uuid5(id, "cases"), case), cases)), 
            name=name, 
            description=description, 
            structures=structures,
            schemas=schemas, 
            tools=tools,
            params=params
        )
        

    @staticmethod
    def _load_if(id: uuid.UUID, data: PromptStructureDataUnit) -> PromptStructure:
        name = data.get("name", id.hex)
        description = data.get("description")
        structures = data.get("structures")
        schemas = data.get("schemas")
        tools = data.get("tools")
        ifkey = data["if"]
        matchkey = data.get("match")

        else_list = data.get("else", [])
        if not isinstance(else_list, list): else_list = [else_list]

        then = data.get("then") or data.get("structure")
        if not isinstance(then, list): then = [then]

        params = data.get("params")

        return PromptStructure(
            id,
            if_key=ifkey, 
            prompt_list=PromptStructure.to_prompt_list(id, then),
            else_list=PromptStructure.to_prompt_list(uuid.uuid5(id, "else"), else_list), 
            match=matchkey,
            name=name,
            description=description,
            structures=structures,
            schemas=schemas,
            tools=tools,
            params=params,
        )


    @staticmethod
    def _load_while(id: uuid.UUID, data: PromptStructureDataUnit) -> PromptStructure:
        name = data.get("name", id.hex)
        description = data.get("description")
        structures = data.get("structures")
        schemas = data.get("schemas")
        tools = data.get("tools")
        whilekey = data["while"]
        matchkey = data.get("match")
        index_key: str = data.get("index_key", "index")

        initial = data.get("initial")
        if initial and not isinstance(initial, list): initial = [initial]

        structure = data.get("then") or data["structure"]
        if not isinstance(structure, list): structure = [structure]

        params = data.get("params")

        return PromptStructure(
            id,
            while_key=whilekey,
            prompt_list=PromptStructure.to_prompt_list(id, structure),
            initial=PromptStructure.to_prompt_list(uuid.uuid5(id, "initial"), initial) if initial is not None else None,
            index_key=index_key,
            match=matchkey,
            name=name,
            description=description,
            structures=structures,
            schemas=schemas,
            tools=tools,
            params=params,
        )

    @staticmethod
    def load_from_list(
        id: uuid.UUID, 
        unit: PromptStructureData,
        *,
        name: str, 
        description: str | None = None, 
        schemas: SchemasList | None = None,
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None, 
        structures: list[str] | None = None
    ) -> PromptStructure:
        return PromptStructure(
            id, 
            prompt_list=PromptStructure.to_prompt_list(id, unit), 
            name=name, 
            description=description,
            schemas=schemas,
            tools=tools,
            hooks=hooks,
            validators=validators,
            structures=structures
        )

    @staticmethod
    def load_from_dict(id: uuid.UUID, unit: PromptStructureDataUnit) -> PromptStructure:
        if unit.get("iterator") or unit.get("in"):
            return PromptStructure._load_iterator(id, unit)
        elif unit.get("when") or unit.get("switch"):
            return PromptStructure._load_switch(id, unit)
        elif unit.get("if"):
            return PromptStructure._load_if(id, unit)
        elif unit.get("while"):
            return PromptStructure._load_while(id, unit)
        else:
            if not "structure" in unit:
                raise SyntaxError("No valid schema found in the dict to load PromptStructure. It should have either iterator, switch, if, while or structure key defined")
            return PromptStructure.load_from_list(
                id,
                unit["structure"],
                name=unit.get("name", id.hex), 
                description=unit.get("description"),
                schemas=unit.get("schemas"),
                tools=unit.get("tools"),
                hooks=unit.get("hooks"),
                validators=unit.get("validators"),
                structures=unit.get("structures")
            )


    @staticmethod
    def load_from_file(id: uuid.UUID, file_name: str) -> PromptStructure:
        with open(file_name, "r") as file:
            structure = None
            # Load from JSON file
            if file_name.endswith(".json"):
                import json
                structure = json.load(file)
            # Load from YAML file
            elif file_name.endswith(".yaml"):
                try:
                    import yaml # type: ignore
                except:
                    raise ImportError("To load from prompt structure from a yaml file, you need to install the optional dependency yaml. Try running 'pip install vespwood[yaml]'") from None
                structure = yaml.safe_load(file)

            if isinstance(structure, dict): 
                if "name" not in structure:
                    structure["name"] = file_name.split("/")[-1].split(".")[0]
                return PromptStructure.load_from_dict(id, structure)
            elif isinstance(structure, list):
                return PromptStructure(
                    id, 
                    prompt_list=PromptStructure.to_prompt_list(id, structure),
                    name=file_name.split("/")[-1].split(".")[0]
                )

    @property
    def id(self) -> str:
        return self._id.hex


    @property
    def name(self) -> str:
        return self._name

    
    @property
    def description(self) -> str | None:
        return self._description
    
    
    @property
    def schemas(self) -> SchemasList | None:
        return self._schemas


    @property
    def prompt_list(self) -> list[PromptUnit | PromptStructure]:
        return self._prompt_list
    
    @property
    def tools(self) -> ToolsList | None:
        return self._tools
    
    
    @property
    def hooks(self) -> HooksList | None:
        return self._hooks
    

    @property
    def validators(self) -> ValidatorsList | None:
        return self._validators

    @property
    def structures(self) -> list[str] | None:
        return self._structures
    

    @property
    def params(self) -> Params | None:
        return self._params

    
    @property
    def iterator(self):
        return self._iterator


    @property
    def iter_key(self):
        return self._iter_key


    @property
    def index_key(self):
        return self._index_key


    @property
    def initial(self):
        return self._initial


    @property
    def while_key(self):
        return self._while


    @property
    def if_key(self):
        return self._if


    @property
    def match_key(self):
        return self._match


    @property
    def switch(self):
        return self._switch


    @property
    def cases(self):
        return self._cases

    @property
    def else_list(self):
        return self._else


    @property
    def is_iterator(self) -> bool:
        return self._iterator is not None
    

    @property
    def is_while(self) -> bool:
        return self._while is not None
    

    @property
    def has_initial(self) -> bool:
        return self._initial is not None
    

    @property
    def is_switch(self) -> bool: 
        return self._switch is not None
    

    @property
    def is_if(self) -> bool:
        return self._if is not None


    def copy(self) -> PromptStructure:
        new_initial = self._initial.copy() if self.has_initial else None
        new_else = self._else.copy() if self._else else None
        new_case = [] if self.is_switch else None
        new_params = self._params.copy() if self._params else None

        if self.is_switch:
            for prompt_structure in self._cases:
                new_case.append(prompt_structure.copy())
        
        return PromptStructure(
            self._id,
            prompt_list=[p.copy() for p in self._prompt_list],
            name=self._name,
            description=self._description,
            schemas=self._schemas.copy() if self._schemas else None,
            tools=self._tools.copy() if self._tools else None,
            hooks=self._hooks.copy() if self._hooks else None,
            validators=self._validators.copy() if self._validators else None,
            iterator=copy.copy(self._iterator),
            iter_key=copy.copy(self._iter_key), 
            index_key=copy.copy(self._index_key),
            initial=new_initial,
            while_key=copy.copy(self._while),
            if_key=copy.copy(self._if),
            match=copy.copy(self._match),
            else_list=new_else,
            switch=copy.copy(self._switch), 
            cases=new_case,
            params=new_params
        )
    
    
    def __copy__(self):
        return self.copy()
    
    
    def indexed(self, idx: int) -> "PromptStructure":
        new_self = self.copy()
        new_self.prompt_list.clear()
        new_self._id = uuid.uuid5(self._id, str(idx))
        for prompt in self.prompt_list:
            new_self.prompt_list.append(prompt.indexed(idx))
        if new_self.else_list: 
            new_self.else_list.clear()
            for prompt in self.else_list:
                new_self.else_list.append(prompt.indexed(idx))
        if new_self.cases: 
            new_self.cases.clear()
            for prompt in self.cases:
                new_self.cases.append(prompt.indexed(idx))
        if new_self.initial: 
            new_self.initial.clear()
            for prompt in self.initial:
                new_self.initial.append(prompt.indexed(idx))
        return new_self


    
    def hydrate(
            self, 
            format_keys: FormatKeys, 
            *,
            structures: list[PromptStructure] = [],
            extras: dict[str, Any] = {}
    ) -> tuple[list[Message], PromptUnit | None]:
        prompt_structure = self.copy()

        _structures = {s.name: s for s in structures}

        if prompt_structure not in structures:
            _structures[prompt_structure.name] = prompt_structure

        def indexed(prompt_list: list[PromptUnit | PromptStructure], idx: int) -> list[PromptUnit | PromptStructure]:
            new_prompt_list = []
            for prompt in prompt_list:
                new_prompt_list.append(prompt.indexed(idx))
            return new_prompt_list

        def hydrate(prompt_list: list[PromptUnit | PromptStructure]) -> tuple[list[Message], PromptUnit | None]:
            msgs: list[Message] = []
            for prompt in prompt_list:
                if isinstance(prompt, str):
                    prompt = _structures[prompt]
                    if prompt is None:
                        raise MissingStructureError(prompt)
                if isinstance(prompt, PromptStructure):
                    prompts, awaited_prompt = prompt.hydrate(format_keys, structures=structures, extras=extras)
                    msgs.extend(prompts)
                    if awaited_prompt: return msgs, awaited_prompt
                elif isinstance(prompt, PromptUnit):
                    prompt = prompt.hydrate(format_keys)
                    if "content_" + prompt.id in extras:
                        prompt.add_from_dict(extras["content_" + prompt.id])
                    if prompt.is_awaited:
                        return msgs, prompt
                    msgs.append(prompt.as_message())

            return msgs, None

        # Iterator
        if prompt_structure.is_iterator:
            if prompt_structure._params:
                mapping = format_keys.get_params(prompt_structure._params)
                prompt_structure._iterator = format_map(prompt_structure._iterator, mapping)
           
            iterator: FormatList = get_arg(format_keys, prompt_structure._iterator)

            index = 0
            prompt_list = prompt_structure.initial if prompt_structure.has_initial else prompt_structure.prompt_list
            prompt_list = indexed(prompt_list, index)

            messages: list[Message] = []

            for value in iterator:
                extra_keys = { prompt_structure.iter_key : value, prompt_structure.index_key: FormatInt(index) }
                format_keys.update(extra_keys)
                prompts, awaited_prompt = hydrate(prompt_list)
                messages.extend(prompts)

                if awaited_prompt: return messages, awaited_prompt

                index += 1
                prompt_list = indexed(prompt_structure.prompt_list, index)

            return messages, None

        # Switch
        elif prompt_structure.is_switch:
            if prompt_structure._params:
                mapping = format_keys.get_params(prompt_structure._params)
                prompt_structure._switch = format_map(prompt_structure._switch, mapping)
            case_data = get_arg(format_keys, prompt_structure._switch)
            for case in prompt_structure._cases:
                if case.match(case_data, format_keys):
                    return hydrate(case.prompt_list)
            if prompt_structure.prompt_list:
                return hydrate(prompt_structure.prompt_list)
            return [], None


        # If
        elif prompt_structure.is_if:
            if prompt_structure._params:
                mapping = format_keys.get_params(prompt_structure._params)
                prompt_structure._if = format_map(prompt_structure._if, mapping)
            case_data = get_arg(format_keys, prompt_structure._if)
            if prompt_structure.match(case_data, format_keys):
                return hydrate(prompt_structure.prompt_list)
            if prompt_structure.else_list:
                return hydrate(prompt_structure.else_list)
            return [], None

        # While
        elif prompt_structure.is_while:
            if prompt_structure._params:
                mapping = format_keys.get_params(prompt_structure._params)
                prompt_structure._while = format_map(prompt_structure._while, mapping)
            case_data = get_arg(format_keys, prompt_structure._while)

            index = 0
            prompt_list = prompt_structure.initial if prompt_structure.has_initial else prompt_structure.prompt_list
            prompt_list = indexed(prompt_list, index)

            while_snapshots_key = "while_" + prompt_structure.id

            if while_snapshots_key not in extras:
                extras[while_snapshots_key] = {}

            while_snapshots: dict[int, Any] = extras.get(while_snapshots_key)

            messages: list[Message] = []

            while prompt_structure.match(while_snapshots.get(index) if index in while_snapshots else case_data, format_keys):
                extra_keys = { prompt_structure.index_key: FormatInt(index) }
                format_keys.update(extra_keys)
                prompts, awaited_prompt = hydrate(prompt_list)
                messages.extend(prompts)

                if index not in while_snapshots:
                    while_snapshots[index] = case_data

                if awaited_prompt: return messages, awaited_prompt
                index += 1
                prompt_list = indexed(prompt_structure.prompt_list, index)

            if index not in while_snapshots:
                while_snapshots[index] = case_data
                
            return messages, None

        # Normal
        return hydrate(prompt_structure.prompt_list)
    

    @property
    def json(self) -> dict:
        data = {}
        for key in ("iterator", "in", "when", "switch", "if", "while", "structure"):
            if hasattr(self, key) and getattr(self, key) is not None:
                data[key] = getattr(self, key)
        if self.is_iterator: data["structure"] = list(map(lambda p: p.json, self))
        elif self.is_switch: data["default"] = list(map(lambda p: p.json, self)) 
        elif self.is_while: data["structure"] = list(map(lambda p: p.json, self))
        elif self.is_if:
            data["then"] = list(map(lambda p: p.json, self._then))
            data["else"] = list(map(lambda p: p.json, self))
        else: data["structure"] = list(map(lambda p: p.json, self))
        return data


    def __repr__(self) -> str:
        data = self.json
        import json
        return json.dumps(data, indent=2)
        
        
    def __str__(self) -> str:
        data = self.json
        import json
        return json.dumps(data, indent=2)