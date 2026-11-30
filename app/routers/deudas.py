"""Deudas de clientes.

El saldo (`monto`) siempre es total - cobrado (ver models.Deuda):
- agregar/quitar/editar productos mueve el `total` por la diferencia de valor;
- cobrar (un monto o un producto) suma a `cobrado` y registra una Venta
  "Deuda + <cliente>" con `deuda_id`; las líneas cobradas quedan marcadas;
- cobrar TODO un trabajo ("a nombre de Juancito") registra UNA sola venta
  "Deuda + <cliente> (<trabajo>)" repartida entre esas deudas (de la más vieja a la más
  nueva), anotada en `cobros_repartidos`;
- lo ya cobrado nunca se pisa. Borrar esa venta (o "Deshacer cobro") lo revierte.

Fechas: la deuda tiene la fecha en que se la llevó (editable, también hacia atrás) y cada
cobro la fecha en que se cobró (hoy o un día anterior, con hora opcional): cuenta en la caja
de ese día. `registrada_en` guarda aparte cuándo se cargó.
"""
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..services import caja, cobros, fechas
from ..services.lineas import AJUSTE, SIN_DETALLE, armar_lineas
from ..services.parsers.base import norm

router = APIRouter(prefix="/api/deudas", tags=["deudas"])


# ---------------------------------------------------------------- saldo, estado y fecha saldada
def recalcular(deuda: models.Deuda, cuando: datetime | None = None) -> None:
    """Saldo = total - cobrado (nunca negativo), estado según el saldo y la fecha en
    que se saldó: se pone al llegar a 0 y se borra si vuelve a tener saldo (deshacer un
    cobro, agregar productos, borrar la venta de un cobro). `cuando`: fecha del cobro
    que se está registrando (puede ser de un día anterior)."""
    deuda.total = max(0.0, round(deuda.total or 0, 2))
    deuda.cobrado = round(deuda.cobrado or 0, 2)
    deuda.monto = max(0.0, round(deuda.total - deuda.cobrado, 2))
    # Una deuda vacía (recién creada para cargarle productos) sigue pendiente
    deuda.estado = deuda.monto <= 0 and (deuda.total > 0 or deuda.cobrado > 0)
    marcar_saldada(deuda, cuando)


def marcar_saldada(deuda: models.Deuda, cuando: datetime | None = None) -> None:
    """Saldada por un cobro: la fecha del último cobro (puede ser de otro día). Sin cobro
    (marcada a mano, saldo corregido a 0): ahora."""
    if deuda.estado:
        if deuda.fecha_saldada is None:
            if cuando is not None:
                fechas_cobros = [c["fecha"] for c in deuda.cobros if c.get("fecha")] + [cuando]
                deuda.fecha_saldada = max(fechas_cobros)
            else:
                deuda.fecha_saldada = datetime.now()
    else:
        deuda.fecha_saldada = None


def revertir_cobro(db: Session, venta: models.Venta) -> None:
    """Deshace lo que un cobro de deuda hizo: resta lo cobrado y, si había cobrado un
    producto, la línea vuelve a pendiente. Un cobro de un trabajo entero se revierte en
    cada deuda que tocó. No borra la venta."""
    repartos = db.query(models.CobroReparto).filter(models.CobroReparto.venta_id == venta.id).all()
    for r in repartos:
        deuda = db.get(models.Deuda, r.deuda_id)
        if deuda is not None:
            deuda.cobrado = max(0.0, (deuda.cobrado or 0) - (r.monto or 0))
            recalcular(deuda)
        db.delete(r)
    if not venta.deuda_id:
        return
    deuda = db.get(models.Deuda, venta.deuda_id)
    if deuda is None:
        return  # la deuda ya no existe: no hay nada que revertir
    for linea in deuda.productos:
        if linea.venta_id == venta.id:
            linea.pagado = False
            linea.venta_id = None
    deuda.cobrado = max(0.0, (deuda.cobrado or 0) - (venta.monto or 0))
    recalcular(deuda)


