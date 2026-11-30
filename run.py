"""Lanzador del programa.

    python run.py              Ventana de escritorio (como siempre). Además comparte
                               la app en la red WiFi para usarla desde el celular.
    python run.py --servidor   Solo servidor, sin ventana (para la notebook del
                               negocio: se usa desde el celular). Ver servidor.pyw.
    python run.py --pin 1234   Configura el PIN para entrar desde el celular.
    python run.py --direccion  Muestra la dirección y el QR para el celular.
    python run.py --instalar-inicio / --quitar-inicio
                               Arrancar (o no) el servidor solo al prender la PC.
    python run.py --crear-acceso / --quitar-acceso
                               Acceso directo "Solución Express" (con el logo) en el
                               Escritorio y en el menú Inicio, para abrir con doble clic.

La ventana es una sola: si ya está abierta y se vuelve a abrir, se trae al frente la
que está (o avisa "Solución Express ya está abierto"). Si algo falla al arrancar (por
ejemplo, falta una librería), como con pythonw no hay consola, aparece una ventanita
con el error y queda anotado en errores.log, en la carpeta del programa.

Variables de entorno:
    FERRETERIA_RED=0        no compartir en la red (solo esta PC).
    FERRETERIA_PUERTO=8000  puerto (8000 si no se dice nada).

Los imports pesados (la app, uvicorn, pywebview) están dentro de las funciones a
propósito: al leer el catálogo PDF de Rivera se usan varios procesos, y en
Windows cada proceso nuevo vuelve a importar este archivo. Así no arrancan la
app ni las migraciones en cada uno.
"""
import json
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
PUERTO = int(os.environ.get("FERRETERIA_PUERTO") or 8000)
EN_RED = os.environ.get("FERRETERIA_RED", "1").strip().lower() not in ("0", "no", "false")
ARCHIVO_PID = CARPETA / "servidor.pid"
ARCHIVO_DIRECCION = CARPETA / "DIRECCION.txt"
NOMBRE_ACCESO_INICIO = "Ferreteria servidor.lnk"
TITULO = "Solución Express"
NOMBRE_ACCESO = "Solución Express.lnk"
ICONO = CARPETA / "frontend" / "marca" / "solucion-express.ico"
ARCHIVO_ERRORES = CARPETA / "errores.log"
# Identidad del programa para Windows: con la misma en la ventana y en el acceso directo,
# la barra de tareas muestra el logo (y no el de Python) y agrupa lo anclado con lo abierto.
APP_ID = "SolucionExpress.Ferreteria"
ES_WINDOWS = sys.platform == "win32"


def _decir(msg: str = "") -> None:
    """print que no falla con acentos ni sin consola (pythonw)."""
    try:
        print(msg, flush=True)
    except Exception:
        try:
            print(msg.encode("ascii", "replace").decode(), flush=True)
        except Exception:
            pass


