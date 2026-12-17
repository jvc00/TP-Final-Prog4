from datetime import datetime


def ahora() -> datetime:
    """Hora local actual. Está aparte para poder fijarla en las pruebas."""
    return datetime.now()