# ---------------------------------------------------------------- helpers
def _cobro_ya_registrado(db: Session, data: schemas.DeudaPago) -> models.Venta | None:
    """Contra el doble envío: si ya hay un cobro con esta clave, es el mismo."""
    clave = (data.clave or "").strip()
    return db.query(models.Venta).filter(models.Venta.clave_envio == clave).first() if clave else None


def _fecha_cobro(db: Session, data: schemas.DeudaPago, deudas: list) -> datetime:
    """Cuándo se cobró: ahora, o un día anterior (con hora opcional). Nunca en el futuro
    ni antes de la deuda que cobra."""
    try:
        cuando = fechas.momento(data.fecha, data.hora, ultimo=fechas.ultimo_de(db, models.Venta.fecha), que="un cobro")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    for d in deudas:
        if d.fecha and cuando.date() < d.fecha.date():
            raise HTTPException(400, f"El cobro no puede ser de antes de la deuda ({d.fecha:%d/%m/%Y})")
    return cuando


def _venta_de_cobro(monto: float, partes: dict, tipo: str, cliente_id: int, descripcion: str,
                    cuando: datetime, clave: str | None, deuda_id: int | None = None) -> models.Venta:
    return models.Venta(
        monto=monto, tipo_pago=tipo, fecha=cuando,
        monto_efectivo=partes["efectivo"], monto_transferencia=partes["transferencia"],
        monto_debito=partes["debito"], monto_credito=partes["credito"],
        cliente_id=cliente_id, descripcion=descripcion, deuda_id=deuda_id,
        es_cobro_deuda=True, clave_envio=(clave or "").strip() or None,
    )


def _registrar_cobro(db: Session, deuda: models.Deuda, monto: float, partes: dict, tipo: str,
                     clave: str | None, cuando: datetime) -> models.Venta:
    """Venta "Deuda + <cliente>" del cobro, vinculada a la deuda, y suma a `cobrado`."""
    nombre_cliente = deuda.cliente.nombre if deuda.cliente else "cliente"
    venta = _venta_de_cobro(monto, partes, tipo, deuda.cliente_id, f"Deuda + {nombre_cliente}", cuando, clave, deuda.id)
    db.add(venta)
    deuda.cobrado = (deuda.cobrado or 0) + monto
    recalcular(deuda, cuando)
    return venta


def _repartir(data: schemas.DeudaPago, monto=None):
    try:
        return cobros.repartir(data.monto if monto is None else monto, data.importes(), data.tipo_pago)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


def _fecha_de_deuda(dia: date | None, actual: datetime | None = None) -> datetime:
    """El día que se la llevó: hoy (con la hora de ahora) o un día anterior (a las 12:00,
    o con su hora de antes si ya era ese día). Nunca en el futuro."""
    hoy = date.today()
    if dia is None or (actual is not None and actual.date() == dia):
        return actual or datetime.now()
    if dia > hoy:
        raise HTTPException(400, "La deuda no puede tener una fecha futura")
    return datetime.now() if dia == hoy else datetime.combine(dia, time(12, 0))


def _fecha_desde_lineas(deuda: models.Deuda) -> None:
    """La fecha de la deuda es la de su línea más vieja (una deuda se arma en varios días).
    Si ese día es el que ya tenía, conserva su hora."""
    fechas_l = [l.fecha for l in deuda.productos if l.fecha]
    if not fechas_l:
        return
    d0 = min(fechas_l)
    if deuda.fecha is None or deuda.fecha.date() != d0:
        deuda.fecha = datetime.now() if d0 == date.today() else datetime.combine(d0, time(12, 0))