def _puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _puerto_ocupado(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _es_la_ferreteria(port: int) -> bool:
    """¿En ese puerto ya está corriendo este mismo programa?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return json.load(r).get("app") == "ferreteria-digital"
    except Exception:
        return False


def _esperar_servidor(server, hilo: threading.Thread, timeout: float = 20.0) -> bool:
    """Espera a que el servidor esté atendiendo. False si no pudo arrancar
    (por ejemplo, el puerto lo tomó otro programa)."""
    inicio = time.time()
    while time.time() - inicio < timeout:
        if getattr(server, "started", False):
            return True
        if not hilo.is_alive():
            return False
        time.sleep(0.1)
    return False


def _arrancar_en_hilo(host: str, port: int):
    import uvicorn

    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    hilo = threading.Thread(target=server.run, daemon=True)
    hilo.start()
    ok = _esperar_servidor(server, hilo)
    return server, ok


def texto_direccion(port: int, en_red: bool, para_archivo: bool = False) -> str:
    """Dirección(es) para el celular + QR en texto (consola o DIRECCION.txt)."""
    from app import acceso
    from app.services import qr, red

    if not en_red:
        return ("La app NO se está compartiendo en la red (FERRETERIA_RED=0 o el puerto estaba ocupado):\n"
                "solo se puede usar desde esta PC.")
    dirs = red.direcciones(port)
    lineas = [f"Solución Express · dirección para el celular ({time.strftime('%d/%m/%Y %H:%M')})", ""]
    if not dirs:
        lineas.append("No se encontró la IP de esta PC en la red: ¿está conectada al WiFi?")
        return "\n".join(lineas)
    lineas += ["Para usarla desde el celular (conectado al MISMO WiFi), abrí en Chrome:", "",
               f"    {dirs[0]['url']}", ""]
    if len(dirs) > 1:
        lineas.append("Si esa no anda, probá: " + "   ".join(d["url"] for d in dirs[1:]))
        lineas.append("")
    lineas.append("PIN: " + ("configurado ✓" if acceso.pin_configurado() else
                             "NO configurado: desde el celular no se va a poder entrar hasta configurarlo.\n"
                             "     Configuralo con:  python run.py --pin 1234   (4 a 6 números)\n"
                             f"     o abriendo http://127.0.0.1:{port} en esta PC > «📱 Usar en el celular»."))
    lineas += ["", "Código QR (escanealo con la cámara del celular):", ""]
    lineas.append(qr.texto(qr.generar(dirs[0]["url"]), fondo_oscuro=not para_archivo))
    return "\n".join(lineas)


def _anotar_direccion(port: int, en_red: bool, consola: bool = True) -> None:
    try:
        ARCHIVO_DIRECCION.write_text(texto_direccion(port, en_red, para_archivo=True) + "\n", encoding="utf-8")
    except Exception as e:
        _decir(f"No se pudo escribir {ARCHIVO_DIRECCION.name}: {e}")
    if consola:
        try:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        _decir(texto_direccion(port, en_red))


# --------------------------------------------------------------------- Windows: ventana única, ícono, avisos
def _aviso(mensaje: str, error: bool = False) -> None:
    """Ventanita de Windows (con pythonw no hay consola donde mostrar nada)."""
    _decir(mensaje)
    if not ES_WINDOWS:
        return
    try:
        import ctypes
        # MB_ICONERROR / MB_ICONINFORMATION + MB_SETFOREGROUND + MB_TOPMOST
        ctypes.windll.user32.MessageBoxW(None, mensaje, TITULO, (0x10 if error else 0x40) | 0x10000 | 0x40000)
    except Exception:
        pass


def _anotar_error(texto: str) -> None:
    try:
        with open(ARCHIVO_ERRORES, "a", encoding="utf-8") as f:
            f.write(f"\n=== {time.strftime('%d/%m/%Y %H:%M:%S')} ===\n{texto}\n")
    except Exception:
        pass


def _con_aviso_de_error(funcion) -> None:
    """Corre `funcion`; si falla, el error queda en errores.log y se muestra en una ventanita."""
    try:
        funcion()
    except SystemExit:
        raise
    except BaseException as e:   # noqa: BLE001  (incluye un ImportError de una librería que falta)
        _anotar_error(traceback.format_exc())
        _aviso(f"No se pudo abrir {TITULO}.\n\n{type(e).__name__}: {e}\n\n"
               f"El detalle quedó anotado en:\n{ARCHIVO_ERRORES}", error=True)
        sys.exit(1)


def _usar_identidad_propia() -> None:
    """Que Windows trate a la ventana como "Solución Express" y no como Python."""
    if ES_WINDOWS:
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def _tomar_ventana_unica():
    """Marca (mutex de Windows) de que hay una ventana abierta. None si ya había otra."""
    if not ES_WINDOWS:
        return True
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    marca = k32.CreateMutexW(None, False, "Local\\SolucionExpress.Ventana")
    if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS: ya hay una ventana
        return None
    return marca


def _ventanas(titulo: str, del_proceso: int | None = None, salvo_proceso: int | None = None) -> list:
    """Ventanas visibles con ese título (de un proceso, o de cualquiera salvo uno)."""
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    encontradas = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def revisar(hwnd, _):
        if not u32.IsWindowVisible(hwnd):
            return True
        largo = u32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(largo + 1)
        u32.GetWindowTextW(hwnd, buf, largo + 1)
        if buf.value == titulo:
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if (del_proceso is None or pid.value == del_proceso) and (salvo_proceso is None or pid.value != salvo_proceso):
                encontradas.append(hwnd)
        return True

    u32.EnumWindows(revisar, 0)
    return encontradas


def _traer_al_frente() -> bool:
    """Trae al frente la ventana que ya está abierta. False si no la encuentra."""
    import ctypes
    u32 = ctypes.windll.user32
    for _ in range(10):     # puede estar terminando de abrirse
        ventanas = _ventanas(TITULO, salvo_proceso=os.getpid())
        if ventanas:
            hwnd = ventanas[0]
            if u32.IsIconic(hwnd):
                u32.ShowWindow(hwnd, 9)          # SW_RESTORE
            u32.SetForegroundWindow(hwnd)
            return True
        time.sleep(0.3)
    return False


def _poner_icono(ventana) -> None:
    """El logo en la ventana y en la barra de tareas (pywebview en Windows usa el de Python)."""
    if not (ES_WINDOWS and ICONO.exists()):
        return
    try:
        import ctypes
        u32 = ctypes.windll.user32
        u32.LoadImageW.restype = ctypes.c_void_p
        u32.SendMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
        ventana.events.shown.wait(20)
        grande = u32.LoadImageW(None, str(ICONO), 1, u32.GetSystemMetrics(11), u32.GetSystemMetrics(12), 0x10)
        chico = u32.LoadImageW(None, str(ICONO), 1, u32.GetSystemMetrics(49), u32.GetSystemMetrics(50), 0x10)
        for _ in range(20):
            hwnds = _ventanas(TITULO, del_proceso=os.getpid())
            if hwnds:
                for hwnd in hwnds:
                    u32.SendMessageW(hwnd, 0x80, 1, grande)   # WM_SETICON, ICON_BIG
                    u32.SendMessageW(hwnd, 0x80, 0, chico)    # WM_SETICON, ICON_SMALL
                return
            time.sleep(0.25)
    except Exception:
        _anotar_error("No se pudo poner el ícono de la ventana:\n" + traceback.format_exc())


# --------------------------------------------------------------------- modos
def modo_escritorio() -> None:
    _usar_identidad_propia()
    marca = _tomar_ventana_unica()
    if marca is None:        # ya hay una ventana abierta: no se abre otra (ni otro servidor)
        if not _traer_al_frente():
            _aviso(f"{TITULO} ya está abierto.")
        return

    import webview

    from app.services import red, respaldo

    port, host = PUERTO, ("0.0.0.0" if EN_RED else "127.0.0.1")
    server = None
    if _puerto_ocupado(port) and _es_la_ferreteria(port):
        # ya está corriendo el modo servidor: la ventana usa ese mismo
        _decir(f"El servidor ya está corriendo en el puerto {port}: se abre la ventana sobre ese.")
    else:
        ok = False
        if not _puerto_ocupado(port):
            server, ok = _arrancar_en_hilo(host, port)
        if not ok:
            _decir(f"No se pudo usar el puerto {port} (¿lo usa otro programa?). "
                   "Se abre solo en esta PC, sin compartir en la red.")
            port, host = _puerto_libre(), "127.0.0.1"
            server, ok = _arrancar_en_hilo(host, port)
            if not ok:
                raise RuntimeError("No arrancó el servidor del programa (mirá errores.log).")
        red.ESTADO.update(puerto=port, en_red=host == "0.0.0.0")
        respaldo.iniciar()
        _anotar_direccion(port, host == "0.0.0.0")

    ventana = webview.create_window(
        TITULO,
        f"http://127.0.0.1:{port}",
        width=1280,
        height=820,
        min_size=(1000, 650),
    )
    webview.start(_poner_icono, (ventana,))

    # Al cerrar la ventana, frenamos el servidor (si lo arrancamos nosotros)
    if server is not None:
        server.should_exit = True


def modo_servidor() -> None:
    """Sin ventana: uvicorn en la red, 1 proceso, sin --reload, log en "warning"."""
    import atexit

    import uvicorn

    port = PUERTO
    host = "0.0.0.0" if EN_RED else "127.0.0.1"
    if _puerto_ocupado(port):
        if _es_la_ferreteria(port):
            _decir(f"El servidor ya estaba corriendo en el puerto {port}. No se arranca otro.")
        else:
            _decir(f"ERROR: el puerto {port} lo está usando otro programa. Cambialo con FERRETERIA_PUERTO.")
        return

    from app.main import app
    from app.services import red, respaldo

    red.ESTADO.update(puerto=port, en_red=host == "0.0.0.0")
    ARCHIVO_PID.write_text(str(os.getpid()), encoding="ascii")
    atexit.register(lambda: ARCHIVO_PID.unlink(missing_ok=True))
    respaldo.iniciar()
    _anotar_direccion(port, host == "0.0.0.0", consola=sys.stdout is not None)
    uvicorn.run(app, host=host, port=port, workers=1, reload=False, log_level="warning")


# --------------------------------------------------------------------- utilidades
def configurar_pin(pin: str | None) -> None:
    from fastapi import HTTPException

    from app import acceso

    if not pin:
        import getpass
        pin = getpass.getpass("PIN nuevo (4 a 6 números): ")
    try:
        acceso.configurar_pin(pin)
    except HTTPException as e:
        _decir(f"ERROR: {e.detail}")
        sys.exit(1)
    _decir("PIN guardado ✓. Los celulares que ya habían entrado tienen que ponerlo de nuevo.")


def _acceso_inicio() -> Path:
    import subprocess
    carpeta = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Startup')"],
        capture_output=True, text=True, check=True).stdout.strip()
    return Path(carpeta) / NOMBRE_ACCESO_INICIO


def instalar_inicio() -> None:
    """Acceso directo en la carpeta Inicio de Windows: arranca el servidor (sin
    consola, con pythonw) cada vez que se prende la PC y se inicia sesión."""
    import subprocess
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    destino = _acceso_inicio()
    ps = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); "
          "$s.TargetPath = $env:OBJ; $s.Arguments = $env:ARGS; $s.WorkingDirectory = $env:DIR; "
          "$s.Description = 'Solucion Express - servidor'; $s.Save()")
    entorno = dict(os.environ, LNK=str(destino), OBJ=str(pythonw),
                   ARGS=f'"{CARPETA / "servidor.pyw"}"', DIR=str(CARPETA))
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=entorno, check=True)
    _decir(f"Listo: el servidor va a arrancar solo al prender la PC.\n  ({destino})")


def quitar_inicio() -> None:
    destino = _acceso_inicio()
    if destino.exists():
        destino.unlink()
        _decir("Listo: el servidor ya no arranca solo al prender la PC.")
    else:
        _decir("No estaba puesto para arrancar solo.")


def _carpeta_especial(nombre: str) -> Path:
    """Carpeta de Windows de ESTA PC (Escritorio, menú Inicio...), aunque esté en OneDrive."""
    import subprocess
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Environment]::GetFolderPath('{nombre}')"],
        capture_output=True, check=True)
    return Path(r.stdout.decode("utf-8").strip())


def _accesos() -> list[Path]:
    """Dónde van los accesos directos: el Escritorio y el menú Inicio (Programas)."""
    return [_carpeta_especial("Desktop") / NOMBRE_ACCESO, _carpeta_especial("Programs") / NOMBRE_ACCESO]


# Acceso directo con su "AppUserModelID" (el mismo que usa la ventana): así, anclado a la
# barra de tareas, el ícono anclado y la ventana abierta son el mismo botón, con el logo.
# WScript.Shell no deja poner ese dato, por eso se arma con la API de Windows desde C#.
_CREAR_ACCESO_CS = r"""
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;

namespace SolucionExpress {
  [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellLinkW {
    void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int c, IntPtr fd, uint fl);
    void GetIDList(out IntPtr p);
    void SetIDList(IntPtr p);
    void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder n, int c);
    void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string n);
    void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder d, int c);
    void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string d);
    void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder a, int c);
    void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string a);
    void GetHotkey(out short h);
    void SetHotkey(short h);
    void GetShowCmd(out int s);
    void SetShowCmd(int s);
    void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder p, int c, out int i);
    void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string p, int i);
    void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string p, uint r);
    void Resolve(IntPtr hwnd, uint fl);
    void SetPath([MarshalAs(UnmanagedType.LPWStr)] string f);
  }
  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  struct PropertyKey { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Explicit)]
  struct PropVariant { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; [FieldOffset(16)] public IntPtr relleno; }
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    void GetCount(out uint c);
    void GetAt(uint i, out PropertyKey k);
    void GetValue(ref PropertyKey k, out PropVariant v);
    void SetValue(ref PropertyKey k, ref PropVariant v);
    void Commit();
  }
  [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
  class ShellLink { }

  public static class Acceso {
    public static void Crear(string lnk, string destino, string args, string carpeta, string icono, string desc, string appId) {
      IShellLinkW l = (IShellLinkW)new ShellLink();
      l.SetPath(destino); l.SetArguments(args); l.SetWorkingDirectory(carpeta);
      l.SetIconLocation(icono, 0); l.SetDescription(desc);
      IPropertyStore ps = (IPropertyStore)l;
      PropertyKey k = new PropertyKey();
      k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"); k.pid = 5;   // System.AppUserModel.ID
      PropVariant v = new PropVariant();
      v.vt = 31;   // VT_LPWSTR
      v.p = Marshal.StringToCoTaskMemUni(appId);
      try { ps.SetValue(ref k, ref v); ps.Commit(); } finally { Marshal.FreeCoTaskMem(v.p); }
      ((IPersistFile)l).Save(lnk, true);
    }
  }
}
"""


def crear_acceso() -> None:
    """Acceso directo "Solución Express" (con el logo) en el Escritorio y en el menú Inicio.
    Apunta a pythonw.exe (sin consola) de ESTA instalación de Python con run.py de ESTA
    carpeta: las rutas salen de donde está el programa en cada PC. Si ya existe, se reemplaza."""
    import subprocess
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    if not ICONO.exists():
        _decir(f"Ojo: no está el ícono ({ICONO}); el acceso va a quedar con el de Python.")
    destinos = _accesos()
    ps = ("Add-Type -TypeDefinition $env:CS_ACCESO; "
          "foreach ($lnk in $env:LNKS.Split('|')) { "
          "[SolucionExpress.Acceso]::Crear($lnk, $env:OBJ, $env:ARGS, $env:DIR, $env:ICO, $env:DESC, $env:APPID) }")
    entorno = dict(os.environ, CS_ACCESO=_CREAR_ACCESO_CS, LNKS="|".join(str(d) for d in destinos),
                   OBJ=str(pythonw), ARGS=f'"{CARPETA / "run.py"}"', DIR=str(CARPETA), ICO=str(ICONO),
                   DESC="Solución Express: ventas, precios y listas de proveedores", APPID=APP_ID)
    for d in destinos:     # si ya existe, se reemplaza
        d.unlink(missing_ok=True)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=entorno, capture_output=True)
    if r.returncode != 0 or not all(d.exists() for d in destinos):
        raise RuntimeError("No se pudo crear el acceso directo:\n" + r.stderr.decode("utf-8", "replace")[-1500:])
    _decir("Listo: acceso directo «Solución Express» creado en:")
    for d in destinos:
        _decir(f"  {d}")
    _decir("Para tenerlo en la barra de tareas: menú Inicio → clic derecho en «Solución Express» → "
           "Más → Anclar a la barra de tareas.")


def quitar_acceso() -> None:
    quitados = [d for d in _accesos() if d.exists()]
    for d in quitados:
        d.unlink()
    _decir("Listo: se quitaron los accesos directos." if quitados else "No había accesos directos para quitar.")


def main(argv: list | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if "--servidor" in args:
        _con_aviso_de_error(modo_servidor)
    elif "--pin" in args:
        i = args.index("--pin")
        configurar_pin(args[i + 1] if i + 1 < len(args) else None)
    elif "--direccion" in args:
        en_red = _es_la_ferreteria(PUERTO)
        _anotar_direccion(PUERTO, True)
        if not en_red:
            _decir(f"\n(Ojo: ahora no hay ningún servidor corriendo en el puerto {PUERTO}.)")
    elif "--instalar-inicio" in args:
        instalar_inicio()
    elif "--quitar-inicio" in args:
        quitar_inicio()
    elif "--crear-acceso" in args:
        crear_acceso()
    elif "--quitar-acceso" in args:
        quitar_acceso()
    else:
        _con_aviso_de_error(modo_escritorio)


if __name__ == "__main__":
    main()
