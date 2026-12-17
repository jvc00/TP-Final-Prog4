# Relevo: back

FastAPI + SQLModel + PostgreSQL. El contrato de la API está en el documento "Relevo: modelo de datos y contrato de la API".

## Primera vez

```bash
docker compose up -d                 # PostgreSQL en el puerto 5432
python -m venv .venv
source .venv/bin/activate            # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # en Windows: copy .env.example .env

alembic revision --autogenerate -m "inicial"   # crea la migración (una sola vez)
alembic upgrade head                 # crea las tablas
python seed.py                       # carga datos de prueba
uvicorn app.main:app --reload
```

- API: http://localhost:8000/api/v1 · documentación interactiva: http://localhost:8000/docs
- La migración inicial se sube al repositorio para que los dos tengan las mismas tablas.
- Cuando cambie un modelo: `alembic revision --autogenerate -m "lo que cambió"` y `alembic upgrade head`.

## Usuarios de prueba

Contraseña de todos: `relevo1234`

| Email | Rol |
|---|---|
| admin@relevo.test | Administrador |
| maria.gomez@relevo.test | Jefa de Guardia Central |
| juan.perez@relevo.test | Personal (Médico) |
| lucia.fernandez@relevo.test | Personal (Médico) |
| carlos.diaz@relevo.test | Personal (Enfermería) |
| ana.sosa@relevo.test | Personal (Enfermería) |
| pablo.ruiz@relevo.test | Personal (Enfermería) |

## Pruebas

```bash
pytest
```

Usan una base en memoria, no tocan PostgreSQL.

## Estructura

- `app/models/`: tablas.
- `app/schemas/`: datos de entrada y salida de la API.
- `app/routers/`: endpoints (por ahora, `auth`).
- `app/services/`: lógica sin base de datos (validador, horas), para probarla fácil.
- `app/deps.py`: usuario actual y permisos. En cada endpoint con `servicio_id`, llamar a `exigir_acceso_servicio`.
- `app/errors.py`: formato único de errores. Para un error propio: `raise ApiError(status, "CODIGO", "mensaje", infracciones)`.

## Endpoints disponibles

Todos bajo `/api/v1`. La lista completa y probable está en `/docs`.

| Grupo | Rutas | Quién |
|---|---|---|
| Auth | `POST /auth/login`, `GET /auth/me` | todos |
| Usuarios | `GET, POST /usuarios`, `PATCH /usuarios/{id}` | admin |
| Servicios | `GET, POST /servicios`, `PATCH /servicios/{id}` | admin (cada jefe ve solo los suyos) |
| Puestos | `GET, POST /servicios/{id}/puestos` | jefe del servicio, admin |
| Personal | `GET, POST /servicios/{id}/personal`, `PATCH /personal/{id}` | jefe del servicio, admin |
| Turnos | `GET, POST /servicios/{id}/tipos-turno`, `PATCH /tipos-turno/{id}` | jefe del servicio, admin |

Detalles para tener en cuenta:

- Para agregar personal se indica la persona por `usuario_id` **o** por `email` (uno solo). El jefe no necesita conocer ids.
- Quien tiene rol `personal` necesita un puesto; el `jefe` no.
- En `PATCH /tipos-turno/{id}`, si se envía `cobertura` reemplaza la cobertura completa; si no se envía, se conserva.
- Nada se borra: se usa `activo: false`.

## Validador de reglas

`app/services/validador.py`: función pura `validar(existentes, nuevos, reglas, indisponibilidades, persona=None)`.
Devuelve una lista de `Infraccion` (regla, mensaje, asignacion_conflicto_id). Se usa una vez por persona.

| Regla | Criterio |
|---|---|
| `DESCANSO_MINIMO` | Igual al mínimo es válido; superponerse no |
| `TOPE_MENSUAL` | Cada guardia cuenta entera en el mes en que empieza |
| `MAX_CONSECUTIVAS` | Días seguidos en los que empieza una guardia, aunque cambie el mes |
| `INDISPONIBLE` | Cualquier superposición; responde 409 y no se puede forzar |

- `estado_http(infracciones)` devuelve 409 si hay una indisponibilidad y 422 si solo hay reglas.
- `puede_forzarse(infracciones)` indica si el jefe podría forzar con un motivo.
- `app/services/tiempo.py`: `intervalo_de_turno(fecha, hora_inicio, hora_fin)` calcula inicio y fin de un turno, incluso si cruza la medianoche.
- Quien llama debe pasar también las guardias de los días vecinos del mes anterior y del siguiente.

## Roles mensuales y asignaciones

| Rutas | Uso | Quién |
|---|---|---|
| `GET, POST /servicios/{id}/roles` | Listar y crear el rol de un mes (nace como `borrador`) | jefe, admin |
| `GET /roles/{id}` | Rol con todas sus asignaciones (con nombres y colores) | jefe, admin |
| `POST /roles/{id}/asignaciones` | Asignar una guardia; valida las reglas | jefe, admin |
| `DELETE /asignaciones/{id}` | Quitar una guardia | jefe, admin |
| `GET /roles/{id}/cobertura` | Semáforo por fecha, turno y puesto | jefe, admin |
| `POST /roles/{id}/publicar` | Publicar (exige cobertura completa, o `forzar` con `motivo`) | jefe, admin |
| `POST /roles/{id}/cerrar` | Cerrar un rol publicado: queda inmutable | jefe, admin |
| `GET /mis-guardias?desde&hasta` | Guardias propias de roles publicados o cerrados | cualquiera |