def _no_despues_del_primer_cobro(deuda: models.Deuda, dia: date) -> None:
    primer_cobro = min((c["fecha"] for c in deuda.cobros if c.get("fecha")), default=None)
    if primer_cobro is not None and dia > primer_cobro.date():
        raise HTTPException(400, f"La deuda no puede ser de después de su primer cobro ({primer_cobro:%d/%m/%Y})")


def _linea_suelta(descripcion: str, monto: float, dia: date) -> models.ItemProducto:
    return models.ItemProducto(descripcion=descripcion, cantidad=1, precio_unitario=round(monto, 2), descuento=0, fecha=dia)


def _obtener(db: Session, deuda_id: int) -> models.Deuda:
    deuda = db.get(models.Deuda, deuda_id)
    if deuda is None:
        raise HTTPException(404, "Deuda no encontrada")
    return deuda


def _cliente_de_deuda(db: Session, data: schemas.DeudaCreate) -> models.Cliente:
    """El cliente de una deuda nueva: el elegido (`cliente_id`) o uno nuevo con el nombre
    escrito. Si ya hay un cliente con ese mismo nombre (sin importar mayúsculas, acentos ni
    espacios: "Juan Perez" = "juan  pérez"), se usa ese en vez de crear un duplicado. El nuevo
    queda en la sesión sin confirmar: se guarda solo si la deuda se guarda."""
    if data.cliente_id is not None:
        cli = db.get(models.Cliente, data.cliente_id)
        if cli is None:
            raise HTTPException(400, "El cliente no existe")
        return cli
    nombre = " ".join((data.cliente_nombre or "").split())
    if not nombre:
        raise HTTPException(400, "Elegí el cliente o escribí el nombre de uno nuevo")
    if len(nombre) > 80:
        raise HTTPException(400, "El nombre del cliente es demasiado largo")
    for cli in db.query(models.Cliente).order_by(models.Cliente.id):
        if norm(cli.nombre) == norm(nombre):
            return cli
    cli = models.Cliente(nombre=nombre, contacto=" ".join((data.cliente_contacto or "").split()) or None)
    db.add(cli)
    db.flush()   # para tener el id (se deshace si después falla la deuda)
    return cli


def _coincide_busqueda(deuda: models.Deuda, q: str) -> bool:
    """Búsqueda de la lista: cada palabra tiene que estar en el nombre del cliente o en
    el trabajo (sin importar mayúsculas ni acentos): "juan obra" encuentra la obra de Juan."""
    texto = norm(f"{deuda.cliente.nombre if deuda.cliente else ''} {deuda.trabajo or ''}")
    return all(p in texto for p in norm(q).split())


def _trabajo(db: Session, cliente_id: int, texto: str | None, salvo: int | None = None) -> str | None:
    """Trabajo / a nombre de: si el cliente ya usó uno igual (sin importar mayúsculas ni
    acentos), se usa como estaba escrito, para no tener "Juancito" de tres formas."""
    texto = " ".join((texto or "").split())
    if not texto:
        return None
    for (t,) in (db.query(models.Deuda.trabajo)
                 .filter(models.Deuda.cliente_id == cliente_id, models.Deuda.trabajo.isnot(None),
                         models.Deuda.id != (salvo or 0))
                 .order_by(models.Deuda.fecha)):
        if norm(t) == norm(texto):
            return t
    return texto


def _tocar_cierre(db: Session, objeto, *fechas_extra) -> None:
    """Si el día del cobro ya tenía la caja cerrada, el cierre queda desactualizado."""
    avisos = [a for f in (getattr(objeto, "fecha", None), *fechas_extra) if (a := caja.tocar_cierre(db, f))]
    if avisos:
        objeto.aviso_cierre = avisos[0]


