"""Generador de códigos QR chiquito y sin dependencias (para "📱 Usar en el celular").

Alcanza para direcciones como http://192.168.0.15:8000: modo byte, corrección de
errores nivel M, versiones 1 a 10 (hasta 213 caracteres). Sigue la norma
ISO/IEC 18004 (mismo resultado que las librerías conocidas para la misma versión
y máscara).

    matriz = generar("http://192.168.0.15:8000")   # lista de filas de bool (True = negro)
    svg(matriz)      # para la pantalla
    texto(matriz)    # para la consola / DIRECCION.txt
"""
from __future__ import annotations

# Nivel M, versiones 1-10: (codewords de corrección por bloque, [(bloques, datos por bloque), ...])
_BLOQUES_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_ALINEACION = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_NIVEL_M = 0b00  # bits de formato del nivel M

# ---------------------------------------------------------------- Reed-Solomon GF(256)
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _generador(grado: int) -> list[int]:
    poli = [1]
    for i in range(grado):
        nuevo = [0] * (len(poli) + 1)
        for j, c in enumerate(poli):
            nuevo[j] ^= c
            nuevo[j + 1] ^= _mul(c, _EXP[i])
        poli = nuevo
    return poli


def _correccion(datos: list[int], grado: int) -> list[int]:
    gen = _generador(grado)
    resto = list(datos) + [0] * grado
    for i in range(len(datos)):
        coef = resto[i]
        if coef:
            for j in range(1, len(gen)):
                resto[i + j] ^= _mul(gen[j], coef)
    return resto[len(datos):]


# ---------------------------------------------------------------- datos
def _capacidad(version: int) -> int:
    _, grupos = _BLOQUES_M[version]
    return sum(n * d for n, d in grupos)


def _codewords(datos: bytes, version: int) -> list[int]:
    bits: list[int] = []

    def poner(valor: int, largo: int) -> None:
        bits.extend((valor >> (largo - 1 - i)) & 1 for i in range(largo))

    poner(0b0100, 4)                                  # modo byte
    poner(len(datos), 8 if version < 10 else 16)      # cantidad de caracteres
    for b in datos:
        poner(b, 8)
    total_bits = _capacidad(version) * 8
    poner(0, min(4, total_bits - len(bits)))          # terminador
    poner(0, (-len(bits)) % 8)                        # completar el byte
    palabras = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    relleno = 0xEC
    while len(palabras) < _capacidad(version):
        palabras.append(relleno)
        relleno ^= 0xEC ^ 0x11
    # bloques + corrección, intercalados
    grado, grupos = _BLOQUES_M[version]
    bloques, pos = [], 0
    for n, d in grupos:
        for _ in range(n):
            bloques.append(palabras[pos:pos + d])
            pos += d
    correcciones = [_correccion(b, grado) for b in bloques]
    final = []
    for i in range(max(len(b) for b in bloques)):
        final.extend(b[i] for b in bloques if i < len(b))
    for i in range(grado):
        final.extend(c[i] for c in correcciones)
    return final


# ---------------------------------------------------------------- matriz
_MASCARAS = [
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
]


