"""Motor do Graphic Sync."""

__version__ = "0.14.0"


class GraphicSyncError(Exception):
    """Erro esperado, com código estável e mensagem para o utilizador."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