# ---------------------------------------------------------------- consultas
@router.get("", response_model=list[schemas.Deuda])
def listar(cliente_id: int | None = None, pendientes: bool = False, trabajo: str | None = None,
           sin_trabajo: bool = False, q: str | None = None, db: Session = Depends(get_db)):
    """Deudas, las más nuevas primero. Filtros: cliente, solo pendientes, trabajo
    (`trabajo`, sin importar mayúsculas ni acentos; `sin_trabajo=true` las que no tienen)
    y búsqueda `q` por nombre del cliente o trabajo (se combina con los demás)."""
    query = db.query(models.Deuda)
    if cliente_id is not None:
        query = query.filter(models.Deuda.cliente_id == cliente_id)
    if pendientes:
        query = query.filter(models.Deuda.estado == False)  # noqa: E712
    if sin_trabajo:
        query = query.filter((models.Deuda.trabajo.is_(None)) | (models.Deuda.trabajo == ""))
    deudas = query.order_by(models.Deuda.fecha.desc(), models.Deuda.id.desc()).all()
    if trabajo:
        deudas = [d for d in deudas if norm(d.trabajo or "") == norm(trabajo)]
    if q and norm(q):
        deudas = [d for d in deudas if _coincide_busqueda(d, q)]
    return deudas


@router.get("/trabajos")
def trabajos(cliente_id: int | None = None, db: Session = Depends(get_db)):
    """Trabajos ("a nombre de") que ya se usaron, para autocompletar y filtrar: de un
    cliente, o de todos. Con cuánto se debe hoy en cada uno."""
    q = db.query(models.Deuda).filter(models.Deuda.trabajo.isnot(None), models.Deuda.trabajo != "")
    if cliente_id is not None:
        q = q.filter(models.Deuda.cliente_id == cliente_id)
    grupos: dict[tuple, dict] = {}
    for d in q.order_by(models.Deuda.fecha):
        k = (d.cliente_id, norm(d.trabajo))
        g = grupos.setdefault(k, {"trabajo": d.trabajo, "cliente_id": d.cliente_id, "deudas": 0, "abiertas": 0, "debe": 0.0})
        g["deudas"] += 1
        if not d.estado:
            g["abiertas"] += 1
            g["debe"] = round(g["debe"] + (d.monto or 0), 2)
    return sorted(grupos.values(), key=lambda g: norm(g["trabajo"]))


@router.get("/{deuda_id}", response_model=schemas.Deuda)
def obtener(deuda_id: int, db: Session = Depends(get_db)):
    return _obtener(db, deuda_id)


# ---------------------------------------------------------------- alta y edición
@router.post("", response_model=schemas.Deuda)
def crear(data: schemas.DeudaCreate, db: Session = Depends(get_db)):
    """Deuda nueva. Con `anterior_al_sistema` (las del cuaderno): se carga con su fecha
    original y el SALDO que se debe hoy; lo que el cliente pagó antes no se registra
    como venta (no pasó por este sistema).

    El cliente puede ser uno que ya existe (`cliente_id`) o uno nuevo (`cliente_nombre`):
    cliente y deuda se guardan juntos, en una sola operación. Si algo de la deuda está mal,
    no se guarda nada (tampoco el cliente)."""
    try:
        return _crear_deuda(db, data)
    except Exception:
        db.rollback()   # el cliente nuevo (si lo había) no queda suelto
        raise


def _crear_deuda(db: Session, data: schemas.DeudaCreate) -> models.Deuda:
    if (data.monto or 0) < 0:
        raise HTTPException(400, "El monto no puede ser negativo")
    if data.anterior_al_sistema and data.fecha is None:
        raise HTTPException(400, "Una deuda anterior al sistema necesita su fecha original")
    fecha = _fecha_de_deuda(data.fecha)
    cliente = _cliente_de_deuda(db, data)
    deuda = models.Deuda(cliente_id=cliente.id, cobrado=0, nota=(data.nota or "").strip() or None,
                         fecha=fecha, trabajo=_trabajo(db, cliente.id, data.trabajo),
                         anterior_al_sistema=bool(data.anterior_al_sistema))
    # cada línea con su día (las que no lo traen: el de la deuda); el importe sin detalle es una línea más
    lineas = armar_lineas(db, data.items, fecha.date())
    if (data.monto or 0) > 0:
        lineas.append(_linea_suelta(SIN_DETALLE, data.monto, fecha.date()))
    deuda.productos = lineas
    deuda.total = cobros.total_items(deuda.productos)
    _fecha_desde_lineas(deuda)
    if data.anterior_al_sistema and deuda.total <= 0:
        raise HTTPException(400, "Poné el saldo que debe hoy (o lo que se llevó)")
    recalcular(deuda)
    db.add(deuda)
    db.commit()
    db.refresh(deuda)
    return deuda


