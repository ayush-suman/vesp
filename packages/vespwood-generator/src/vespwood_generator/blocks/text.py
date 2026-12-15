class Text(str):
    def __new__(cls, object, encoding = "utf-8", errors = "strict", *, static: bool = False):
        self = super().__new__(object, encoding, errors)
        self._static = static
        return self
    
    @property
    def static(self) -> bool:
        return self._static