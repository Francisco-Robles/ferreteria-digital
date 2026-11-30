"""Acceso desde otros dispositivos de la red (el celular) con un PIN.

- Desde esta misma PC (127.0.0.1) se entra directo, como siempre.
- Desde otra IP hay que poner el PIN una vez; después queda recordado en ese
  celular con una cookie firmada (dura 400 días, el máximo que respeta Chrome).
- Si todavía no hay PIN, el acceso desde la red está BLOQUEADO.
- El PIN (4 a 6 dígitos) se guarda hasheado en la tabla `ajustes` y solo se
  cambia desde la PC. Cambiarlo invalida los celulares que ya habían entrado.
- 5 PIN equivocados seguidos desde una IP la frenan 1 minuto.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from . import models
from .database import SessionLocal
from .services import qr, red

COOKIE = "ferreteria_acceso"
DURACION = 400 * 24 * 3600
ITERACIONES = 200_000
MAX_FALLOS, ESPERA = 5, 60

# Lo que se puede pedir desde la red SIN haber puesto el PIN
LIBRES = {"/pin.html", "/api/acceso/estado", "/api/acceso/entrar", "/manifest.json",
          "/icono-192.png", "/icono-512.png", "/favicon.png", "/favicon.ico", "/api/health"}

MSG_SIN_PIN = ("El acceso desde otros dispositivos está bloqueado hasta que se configure un PIN "
               "en la PC (menú «📱 Usar en el celular»).")
MSG_PEDIR_PIN = "Ingresá el PIN para usar la ferretería desde este dispositivo."

_lock = threading.Lock()
_cache: dict = {}            # pin_hash y clave de firma (se leen de la base una vez)
_fallos: dict[str, list] = {}  # ip -> [cantidad, bloqueado_hasta]


# ------------------------------------------------------------------ helpers
def ip_de(request: Request) -> str:
    return request.client.host if request.client else ""


def es_local(request: Request) -> bool:
    ip = ip_de(request)
    return ip == "::1" or ip == "localhost" or ip.startswith("127.") or ip.startswith("::ffff:127.")


def _leer(clave: str) -> str | None:
    with SessionLocal() as db:
        a = db.get(models.Ajuste, clave)
        return a.valor if a else None


def _guardar(clave: str, valor: str | None) -> None:
    with SessionLocal() as db:
        a = db.get(models.Ajuste, clave)
        if valor is None:
            if a is not None:
                db.delete(a)
        elif a is None:
            db.add(models.Ajuste(clave=clave, valor=valor))
        else:
            a.valor = valor
        db.commit()


def _config() -> dict:
    with _lock:
        if not _cache:
            clave = _leer("clave_firma")
            if not clave:
                clave = secrets.token_hex(32)
                _guardar("clave_firma", clave)
            _cache.update(clave_firma=clave, pin_hash=_leer("pin_hash"))
        return _cache


def olvidar_cache() -> None:
    """Para tests o si se cambió la base por fuera."""
    with _lock:
        _cache.clear()
        _fallos.clear()


def _hash_pin(pin: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), ITERACIONES).hex()
    return f"pbkdf2_sha256${ITERACIONES}${sal}${h}"


def _pin_correcto(pin: str, guardado: str) -> bool:
    try:
        _, iteraciones, sal, h = guardado.split("$")
        calculado = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), int(iteraciones)).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculado, h)


def _token(cfg: dict) -> str:
    # depende del PIN actual: si se cambia el PIN, las cookies viejas dejan de valer
    return hmac.new(bytes.fromhex(cfg["clave_firma"]), f"acceso:{cfg['pin_hash']}".encode(), "sha256").hexdigest()


def pin_configurado() -> bool:
    return bool(_config()["pin_hash"])


def autorizado(request: Request) -> bool:
    if es_local(request):
        return True
    cfg = _config()
    if not cfg["pin_hash"]:
        return False
    cookie = request.cookies.get(COOKIE) or ""
    return hmac.compare_digest(cookie, _token(cfg))


def validar_pin(pin: str) -> str:
    pin = (pin or "").strip()
    if not re.fullmatch(r"\d{4,6}", pin):
        raise HTTPException(400, "El PIN tiene que ser de 4 a 6 números")
    return pin


# ------------------------------------------------------------------ middleware
class AccesoMiddleware:
    """Protege todo (la API y las pantallas) para las conexiones que no son de esta PC."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        path = request.url.path
        # las imágenes de la marca (logo, fondo) se ven también en la pantalla del PIN
        if path in LIBRES or path.startswith("/marca/") or autorizado(request):
            return await self.app(scope, receive, send)
        if path.startswith("/api/"):
            msg = MSG_PEDIR_PIN if pin_configurado() else MSG_SIN_PIN
            respuesta: Response = JSONResponse({"detail": msg, "pin": True}, status_code=401)
        else:
            respuesta = RedirectResponse("/pin.html", status_code=303)
        await respuesta(scope, receive, send)


