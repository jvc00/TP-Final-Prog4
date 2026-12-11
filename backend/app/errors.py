"""Formato único de errores de la API (ver "Convenciones de la API" del documento).

{ "codigo": "...", "mensaje": "...", "infracciones": [ {"regla": "...", "mensaje": "...", ...} ] }
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        codigo: str,
        mensaje: str,
        infracciones: list[dict] | None = None,
    ):
        self.status = status
        self.codigo = codigo
        self.mensaje = mensaje
        self.infracciones = infracciones or []


def _respuesta(status: int, codigo: str, mensaje: str, infracciones: list[dict] | None = None):
    return JSONResponse(
        status_code=status,
        content={"codigo": codigo, "mensaje": mensaje, "infracciones": infracciones or []},
    )


def registrar_errores(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return _respuesta(exc.status, exc.codigo, exc.mensaje, exc.infracciones)

    @app.exception_handler(RequestValidationError)
    async def _datos_invalidos(_: Request, exc: RequestValidationError):
        # Datos mal formados: "regla" lleva el campo con problema.
        detalles = [
            {"regla": ".".join(str(parte) for parte in e["loc"]), "mensaje": e["msg"]}
            for e in exc.errors()
        ]
        return _respuesta(422, "DATOS_INVALIDOS", "Los datos enviados no son válidos", detalles)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        codigos = {404: "NO_EXISTE", 405: "METODO_NO_PERMITIDO"}
        return _respuesta(exc.status_code, codigos.get(exc.status_code, "ERROR"), str(exc.detail))
