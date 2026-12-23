from .format_object import FormatObject

class FormatBool(int, FormatObject):    
    @property
    def normalized(self) -> bool:
        return bool(self)

    @property
    def json(self) -> bool:
        return bool(self)

    def __str__(self):
        return "true" if self.normalized else "false"

    def __repr__(self):
        return "true" if self.normalized else "false"