Respuestas de error al asignar:

| Código | `codigo` | Cuándo |
|---|---|---|
| 409 | `INDISPONIBLE` | La persona está de licencia o indisponible. No se puede forzar |
| 422 | `REGLAS` | Descanso, tope mensual o consecutivas. Se puede reintentar con `"forzar": true` y un `motivo` |
| 422 | `MOTIVO_OBLIGATORIO` | Se quiso forzar sin motivo |
| 409 | `ROL_CERRADO` | El rol está cerrado |
| 409 | `DUPLICADO` | La persona ya tiene una guardia que empieza en ese momento |

En `REGLAS` e `INDISPONIBLE`, `infracciones` trae `regla`, `mensaje` y `asignacion_conflicto_id`.

- Las fechas con hora se guardan **sin zona horaria**, en hora local de Argentina.
- Forzar una guardia, publicar forzando y modificar un rol ya publicado quedan en la tabla `auditoria`.
- Si cambian los modelos, hay que generar una migración: `python -m alembic revision --autogenerate -m "..."` y `python -m alembic upgrade head`.

## Indisponibilidades, reglas, franja nocturna, feriados y horas

| Rutas | Uso | Quién |
|---|---|---|
| `GET, POST /indisponibilidades`, `DELETE /indisponibilidades/{id}` | Licencias e indisponibilidades | la propia persona, jefe del servicio, admin |
| `GET, PUT /servicios/{id}/reglas` | Descanso mínimo, tope mensual y máximo de consecutivas | ver: jefe y admin · cambiar: admin |
| `GET, PUT /parametros` | Franja nocturna (por defecto 21:00 a 06:00) | ver: cualquiera · cambiar: admin |
| `GET, POST /feriados`, `DELETE /feriados/{id}` | Feriados | ver: cualquiera · cargar y borrar: admin |
| `GET /servicios/{id}/horas?anio&mes` | Horas diurnas, nocturnas y de feriado por persona | jefe, admin |

- `GET /auth/me` ahora incluye `personal_id` en cada servicio: es lo que se manda al declarar una indisponibilidad.
- Las fechas con hora se envían **sin zona horaria**: `2027-01-10T00:00:00`. Con `Z` o con offset da 422.
- Al crear una indisponibilidad no se bloquea si ya hay guardias asignadas: la respuesta trae `guardias_afectadas` con sus ids.
- Horas: cada hora cuenta en una sola categoría (feriado > nocturna > diurna) y cada guardia se atribuye al mes en que empieza. Parámetros opcionales: `personal_id`, `puesto_id`, `solo_publicados`.

## Permutas y candidatos sugeridos

| Rutas | Uso | Quién |
|---|---|---|
| `GET /asignaciones/{id}/intercambiables?validar` | Guardias con las que se podría permutar la propia | el dueño de la guardia, jefe, admin |
| `GET /permutas?estado&servicio_id` | Bandeja de permutas | cada persona las suyas, el jefe las de su servicio, admin todas |
| `POST /permutas` | Proponer: `asignacion_origen_id` (la propia) y `asignacion_destino_id` | el dueño del origen |
| `POST /permutas/{id}/aceptar` | Aceptar la propuesta | la persona a la que se le propuso |
| `POST /permutas/{id}/aprobar` | Aprobar y ejecutar el intercambio | jefe del servicio o admin, nunca un participante |
| `POST /permutas/{id}/rechazar` | Rechazar, con `motivo` opcional | el destinatario (si es propuesta), jefe o admin |
| `POST /permutas/{id}/cancelar` | Cancelar | quien la propuso |
| `GET /roles/{id}/candidatos?fecha&tipo_turno_id&puesto_id&incluir_no_aptos` | Quién puede cubrir esa guardia sin violar reglas, por menos horas en el mes | jefe, admin |

Estados: `propuesta` → `aceptada` → `ejecutada`; también `rechazada` y `cancelada`.

- Condiciones: mismo servicio y puesto, personas distintas, los dos roles **publicados**, las dos guardias en el futuro y que no empiecen a la vez.
- Se vuelve a validar a las **dos** personas al proponer, al aceptar y al aprobar. Errores: 422 `REGLAS`, 409 `INDISPONIBLE`, 409 `CAMBIO_EN_EL_ROL`, 409 `ROL_CERRADO`, 409 `ROL_NO_PUBLICADO`, 409 `GUARDIA_PASADA`, 409 `PERMUTA_EN_CURSO`.
- Cada permuta trae `acciones`: lo que puede hacer quien consulta (`aceptar`, `aprobar`, `rechazar`, `cancelar`). El front puede mostrar solo esos botones.
- Al aprobar, las dos guardias cambian de persona en una sola transacción y su `version` sube en 1. Las acciones sobre una permuta bloquean su fila: dos aprobaciones simultáneas no la ejecutan dos veces.
- Aprobar y rechazar por parte del jefe, queda en la tabla `auditoria`.
- No se permutan guardias de roles borrador ni cerrados. Una guardia con permutas asociadas no se puede quitar.

### Pruebas contra PostgreSQL

Las pruebas usan SQLite en memoria. Para correrlas contra PostgreSQL (incluida la de concurrencia), en `tests/conftest.py` cambiar la línea de `DATABASE_URL` por `os.environ.setdefault("DATABASE_URL", "sqlite://")` y correr, con una base de pruebas vacía:

```bash
DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/relevo_test python -m pytest
```