@router.put("/{deuda_id}/productos", response_model=schemas.Deuda)
def reemplazar_productos(deuda_id: int, data: schemas.DeudaProductos, db: Session = Depends(get_db)):
    """Guarda el detalle de la deuda (agregar, editar y quitar líneas).

    Las líneas ya cobradas se conservan tal cual (mismo id, `pagado` y `venta_id`):
    no se pueden editar ni borrar desde acá (primero "Deshacer cobro"), así que lo
    que se manda reemplaza solo a las pendientes. El total sube o baja exactamente
    lo que cambió el valor de las líneas; lo cobrado no se toca."""
    deuda = _obtener(db, deuda_id)
    cobradas = [l for l in deuda.productos if l.pagado]
    nuevas = armar_lineas(db, data.items, date.today())
    fechas_l = [l.fecha for l in cobradas + nuevas if l.fecha]
    if fechas_l:
        _no_despues_del_primer_cobro(deuda, min(fechas_l))
    deuda.productos = cobradas + nuevas
    # el total es lo que suman las líneas (el importe sin detalle también es una línea)
    deuda.total = cobros.total_items(deuda.productos)
    _fecha_desde_lineas(deuda)
    recalcular(deuda)
    db.commit()
    db.refresh(deuda)
    return deuda


@router.put("/{deuda_id}", response_model=schemas.Deuda)
def editar(deuda_id: int, data: schemas.DeudaUpdate, db: Session = Depends(get_db)):
    deuda = _obtener(db, deuda_id)
    if data.nota is not None:
        deuda.nota = data.nota.strip() or None
    if data.trabajo is not None:
        deuda.trabajo = _trabajo(db, deuda.cliente_id, data.trabajo, salvo=deuda.id)
    if data.fecha is not None:
        # La fecha sale de las líneas: si son todas del mismo día, se mueven todas a la fecha nueva
        dias = {l.fecha for l in deuda.productos if l.fecha}
        if len(dias) > 1:
            raise HTTPException(400, "Esta deuda tiene cosas de distintos días: cambiá la fecha de cada línea "
                                     "en «Lo que se llevó»")
        _no_despues_del_primer_cobro(deuda, data.fecha)
        deuda.fecha = _fecha_de_deuda(data.fecha, deuda.fecha)
        for l in deuda.productos:
            l.fecha = data.fecha
    if data.monto is not None:
        if data.monto < 0:
            raise HTTPException(400, "El saldo no puede ser negativo")
        # Corregir el saldo a mano: una línea con la diferencia (hoy); lo cobrado no se toca
        diferencia = round(data.monto - (deuda.monto or 0), 2)
        if abs(diferencia) >= 0.01:
            deuda.productos.append(_linea_suelta(SIN_DETALLE if diferencia > 0 else AJUSTE, diferencia, date.today()))
            deuda.total = round((deuda.total or 0) + diferencia, 2)
    recalcular(deuda)
    if data.estado is not None:
        deuda.estado = data.estado  # marcar como pagada/pendiente a mano
        marcar_saldada(deuda)
    db.commit()
    db.refresh(deuda)
    return deuda


