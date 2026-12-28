"""Motor do Graphic Sync."""

__version__ = "0.15.0"


class GraphicSyncError(Exception):
    """Erro esperado, com código estável e mensagem para o utilizador."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.details = details
        self.code = code
        self.message = message
