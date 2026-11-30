"""Genera frontend/marca/solucion-express.ico (ícono de Windows del programa).

    python marca/generar_icono.py

Sale de frontend/icono-512.png (la X amarilla sobre negro, la misma del favicon y del
ícono del celular). La X se recorta con poco margen para que se lea en 16 px, y en los
tamaños chicos (16 a 32) se engrosa un poco el trazo para que no se pierda.
Tamaños: 16, 24, 32, 48, 64 y 256 px. Solo hace falta correrlo si cambia la marca.
"""
from pathlib import Path

from PIL import Image, ImageFilter

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "frontend" / "icono-512.png"
DESTINO = RAIZ / "frontend" / "marca" / "solucion-express.ico"
TAMANOS = (16, 24, 32, 48, 64, 256)
FONDO = (11, 11, 13)          # el negro de la marca (--bg)
AMARILLO = (251, 224, 11)     # --accent


def _mascara_x(img: Image.Image) -> Image.Image:
    """Máscara de la X (lo amarillo) en escala de grises."""
    r, g, b = img.convert("RGB").split()
    # amarillo = rojo y verde altos, azul bajo
    return Image.merge("RGB", (r, g, b)).convert("L").point(lambda v: 255 if v > 110 else 0)


def _cuadro(mascara: Image.Image, margen: float = 0.07) -> tuple:
    x0, y0, x1, y1 = mascara.getbbox()
    lado = max(x1 - x0, y1 - y0)
    lado = int(lado * (1 + 2 * margen))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (int(cx - lado / 2), int(cy - lado / 2), int(cx + lado / 2), int(cy + lado / 2))


def armar(tam: int, mascara: Image.Image) -> Image.Image:
    m = mascara.resize((tam, tam), Image.LANCZOS)
    if tam <= 32:   # trazo un poco más grueso para que la X no se desarme en chico
        m = m.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.35))
    icono = Image.new("RGB", (tam, tam), FONDO)
    icono.paste(Image.new("RGB", (tam, tam), AMARILLO), (0, 0), m)
    return icono


def main() -> None:
    img = Image.open(ORIGEN)
    mascara = _mascara_x(img)
    caja = _cuadro(mascara)
    # se recorta sobre un lienzo negro por si el cuadro se sale de la imagen
    lienzo = Image.new("L", (img.width * 2, img.height * 2), 0)
    lienzo.paste(mascara, (img.width // 2, img.height // 2))
    mascara = lienzo.crop(tuple(v + img.width // 2 if i % 2 == 0 else v + img.height // 2 for i, v in enumerate(caja)))
    mascara = mascara.resize((1024, 1024), Image.LANCZOS)
    # tapa los puntitos negros sueltos que tiene el dibujo original dentro de la X
    mascara = mascara.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.MinFilter(31))
    imagenes = [armar(t, mascara) for t in TAMANOS]
    grande = imagenes[-1]
    grande.save(DESTINO, format="ICO", sizes=[(t, t) for t in TAMANOS], append_images=imagenes[:-1])
    print(f"Listo: {DESTINO} ({', '.join(f'{t}' for t in TAMANOS)} px)")


if __name__ == "__main__":
    main()