# ---------------------------------------------------------------- cobros
@router.post("/{deuda_id}/pagar", response_model=schemas.Venta)
def pagar(deuda_id: int, data: schemas.DeudaPago, db: Session = Depends(get_db)):
    """Cobra (total o parcialmente) una deuda y lo registra como una venta
    con detalle 'Deuda + <cliente>', para que cuente en la ganancia del día del cobro.
    Efectivo, transferencia, débito, crédito o mixto. No marca líneas."""
    deuda = _obtener(db, deuda_id)
    if (ya := _cobro_ya_registrado(db, data)) is not None:
        return ya
    monto, partes, tipo = _repartir(data)
    if monto > deuda.monto + 0.01:
        raise HTTPException(400, f"El cobro ({cobros._pesos(monto)}) supera el saldo de la deuda ({cobros._pesos(deuda.monto)})")
    cuando = _fecha_cobro(db, data, [deuda])
    venta = _registrar_cobro(db, deuda, monto, partes, tipo, data.clave, cuando)
    _tocar_cierre(db, venta)
    aviso = getattr(venta, "aviso_cierre", None)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _cobro_ya_registrado(db, data)
    db.refresh(venta)
    venta.aviso_cierre = aviso
    return venta


@router.post("/cobrar-trabajo", response_model=schemas.Venta)
def cobrar_trabajo(data: schemas.CobroTrabajo, db: Session = Depends(get_db)):
    """Cobra lo pendiente de un trabajo de un cliente de una vez: UNA venta
    "Deuda + <cliente> (<trabajo>)" repartida entre sus deudas abiertas, de la más vieja
    a la más nueva. Sin monto, cobra todo lo pendiente; con un monto menor, salda las más
    viejas primero. `trabajo` vacío = las deudas sin trabajo."""
    cliente = db.get(models.Cliente, data.cliente_id)
    if cliente is None:
        raise HTTPException(404, "Cliente no encontrado")
    if (ya := _cobro_ya_registrado(db, data)) is not None:
        return ya
    clave_t = norm(data.trabajo or "")
    deudas = [d for d in (db.query(models.Deuda)
                          .filter(models.Deuda.cliente_id == cliente.id, models.Deuda.estado == False)  # noqa: E712
                          .order_by(models.Deuda.fecha, models.Deuda.id))
              if norm(d.trabajo or "") == clave_t and (d.monto or 0) > 0]
    if not deudas:
        raise HTTPException(400, "Ese trabajo no tiene nada pendiente")
    pendiente = round(sum(d.monto for d in deudas), 2)
    hay_importes = any(v is not None for v in data.importes().values())
    monto, partes, tipo = _repartir(data, monto=data.monto if data.monto is not None or hay_importes else pendiente)
    if monto > pendiente + 0.01:
        raise HTTPException(400, f"El cobro ({cobros._pesos(monto)}) supera lo pendiente del trabajo ({cobros._pesos(pendiente)})")
    # a qué deudas llega (de la más vieja a la más nueva)
    repartos, resto = [], monto
    for d in deudas:
        if resto <= 0.005:
            break
        parte = round(min(d.monto, resto), 2)
        repartos.append((d, parte))
        resto = round(resto - parte, 2)
    cuando = _fecha_cobro(db, data, [d for d, _ in repartos])
    nombre_t = next((d.trabajo for d in deudas if d.trabajo), None)
    venta = _venta_de_cobro(monto, partes, tipo, cliente.id,
                            f"Deuda + {cliente.nombre}" + (f" ({nombre_t})" if nombre_t else ""), cuando, data.clave)
    db.add(venta)
    db.flush()
    for d, parte in repartos:
        db.add(models.CobroReparto(venta_id=venta.id, deuda_id=d.id, monto=parte))
        d.cobrado = (d.cobrado or 0) + parte
        recalcular(d, cuando)
    _tocar_cierre(db, venta)
    aviso = getattr(venta, "aviso_cierre", None)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _cobro_ya_registrado(db, data)
    db.refresh(venta)
    venta.aviso_cierre = aviso
    return venta


