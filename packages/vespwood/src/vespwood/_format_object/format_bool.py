from .format_object import FormatObject

class FormatBool(int, FormatObject):    
    @property
    def normalized(self) -> bool:
        return bool(self)

    @property
    def json(self) -> bool:
        return bool(self)