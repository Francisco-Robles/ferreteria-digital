"""Direcciones de esta PC en la red local (para abrir la app desde el celular).

`ESTADO` lo completa run.py al arrancar: en qué puerto quedó el servidor y si
está escuchando en la red (0.0.0.0) o solo en esta PC (127.0.0.1).
"""
from __future__ import annotations

import ipaddress
import socket

ESTADO: dict = {"puerto": None, "en_red": None}


def _ip_principal() -> str | None:
    """IP de la placa de red que sale hacia el router (WiFi o cable).

    Un socket UDP "conectado" no manda nada: solo le pregunta al sistema qué
    interfaz usaría. Así se descartan solas las placas virtuales (VirtualBox,
    Hyper-V, WSL), que no tienen la ruta por defecto. Funciona sin internet
    mientras haya router."""
    for destino in ("8.8.8.8", "192.168.0.1", "10.0.0.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((destino, 80))
                ip = s.getsockname()[0]
            if _sirve(ip):
                return ip
        except OSError:
            continue
    return None


def _sirve(ip: str) -> bool:
    try:
        d = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return d.version == 4 and not (d.is_loopback or d.is_link_local or d.is_unspecified or d.is_multicast)


def ips_locales() -> list[dict]:
    """[{ip, principal}] con la principal primero. Las otras son las demás IPv4 de
    la PC (puede haber placas virtuales: por eso van como "otras posibles")."""
    principal = _ip_principal()
    otras: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if _sirve(ip) and ip != principal and ip not in otras:
                otras.append(ip)
    except OSError:
        pass
    # las privadas (192.168.x, 10.x, 172.16-31.x) primero: son las de una red de casa/negocio
    otras.sort(key=lambda ip: (not ipaddress.ip_address(ip).is_private, ip))
    res = [{"ip": principal, "principal": True}] if principal else []
    res += [{"ip": ip, "principal": not res and i == 0} for i, ip in enumerate(otras)]
    return res


def direcciones(puerto: int) -> list[dict]:
    """[{url, ip, principal}] para el celular."""
    return [{**d, "url": f"http://{d['ip']}:{puerto}"} for d in ips_locales()]