class _Matriz:
    def __init__(self, version: int):
        self.version = version
        self.n = 17 + 4 * version
        self.m = [[False] * self.n for _ in range(self.n)]
        self.fija = [[False] * self.n for _ in range(self.n)]   # módulos de función
        self._patrones()

    def set(self, x: int, y: int, negro: bool, fija: bool = True) -> None:
        self.m[y][x] = negro
        if fija:
            self.fija[y][x] = True

    def _patrones(self) -> None:
        n = self.n
        for i in range(n):                                  # líneas de sincronización
            self.set(6, i, i % 2 == 0)
            self.set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):     # buscadores + separadores
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        d = max(abs(dx), abs(dy))
                        self.set(x, y, d not in (2, 4))
        pos = _ALINEACION[self.version]
        for i, a in enumerate(pos):                         # alineación
            for j, b in enumerate(pos):
                if (i == 0 and j == 0) or (i == 0 and j == len(pos) - 1) or (i == len(pos) - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.set(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self._formato(0)                                    # reserva el lugar del formato
        if self.version >= 7:
            resto = self.version
            for _ in range(12):
                resto = (resto << 1) ^ ((resto >> 11) * 0x1F25)
            bits = self.version << 12 | resto
            for i in range(18):
                b = (bits >> i) & 1 == 1
                a, c = n - 11 + i % 3, i // 3
                self.set(a, c, b)
                self.set(c, a, b)

    def _formato(self, mascara: int) -> None:
        datos = _NIVEL_M << 3 | mascara
        resto = datos
        for _ in range(10):
            resto = (resto << 1) ^ ((resto >> 9) * 0x537)
        bits = (datos << 10 | resto) ^ 0x5412
        bit = lambda i: (bits >> i) & 1 == 1  # noqa: E731
        n = self.n
        for i in range(6):
            self.set(8, i, bit(i))
        self.set(8, 7, bit(6))
        self.set(8, 8, bit(7))
        self.set(7, 8, bit(8))
        for i in range(9, 15):
            self.set(14 - i, 8, bit(i))
        for i in range(8):
            self.set(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.set(8, n - 15 + i, bit(i))
        self.set(8, n - 8, True)                            # módulo oscuro

    def colocar(self, palabras: list[int]) -> None:
        bits = [(p >> (7 - i)) & 1 for p in palabras for i in range(8)]
        k, n = 0, self.n
        derecha = n - 1
        while derecha >= 1:
            if derecha == 6:
                derecha = 5
            for vert in range(n):
                for j in range(2):
                    x = derecha - j
                    sube = ((derecha + 1) & 2) == 0
                    y = n - 1 - vert if sube else vert
                    if not self.fija[y][x]:
                        self.m[y][x] = k < len(bits) and bits[k] == 1
                        k += 1
            derecha -= 2

    def enmascarar(self, mascara: int) -> None:
        f = _MASCARAS[mascara]
        for y in range(self.n):
            for x in range(self.n):
                if not self.fija[y][x] and f(x, y):
                    self.m[y][x] = not self.m[y][x]

    def penalidad(self) -> int:
        m, n, p = self.m, self.n, 0
        for filas in (m, [list(c) for c in zip(*m)]):        # regla 1 y 3, por filas y columnas
            for fila in filas:
                corrida, color = 0, None
                for v in fila:
                    if v == color:
                        corrida += 1
                    else:
                        if corrida >= 5:
                            p += corrida - 2
                        corrida, color = 1, v
                if corrida >= 5:
                    p += corrida - 2
                s = "".join("1" if v else "0" for v in fila)
                p += 40 * (s.count("10111010000") + s.count("00001011101"))
        for y in range(n - 1):                               # regla 2: bloques de 2x2
            for x in range(n - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    p += 3
        negros = sum(sum(f) for f in m)                      # regla 4: proporción
        p += 10 * (abs(negros * 20 - n * n * 10) // (n * n))
        return p


def generar(texto_qr: str) -> list[list[bool]]:
    """Matriz del QR (True = módulo negro), sin el margen blanco."""
    datos = texto_qr.encode("utf-8")
    version = next((v for v in _BLOQUES_M if _capacidad(v) - (2 if v < 10 else 3) >= len(datos)), None)
    if version is None:
        raise ValueError("Texto demasiado largo para el QR")
    palabras = _codewords(datos, version)
    mejor, mejor_p = None, None
    for mascara in range(8):
        q = _Matriz(version)
        q.colocar(palabras)
        q.enmascarar(mascara)
        q._formato(mascara)
        p = q.penalidad()
        if mejor_p is None or p < mejor_p:
            mejor, mejor_p = q, p
    return mejor.m


def svg(matriz: list[list[bool]], margen: int = 4, color: str = "#000", fondo: str = "#fff") -> str:
    """SVG escalable (un solo <path>), con el margen blanco que piden los lectores."""
    n = len(matriz) + 2 * margen
    trazos = "".join(f"M{x + margen},{y + margen}h1v1h-1z"
                     for y, fila in enumerate(matriz) for x, v in enumerate(fila) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="{fondo}"/><path d="{trazos}" fill="{color}"/></svg>')


def texto(matriz: list[list[bool]], margen: int = 2, fondo_oscuro: bool = True) -> str:
    """QR con medios bloques (▀ ▄ █) para la consola o un .txt.

    fondo_oscuro=True (consola negra): los bloques dibujan el blanco del QR.
    fondo_oscuro=False (Bloc de notas, fondo blanco): los bloques dibujan el negro."""
    n = len(matriz)
    negro = lambda x, y: 0 <= x < n and 0 <= y < n and matriz[y][x]  # noqa: E731
    claro = (lambda x, y: not negro(x, y)) if fondo_oscuro else negro  # "claro" = lo que se pinta
    lineas = []
    for y in range(-margen, n + margen, 2):
        fila = ""
        for x in range(-margen, n + margen):
            arriba, abajo = claro(x, y), claro(x, y + 1)
            fila += "█" if arriba and abajo else "▀" if arriba else "▄" if abajo else " "
        lineas.append(fila)
    return "\n".join(lineas)
