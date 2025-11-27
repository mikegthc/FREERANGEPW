class GenerationFailedError(Exception):
    def __init__(self, message: str = "Could not create document.") -> None:
        self.message = message
        super().__init__(self.message)
