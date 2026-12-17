from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .errors import registrar_errores
from .routers import (
    asignaciones,
    auth,
    candidatos,
    configuracion,
    horas,
    indisponibilidades,
    permutas,
    personal,
    roles,
    servicios,
    turnos,
    usuarios,
)

app = FastAPI(title="Relevo API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
registrar_errores(app)

API = "/api/v1"
for modulo in (
    auth,
    usuarios,
    servicios,
    personal,
    turnos,
    roles,
    asignaciones,
    indisponibilidades,
    configuracion,
    horas,
    permutas,
    candidatos,
):
    app.include_router(modulo.router, prefix=API)


@app.get(f"{API}/salud", tags=["salud"])
def salud():
    return {"estado": "ok"}