# ------------------------------------------------------------------ API
router = APIRouter(prefix="/api/acceso", tags=["acceso"])


class PinIn(BaseModel):
    pin: str


@router.get("/estado")
def estado(request: Request):
    return {"local": es_local(request), "pin_configurado": pin_configurado(), "autorizado": autorizado(request)}


@router.post("/entrar")
def entrar(data: PinIn, request: Request):
    ip = ip_de(request)
    ahora = time.time()
    cant, hasta = _fallos.get(ip, [0, 0])
    if hasta > ahora:
        raise HTTPException(429, f"Demasiados intentos. Esperá {int(hasta - ahora) + 1} segundos y probá de nuevo.")
    cfg = _config()
    if not cfg["pin_hash"]:
        raise HTTPException(403, MSG_SIN_PIN)
    if not _pin_correcto((data.pin or "").strip(), cfg["pin_hash"]):
        cant += 1
        _fallos[ip] = [0, ahora + ESPERA] if cant >= MAX_FALLOS else [cant, 0]
        raise HTTPException(401, "PIN incorrecto")
    _fallos.pop(ip, None)
    resp = JSONResponse({"ok": True})
    resp.set_cookie(COOKIE, _token(cfg), max_age=DURACION, httponly=True, samesite="lax", path="/")
    return resp


def _solo_local(request: Request) -> None:
    if not es_local(request):
        raise HTTPException(403, "El PIN se configura solo desde la PC donde corre el programa")


def configurar_pin(pin: str) -> None:
    """Guarda un PIN nuevo (también lo usa `python run.py --pin`)."""
    pin = validar_pin(pin)
    _guardar("pin_hash", _hash_pin(pin))
    olvidar_cache()


@router.post("/pin")
def guardar_pin(data: PinIn, request: Request):
    _solo_local(request)
    configurar_pin(data.pin)
    return {"ok": True, "pin_configurado": True}


@router.delete("/pin")
def quitar_pin(request: Request):
    """Sin PIN, el acceso desde la red queda bloqueado (y se olvidan los celulares)."""
    _solo_local(request)
    _guardar("pin_hash", None)
    olvidar_cache()
    return {"ok": True, "pin_configurado": False}


@router.get("/celular")
def celular(request: Request):
    """Datos para la pantalla "📱 Usar en el celular": direcciones con su QR."""
    puerto = red.ESTADO.get("puerto") or request.url.port or 80
    dirs = red.direcciones(puerto)
    for d in dirs:
        d["qr_svg"] = qr.svg(qr.generar(d["url"]))
    return {
        "direcciones": dirs,
        "puerto": puerto,
        "en_red": red.ESTADO.get("en_red"),   # None = no se sabe (arrancado con uvicorn a mano)
        "pin_configurado": pin_configurado(),
        "local": es_local(request),
    }