def _linea(deuda: models.Deuda, item_id: int) -> models.ItemProducto:
    linea = next((l for l in deuda.productos if l.id == item_id), None)
    if linea is None:
        raise HTTPException(404, "Ese producto no es de esta deuda")
    return linea


@router.post("/{deuda_id}/productos/{item_id}/cobrar", response_model=schemas.Deuda)
def cobrar_producto(deuda_id: int, item_id: int, data: schemas.DeudaPago, db: Session = Depends(get_db)):
    """Cobra un producto de la deuda: su subtotal (descuento incluido) con la forma
    de pago elegida. Registra la venta, suma a lo cobrado y marca la línea."""
    deuda = _obtener(db, deuda_id)
    linea = _linea(deuda, item_id)
    ya = _cobro_ya_registrado(db, data)
    if ya is not None and linea.venta_id == ya.id:      # el mismo cobro que llegó dos veces
        return deuda
    if linea.pagado:
        raise HTTPException(400, "Ese producto ya está cobrado")
    subtotal = round(cobros.subtotal_linea(linea.cantidad, linea.precio_unitario, linea.descuento), 2)
    if subtotal <= 0:
        raise HTTPException(400, "Ese producto no tiene precio: no hay nada que cobrar")
    if subtotal > deuda.monto + 0.01:
        raise HTTPException(400, f"El producto ({cobros._pesos(subtotal)}) supera el saldo de la deuda "
                                 f"({cobros._pesos(deuda.monto)}): cobrá el saldo con «Cobrar»")
    if data.monto is not None and abs(data.monto - subtotal) > 0.01:
        raise HTTPException(400, f"El cobro de este producto tiene que ser su subtotal ({cobros._pesos(subtotal)})")
    monto, partes, tipo = _repartir(data, monto=subtotal)
    cuando = _fecha_cobro(db, data, [deuda])
    venta = _registrar_cobro(db, deuda, monto, partes, tipo, data.clave, cuando)
    db.flush()
    linea.pagado = True
    linea.venta_id = venta.id
    _tocar_cierre(db, venta)
    aviso = getattr(venta, "aviso_cierre", None)
    db.commit()
    db.refresh(deuda)
    deuda.aviso_cierre = aviso
    return deuda


@router.post("/{deuda_id}/productos/{item_id}/deshacer", response_model=schemas.Deuda)
def deshacer_cobro_producto(deuda_id: int, item_id: int, db: Session = Depends(get_db)):
    """Deshace el cobro de un producto: borra la venta que lo cobró, resta lo
    cobrado y la línea vuelve a pendiente."""
    deuda = _obtener(db, deuda_id)
    linea = _linea(deuda, item_id)
    if not linea.pagado:
        raise HTTPException(400, "Ese producto no está cobrado")
    venta = db.get(models.Venta, linea.venta_id) if linea.venta_id else None
    aviso = None
    if venta is not None:
        aviso = caja.tocar_cierre(db, venta.fecha)
        revertir_cobro(db, venta)
        db.delete(venta)
    else:   # la venta ya no existe: solo se libera la línea y se resta su subtotal
        deuda.cobrado = max(0.0, (deuda.cobrado or 0) - cobros.subtotal_linea(linea.cantidad, linea.precio_unitario, linea.descuento))
        linea.pagado, linea.venta_id = False, None
        recalcular(deuda)
    db.commit()
    db.refresh(deuda)
    deuda.aviso_cierre = aviso
    return deuda


@router.delete("/{deuda_id}")
def eliminar(deuda_id: int, db: Session = Depends(get_db)):
    """Borra la deuda. Sus cobros (ventas) quedan: esa plata sí entró."""
    deuda = _obtener(db, deuda_id)
    db.query(models.CobroReparto).filter(models.CobroReparto.deuda_id == deuda.id).delete(synchronize_session=False)
    db.delete(deuda)
    db.commit()
    return {"ok": True}
