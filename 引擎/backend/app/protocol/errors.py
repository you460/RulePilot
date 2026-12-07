class ProtocolError(ValueError):
    """Internal diagnostics only; never inserted into an official output row."""

    def __init__(self, stage, message, *, line=None, path=None):
        self.stage, self.line, self.path = stage, line, path
        super().__init__(f"{stage}" + (f" line {line}" if line else "") +
                         (f" at {path}" if path else "") + f": {message}")
