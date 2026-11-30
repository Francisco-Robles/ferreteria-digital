# Solución Express — sistema del negocio

**SOLUCIÓN EXPRESS** · Pinturería · Ferretería · Electricidad.

Sistema de mostrador del negocio: anotar las ventas del día, consultar y
comparar las listas de precios de los proveedores, ver qué cambió cuando un
proveedor manda lista nueva, y llevar la lista de faltantes a reponer.

- **Backend:** Python + FastAPI + SQLAlchemy
- **Base de datos:** SQLite (archivo `ferreteria.db`, se crea solo)
- **Interfaz:** se abre en una ventana de escritorio (pywebview) y también se puede
  usar desde el celular, en el WiFi del negocio (ver «Usarlo desde el celular»)

> El nombre interno del proyecto sigue siendo `ferreteria-digital` (carpeta, base
> `ferreteria.db`, rutas): solo cambió lo que se ve.

> **No hay control de stock.** El stock se maneja a mano, por fuera del sistema.
> Todos los productos que hay en el sistema pertenecen a la lista de algún proveedor.

## Instalación y uso

```bash
pip install -r requirements.txt
```

```bash
python run.py
```

Esto levanta el servidor por dentro y abre la ventana del programa. Además deja la
app disponible en la red WiFi (puerto 8000) para entrar desde el celular, con PIN.
En la consola se imprime la dirección para el celular (y queda en `DIRECCION.txt`).

| Comando | Para qué |
|---------|----------|
| `python run.py` | Ventana de escritorio + compartido en la red (como siempre, más el celular). |
| `python run.py --servidor` | Solo servidor, sin ventana (la notebook del negocio; ver «Modo servidor»). |
| `python run.py --pin 1234` | Configura el PIN para el celular (4 a 6 números). |
| `python run.py --direccion` | Muestra la dirección y el QR para el celular. |
| `python run.py --crear-acceso` / `--quitar-acceso` | Acceso directo con el logo en el Escritorio y el menú Inicio (ver «Acceso directo»). |

Variables de entorno: `FERRETERIA_RED=0` (no compartir en la red: solo esta PC),
`FERRETERIA_PUERTO=8000` (otro puerto), `FERRETERIA_DB` (otro archivo de base).
Si el puerto 8000 lo usa otro programa, la ventana abre igual pero sin compartir en
la red (lo avisa en la consola y en «📱 Usar en el celular»). Si ya está corriendo
el modo servidor, `python run.py` abre la ventana sobre ese mismo servidor.

> Para verlo en el navegador de la PC: `uvicorn app.main:app --reload` y entrar a http://127.0.0.1:8000

## Acceso directo

Para abrir el programa con doble clic, con el logo, sin entrar a la carpeta: correr
**`crear-acceso-directo.bat` una vez en cada PC** (en esta y en la notebook del negocio;
de nuevo si se mueve la carpeta o se reinstala Python). Crea «Solución Express» en el
**Escritorio** y en el **menú Inicio**. Si ya estaban, los reemplaza. `quitar-acceso-directo.bat`
los saca.

- **Anclarlo a la barra de tareas:** menú Inicio → clic derecho en «Solución Express» →
  *Más* → *Anclar a la barra de tareas*. El botón anclado y la ventana abierta son el mismo,
  con el logo (el acceso y la ventana comparten la identidad `SolucionExpress.Ferreteria`).
- Apunta a `pythonw.exe` (sin la consola negra) de la instalación de Python de ESA PC, con
  `run.py` de la carpeta donde está el programa (las rutas no son fijas) y el ícono
  `frontend/marca/solucion-express.ico` (la X amarilla; se regenera con
  `python marca/generar_icono.py` si cambia la marca).
- **Una sola ventana:** si ya está abierta y se vuelve a hacer doble clic, no abre otra (ni
  otro servidor): trae al frente la que está, aunque esté minimizada. Si el servidor en
  segundo plano ya está corriendo (`servidor.bat`), la ventana se abre sobre ese.
- **Si algo falla al arrancar** (por ejemplo, falta una librería), aparece una ventanita con
  el error («No se pudo abrir Solución Express…») y el detalle queda en `errores.log`, en la
  carpeta del programa. Lo mismo si falla el servidor en segundo plano.

## Usarlo desde el celular

Guía corta para empezar:

1. **En la PC**, abrí el programa como siempre (`python run.py`). La primera vez,
   Windows pregunta si deja que Python use la red: tildá **Redes privadas** y
   aceptá. (Si no apareció el aviso o se rechazó, hacé doble clic en
   `abrir-firewall.bat`: crea el permiso para el puerto 8000.)
2. Entrá a **📱 Usar en el celular** (en el grupo de abajo del menú).
3. En **PIN para entrar desde el celular**, escribí un PIN de 4 a 6 números y
   **Guardar PIN**. Sin PIN, nadie puede entrar desde otro dispositivo.
4. **En el celular** (conectado al **mismo WiFi** que la PC): abrí la cámara y
   escaneá el QR de esa pantalla (o escribí la dirección en Chrome, por ejemplo
   `http://192.168.0.15:8000`).
5. Poné el PIN. Se pide una sola vez: queda recordado en ese celular.
6. En Chrome: menú **⋮ → Agregar a la pantalla principal**. Queda el ícono
   «Sol. Express» con la X amarilla.

Para que ande, la PC tiene que estar **prendida y con el programa abierto** (o con
el modo servidor), y el celular en el mismo WiFi. PC y celular usan la misma base
al mismo tiempo: lo que se carga en uno aparece en el otro al recargar la pantalla.

Si no conecta:
- Revisá que el celular esté en el mismo WiFi (no en datos móviles).
- En Windows, la red WiFi tiene que figurar como **privada** (Configuración → Red e
  Internet → la red → Perfil de red: Privado). Las redes públicas bloquean las conexiones.
- Si la PC tiene varias placas de red, la pantalla muestra otras direcciones posibles: probá esas.

**El PIN.** Desde la misma PC se entra directo, como siempre. Desde otra IP se
pide el PIN una vez y queda recordado (cookie firmada, 400 días). El PIN se
guarda hasheado en la base y solo se cambia desde la PC. Al cambiarlo, los
celulares que ya habían entrado lo tienen que poner de nuevo; «Quitar PIN»
bloquea el acceso desde la red. 5 PIN equivocados seguidos frenan esa IP 1 minuto.

**«Agregar a la pantalla principal» y por qué no es una app instalada.** La app
viaja por HTTP dentro de la red local (no HTTPS), así que Chrome no habilita la
instalación completa ni el modo sin conexión. El acceso directo se crea igual (con
ícono y nombre) y abre la app en Chrome; puede verse la barra de direcciones. No
hay modo offline a propósito: el celular siempre necesita la PC, que es donde
está la base. Si se quiere que abra a pantalla completa como una app: en el
celular, entrar a `chrome://flags`, buscar *Insecure origins treated as secure*,
agregar la dirección (ej. `http://192.168.0.15:8000`), reiniciar Chrome y volver a
agregarla a la pantalla principal (opcional).

**Cómo se ve en el celular.** En pantallas chicas el menú lateral se oculta: abajo
queda una barra fija con lo de todos los días (Inicio, Precios, Faltantes,
Productos, Deudas) y **☰ Más** abre el menú completo (con el mismo separador). Los
campos y botones son grandes (44 px, letra de 16 px para que Android no haga zoom)
y los montos abren el teclado numérico. Los formularios ocupan toda la pantalla
con el botón principal fijo abajo. En la PC se ve exactamente igual que antes.
- **Tablas:** ninguna tiene scroll de costado (ver «Tablas» más abajo). Algunas
  listas largas siguen como tarjetas apiladas en el celular.
- **Inicio:** primero la venta (monto grande, forma de pago, detalle opcional y
  Confirmar); abajo el resumen y las ventas del día. En el celular no se abre el
  teclado solo al entrar.
- **Precios de venta:** pestañas con scroll de costado y la barra «Última
  actualización / Editar» fija arriba. En modo edición se toca un precio, sale el
  teclado numérico y Enter (o «Listo») guarda. En el celular se cambian solo
  los precios (y la nota de la lista). Agregar, mover o borrar filas, columnas
  o bloques se hace desde la PC, porque esos botones al lado de cada precio eran
  fáciles de tocar sin querer.

## Modo servidor (notebook del negocio)

Para una PC que solo va a servir la app (se usa desde el celular): sin ventana,
sin abrir el navegador y consumiendo lo mínimo (uvicorn en `0.0.0.0:8000`, 1
proceso, sin `--reload`, log en «warning»).

- **Arrancar:** doble clic en `servidor.bat`. No queda ninguna ventana abierta
  (corre con `pythonw`). La dirección y el QR para el celular quedan en
  **`DIRECCION.txt`**; los errores y backups, en `servidor.log`.
  Si ya estaba corriendo, no arranca otro. La primera vez, Windows pregunta si
  deja que Python (`pythonw`) use la red: **Redes privadas** (o `abrir-firewall.bat`,
  que abre el puerto 8000 para cualquier programa y alcanza para los dos modos).
- **Detener:** doble clic en `detener-servidor.bat`.
- **Si se cae** (o se cortó la luz): doble clic en `servidor.bat` de nuevo. No se
  pierde nada: cada venta, cobro o cambio se guarda en la base (commit) en el
  momento en que se confirma.
- **PIN:** en la notebook nadie abre la app, así que se configura con
  `python run.py --pin 1234` (o abriendo `http://127.0.0.1:8000` en su navegador →
  📱 Usar en el celular). Si se copia `ferreteria.db` de otra PC, el PIN viene con la base.

**Que arranque solo al prender la notebook** (paso a paso):
1. Doble clic en `instalar-inicio.bat`. Crea un acceso directo «Ferreteria
   servidor» en la carpeta de Inicio de Windows (`shell:startup`) que abre
   `servidor.pyw` con `pythonw`, sin consola.
2. Reiniciá la notebook e iniciá sesión: el servidor arranca solo (tarda unos
   segundos). Fijate `DIRECCION.txt` para la dirección.
3. Para sacarlo: `quitar-inicio.bat` (o borrar el acceso directo de
   `Win + R → shell:startup`).

Alternativa sin iniciar sesión: Programador de tareas → Crear tarea básica →
«Al iniciar el equipo» → Programa: la ruta de `pythonw.exe`, argumentos:
`servidor.pyw`, «Iniciar en»: la carpeta del programa; en Propiedades, tildar
«Ejecutar tanto si el usuario inició sesión como si no».

**Memoria** (medida en esta PC con la base real; Windows, Python 3.12):

| Momento | Memoria del proceso (working set) |
|---------|-----------------------------------|
| En reposo, recién arrancado | ~87 MB |
| Después de 240 ventas desde 2 dispositivos a la vez | ~92 MB |
| Después de importar una lista PDF (Aguaplast) y una Excel (Distribuidora Trebol) | ~122 MB |

pdfplumber, openpyxl, xlrd y los parsers de listas se cargan recién al importar
una lista: arrancar con todo cargado costaba unos 20 MB más (≈102 MB contra
≈81 MB). Después de una importación Python no le devuelve toda la memoria a
Windows; si molesta, reiniciar el servidor la vuelve a ~87 MB.

## Llevar facturas y pagos a otra PC (la notebook del negocio)

Para sumar a la base de la notebook las facturas de proveedores y los pagos cargados en otra PC,
sin reemplazar su base:

1. En la PC donde están: `py -3.12 exportar_facturas.py` → arma `facturas-AAAA-MM-DD.json`
   (solo lee la base; el archivo lleva una verificación para detectar si se dañó al copiarlo).
2. En la notebook, con la versión nueva del programa: detener el servidor
   (`detener-servidor.bat`), copiar el `.json` en la carpeta del programa y doble clic en
   `importar-facturas.bat` (o `py -3.12 importar_facturas.py facturas-AAAA-MM-DD.json`).
   Muestra qué va a importar y pide escribir **IMPORTAR**.

`importar_facturas.py`:
- Solo **agrega** proveedores (si no existen), facturas y pagos. No toca las listas de productos
  (las líneas de las facturas entran como texto), ni ventas, deudas o clientes.
- El proveedor se busca por nombre (sin importar mayúsculas ni acentos); si no está, por el nombre
  sin lo que va entre paréntesis («Aliafor (Jonathan)» → «Aliafor») o por su formato de lista. Si
  no aparece, se crea. Antes de importar dice cuáles crea y cuáles reconoce con otro nombre.
- Cada pago entra con su fecha real y se aplica a las mismas facturas que en la otra PC: cuenta
  en la caja y las métricas de ese día, como un pago cargado a mano con «Fecha del pago». Si ese
  día ya tenía la caja cerrada, avisa antes y el cierre queda desactualizado (hay que volver a cerrarla).
- Si una factura o un pago ya se importó, lo saltea: correrlo dos veces no duplica nada. Si en la
  notebook ya hay una factura igual (mismo proveedor, fecha y total) o un pago igual (mismo
  proveedor, día y monto) cargados a mano, tampoco los duplica (y los pagos van a esa factura).
- Antes de escribir hace una copia de la base en `backups/`. Si algo falla, no queda nada a medias.

## Copias de seguridad automáticas

Al arrancar el programa (ventana o modo servidor) y después una vez por día mientras
sigue abierto, la base se copia a `backups/ferreteria-AAAA-MM-DD.db`. Se usa la API
de backup de SQLite, así que la copia sale bien aunque en ese momento se esté
guardando una venta. Se guardan las últimas 30 (una por día). Para volver a una copia: cerrar el
programa, renombrar `ferreteria.db` y copiar la del día elegido como `ferreteria.db`.

SQLite y dos dispositivos a la vez: cada conexión espera hasta 30 s si otra está
escribiendo (en vez de fallar con «database is locked»). Probado con 6 clientes
cargando ventas al mismo tiempo (PC y red): 240 ventas, ningún error.

## Marca y tema visual

- **Logo:** `frontend/marca/logo.webp`, recortado del flyer (`marca/flyer.jpg`):
  se separaron las letras blancas y la X amarilla del fondo de pintura y se les dio
  un contorno oscuro propio. Va arriba del menú lateral con «Pinturería · Ferretería
  · Electricidad» debajo y, en el celular, en una barra fija arriba (versión
  compacta).
- **Íconos** (favicon, 192, 512 y el de iPhone): la X amarilla del logo sobre negro.
- **Colores** (variables al principio de `styles.css`):
  - base negra y gris muy oscuro;
  - el amarillo de la X (`--accent`) en botones principales, menú activo y resaltados;
  - un cian oscuro (`--accent-2`) en los botones comunes, para que la letra blanca se lea;
  - los colores de pintura (magenta, cian, naranja, violeta, verde) solo como acentos:
    la franja fina de arriba y el borde de cada tarjeta de estadística.

  Los colores con significado no cambian: pagos en rojo, resultado verde o rojo,
  formas de pago, post-its. Contraste medido: el texto apagado sobre las tarjetas da
  6,2 a 7 a 1, y todos los textos superan 4,5 a 1.
- **Inicio:** salpicaduras del flyer oscurecidas en los rincones de arriba a la
  derecha y abajo a la izquierda; las tarjetas van casi opacas. Las demás pantallas,
  sin imagen de fondo.
- **Liviano:** logo y fondos pesan 62 KB en total (WebP). No hay fuentes externas,
  animaciones continuas ni librerías.

## Tablas (sin scroll de costado)

En todas las tablas se ven siempre todas las columnas, en la PC y en el celular, sin
deslizar para el costado. El texto largo (nombre de un producto, detalle de una
venta, nombre de archivo) ocupa varios renglones dentro de su celda; lo corto
(montos, cantidades, fechas, estados) va en una sola línea y los montos nunca se
cortan. En la PC una palabra solo se corta si no entra (por ejemplo un nombre de
archivo sin espacios); en el celular la letra y el relleno son más chicos, los
encabezados largos se abrevian («P. unit.», «P. ant.», «Cobros»), la forma de pago se
abrevia («Transf.», «Crédito»), la hora va en 24 h y los botones de acción se apilan.

- **Precios de venta:** todas las medidas entran en 360 px (Cuplas reducidas de PVC,
  con 6). En el celular no se muestra el «$» (son todos precios) y el nombre de la
  pieza ocupa los renglones que necesite. Ya no hay columna fija ni scroll.
- **Siguen como tarjetas apiladas en el celular**, porque tienen 6 a 9 columnas con
  texto y en 360 px quedarían columnas de 2 o 3 letras de ancho:
  - Productos (7 columnas);
  - Deudas (9);
  - Faltantes (6, con las etiquetas de proveedores);
  - Facturas (8);
  - Historial de pagos (7: con «A qué» y «Aplicado a»);
  - Informes de listas (9).

  Los editores de líneas de deudas, facturas y el carrito de pedidos también son
  tarjetas: son campos para escribir, y con 16 px de letra (para que Android no haga
  zoom) no entran 6 campos en una fila. En la PC todas son tablas, con los campos
  adaptados al ancho.

## Ventas del día

El título es la fecha del día que se ve («Martes 17 de noviembre de 2026», con la
etiqueta «Hoy» si es hoy). Al lado: «← Día anterior», «Día siguiente →» (no se
puede pasar de hoy), «Hoy» (si se está en otro día) y un calendario para saltar a
cualquier fecha. El día queda en la dirección (`#ventas?dia=2026-11-15`), así que
sobrevive a recargar la página, también en el celular. Tocar «Inicio» vuelve a hoy.

En un día anterior se puede anotar una venta que se olvidó: arriba del formulario
aparece «Estás cargando una venta en el …: va a quedar con esa fecha». Se guarda
**un minuto después de la última venta de ese día** (así queda dentro del horario
en que se vendió y aparece primera en la lista de ese día); si ese día no tuvo
ventas, a las **12:00**. Nunca una fecha futura (se usa la fecha de la PC). Editar y
borrar ventas de días anteriores funciona igual que siempre.

**Resumen del día** («Resumen de hoy» si es hoy): solo lo justo, en este orden.
- Total del día (todo lo que entró, cobros de deudas incluidos).
- Ventas (cantidad, sin cobros de deudas).
- Efectivo, Transferencia, Débito y Crédito.
- Pagado hoy a proveedores.
- **Efectivo en caja**: lo que tiene que haber en el cajón (ver «Caja» más abajo).

Si hay ventas sin detalle, abajo aparece una línea chica «N ventas sin detalle».

Los cobros de deudas se registran como ventas «Deuda + cliente», pero no son
clientes comprando: no cuentan para la cantidad de ventas ni para el promedio por
cliente (lo mismo en Métricas). Cada cobro queda marcado (`ventas.es_cobro_deuda`).
La migración marcó los que ya había: los que tienen `deuda_id` o cuya descripción
empieza con «Deuda + ».

**Ver más detalle** (botón del resumen) abre el detalle del día que se está viendo
(en el celular, a pantalla completa). `GET /api/metricas/dia/detalle?dia=AAAA-MM-DD`
muestra:
- **Promedio por cliente** (ticket) con la cantidad de clientes, sin cobros de deudas.
- **Ventas** y **cobros de deudas** por separado (monto y cantidad).
- **Resultado de caja** con la cuenta completa: «Ventas y cobros $X + ingresos varios
  − pagado a proveedores − gastos = $Z», en verde o rojo. Los retiros y los cambios de
  dinero no lo cambian (se explica en pantalla). No es la ganancia real: el sistema no
  sabe cuánto costó lo que se vendió.
- **Efectivo y transferencias del día**: cada concepto (fondo, ventas, ingresos,
  pagos, gastos, retiros, cambios en cada sentido) con su monto y el total.
- **Formas de pago** en % (de todo lo que entró).
- **Comparación** (ventas y ticket, con la variación en %):
  - contra el mismo día de la semana anterior;
  - contra el promedio de ese día de la semana en las últimas 4 semanas. Las semanas
    en que ese día no hubo ventas no cuentan, y se dice cuántas de las 4 se usaron.

  Si no hay con qué comparar, dice «sin datos para comparar».
- **La venta más grande** (monto, hora y detalle) y **la hora con más movimiento**
  (la que tuvo más ventas; si empatan, la de más plata).
- **Ventas sin detalle** pendientes (cuántas y su total).

## 💵 Caja: movimientos y cierre

En el Inicio, debajo del resumen, la tarjeta **Caja** (sigue al día que se está viendo).

**Movimientos de caja** («± Movimiento de caja»): plata que entra o sale y **no es una
venta**. No suman al total vendido, ni a la cantidad de ventas, ni al ticket promedio.
El formulario es rápido: tipo (botones grandes), monto, forma (o sentido) y nota.

| Tipo | Forma | Efectivo en caja | Resultado de caja |
|---|---|---|---|
| Fondo inicial | solo efectivo | suma | no cambia (no es plata nueva) |
| Ingreso vario | efectivo o transferencia | suma (si es efectivo) | suma |
| Gasto (con categoría) | efectivo o transferencia | resta (si es efectivo) | resta |
| Retiro | efectivo o transferencia | resta (si es efectivo) | no cambia |
| Cambio de dinero | «Me dio efectivo, le transferí» / «Me transfirió, le di efectivo» | suma / resta | no cambia |

- **Categorías de gastos** (editables desde el formulario, «Editar categorías»):
  Servicios (luz, gas, internet), Flete, Limpieza, Sueldos, Impuestos, Otro. Una
  categoría ya usada no se borra: se oculta (los gastos viejos la conservan).
- La lista de movimientos del día tiene ✎ editar y 🗑 borrar (con confirmación).
- En un día anterior el movimiento queda con esa fecha (un minuto después del último
  de ese día, o a las 12:00), como las ventas.

**Efectivo en caja** (lo calcula el servidor) =
fondo + ventas en efectivo (con cobros de deudas) + ingresos en efectivo
− pagos a proveedores en efectivo − gastos en efectivo − retiros en efectivo
+ cambios donde entró efectivo − cambios donde salió efectivo.

**Resultado de caja** = ventas + cobros de deudas + ingresos varios − pagos a
proveedores − gastos. Los retiros (plata que sacás vos) y los cambios no lo afectan.

**Cerrar caja** («🔒 Cerrar caja»): muestra el efectivo que tendría que haber (con
«ver la cuenta»), pide el **efectivo contado** y muestra la diferencia al instante
(**sobrante** en verde, **faltante** en rojo, o «justo»). Pide también **cuánto queda en
la caja**: al día siguiente arriba de la tarjeta aparece «¿Abrís con $X de fondo?» y
con un toque se carga como fondo inicial («No» lo esconde). Un cierre por día (esperado,
contado, diferencia, queda, nota, hora); si se vuelve a cerrar, vale el último y el
anterior queda en el historial (Métricas → Cierres de caja).

Tablas `movimientos_caja`, `categorias_gasto` y `cierres_caja` (las crea el programa al
arrancar). API: `GET/POST /api/caja/movimientos` (`?dia=`), `PUT/DELETE
/api/caja/movimientos/{id}`, `GET/POST/PUT/DELETE /api/caja/categorias`,
`GET /api/caja/dia?dia=` (efectivo en caja, desglose, cierre vigente, fondo sugerido),
`GET/POST /api/caja/cierres` (`?desde=&hasta=&todos=true`), `GET /api/caja/umbral?tipo=`.
`/api/metricas/dia` trae `efectivo_en_caja` (y `diferencia_efectivo`, el nombre viejo,
con el mismo valor).

## Sin cargas dobles

- **Botones que guardan** (venta, cobro de deuda, cobro por producto, pago a proveedor,
  movimiento, cierre, importar): mientras guardan quedan deshabilitados y dicen
  «Guardando...»; un segundo toque o Enter no hace nada. Si falla, vuelven a estar
  disponibles para reintentar.
- **Clave de envío**: cada venta, cobro y movimiento lleva una clave única que arma la
  pantalla. Si la misma clave llega dos veces (doble toque, reintento con mala señal),
  se registra una sola vez y se devuelve lo ya registrado. Columna `clave_envio` (única)
  en `ventas` y `movimientos_caja`.
- Al confirmar una venta aparece «Venta de $X registrada ✓» (ya no hay «Deshacer» en ese
  aviso: la venta se corrige o se borra desde la lista del día).
- **Monto inusual** (solo en los movimientos de caja): si un movimiento supera 5 veces el
  promedio de ese tipo en 60 días (mínimo $100.000; con pocos datos, $300.000) se pregunta
  «¿$X? Es bastante más que … ¿Está bien el monto?». `GET /api/caja/umbral?tipo=`. Las
  **ventas ya no preguntan**: una venta de monto alto se guarda directo. (`GET /api/ventas/umbral`
  sigue existiendo, pero la pantalla ya no lo usa.)

## 📌 Avisos del día

Arriba de todo en el Inicio, antes del formulario de venta: notas de un día para el
otro para no olvidarse de algo al abrir («Llamar a Sanitarios Rio por el pedido», «Juan
pasa a buscar la manguera»).

- **Crear:** escribir el aviso, elegir «Para mañana» (por defecto), «Para hoy» u
  «Otro día» (con calendario) y «+ Aviso» o Enter. Hasta 300 caracteres. Nunca para
  un día que ya pasó.
- **Qué se ve:** los avisos no hechos para hoy o días anteriores. Los pendientes de
  días anteriores siguen apareciendo, con una marca «desde el lunes 16», hasta que se
  marcan como hechos. Los de días futuros no aparecen: abajo dice «N avisos
  programados para próximos días», y con un clic se ven, se editan o se borran.
- **Cada post-it** tiene:
  - ✓ hecho: desaparece con una animación y abajo queda «Deshacer» unos segundos;
  - ✎ editar texto y fecha;
  - 🗑 borrar, con confirmación.
- **Ver hechos:** los marcados como hechos en los últimos 30 días, con «↩ Volver a
  pendiente».
- **Sin avisos:** la sección queda chica («Sin avisos para hoy» y el campo para crear uno).
- **En el celular:** también arriba, dos post-its por fila; si hay más de 3, se ven
  los 3 primeros y «Ver los N avisos».
- **Al ver otro día** en el Inicio, la sección no cambia: siempre son los avisos
  pendientes de hoy.

Tabla `avisos` (texto, fecha_para, hecho, creado, hecho_en). La crea sola el
programa al arrancar, como todas las tablas nuevas. API:
- `GET /api/avisos?ver=hoy|programados|hechos`;
- `POST /api/avisos`;
- `PUT /api/avisos/{id}` (texto, fecha, `hecho: true/false`);
- `DELETE /api/avisos/{id}`.

## Métricas

Arriba se elige el período: 7, 30, 60 o 100 días (hasta hoy), este mes o el mes
pasado (queda en la dirección: `#metricas?periodo=30`). Todo se calcula en el
servidor (`GET /api/metricas/analisis?periodo=…`); los gráficos son barras hechas
con CSS, sin librerías (andan sin internet).

- **Resultado de caja = ventas (y cobros de deudas) + ingresos varios − pagos a
  proveedores − gastos.** Los retiros y los cambios de dinero no lo cambian. No es
  la ganancia real: el sistema no sabe cuánto costó lo que se vendió. Se muestra el
  total del período, por día (solo días con algún movimiento) y por semana (lunes a
  domingo). Positivo en verde, negativo en rojo. Una semana que no entra entera en
  el período lleva un `*` y suma solo los días del período.
- **Promedio por día:** total vendido / días con ventas. Los días sin ninguna
  venta (domingos, feriados) no cuentan, y se muestra cuántos días con ventas hubo.
- **Mejor día de la semana:** el PROMEDIO de cada día de la semana (en los días
  con ventas), con el mejor en verde y el peor en rojo.
- **Mejor y peor día** del período (fecha y monto). El peor aparece si hubo más de
  un día con ventas.
- **Promedio por cliente** (ticket promedio) y **cantidad de clientes**, sin cobros
  de deudas.
- **Horas pico:** lo vendido en cada hora (de la primera a la última con ventas)
  dividido por los días con ventas, y entre paréntesis la cantidad promedio de ventas.
- **Formas de pago:** total y % de cada una sobre todo lo que entró (ventas y
  cobros de deudas).
- **Comparación con el período anterior** del mismo largo (los N días anteriores;
  «este mes» contra los mismos días del mes anterior; «mes pasado» contra el mes
  anterior). Muestra ventas, ticket promedio y resultado de caja con la variación en %
  («+12% vs. los 7 días anteriores»). Si el período anterior no tiene datos, dice
  «sin datos para comparar».

- **Gastos por categoría** (barras con monto y %) y **retiros aparte** (no son gastos
  del negocio ni restan del resultado).
- **Cierres de caja** del período: esperado, contado, diferencia (sobrante/faltante),
  lo que quedó, nota y diferencia acumulada. Si un día se cerró más de una vez, vale
  el último (se marca «N cierres»).

Además sigue lo de antes: el resumen de hoy («Efectivo en caja») y la tabla por período (7 / 30 / 60 /
100 días; ahora con los períodos en columnas para que entre en el celular).

## Borrar las ventas de prueba

```bash
python limpiar_ventas_prueba.py --antes-de 2026-11-17
```

Borra las ventas **anteriores** a esa fecha (la fecha es obligatoria). Primero
muestra un resumen sin borrar nada:
- cuántas ventas se borran, por cuánto y entre qué fechas, día por día;
- cuántas quedan, su total y la hora de la primera y la última;
- aparte, los cobros de deudas que hay entre las que se borran y qué le pasa a cada deuda.

Después pide escribir `BORRAR`. Antes de borrar hace un backup en
`backups/ferreteria-antes-de-limpiar-AAAA-MM-DD_HH-MM-SS.db`.

Solo borra ventas. Si una era el cobro de una deuda, el cobro se deshace igual que al
borrar esa venta desde la app: la deuda vuelve a deber ese monto y, si había cobrado
un producto, la línea vuelve a pendiente. Los cobros viejos sin `deuda_id` no tocan
ninguna deuda.

No corre con el programa abierto (puerto 8000 en uso o `servidor.pid` de un
servidor vivo): primero cerrar el programa o ejecutar `detener-servidor.bat`.
Opciones: `--si` (sin confirmación, para tests) y `--db RUTA` (otra base, por
ejemplo una copia para probar).

## Secciones

El menú de la izquierda está en dos grupos, separados por una línea punteada: arriba lo de todos los días y abajo lo de administración.

**De todos los días**

| Sección | Para qué sirve |
|---------|----------------|
| **Ventas (Inicio)** | Arriba, los 📌 avisos del día (ver «Avisos del día»). El día que se ve, con navegación entre días (ver «Ventas del día»). Anotar cada venta con el **monto** y la forma de pago: **Efectivo, Transferencia, Débito, Tarjeta de crédito o Mixto**; *qué se llevó* es opcional y se puede completar después (en la lista del día las ventas sin detalle quedan resaltadas, con «✎ Completar», y el resumen avisa cuántas hay). **Enter confirma la venta** (en «¿Qué se llevó?», en el monto o en los importes del mixto; también el Enter del teclado del celular) y hace exactamente lo mismo que tocar «Confirmar venta»; si falta el monto, Enter lleva a ese campo (o a Efectivo si es mixto) en vez de confirmar. **Shift+Enter** agrega una línea en el detalle. En «Editar venta», Enter guarda los cambios. **Mixto** (dos o más formas): se escribe cuánto va por cada una y el monto es la suma (no se edita); en la lista se ve solo lo que se usó, p. ej. «$5.000 ef. + $3.000 déb.». Cada forma tiene su color. Muestra el resumen del día: total, cantidad de ventas, lo de cada forma de pago, lo pagado a proveedores y la *diferencia de efectivo en caja* (solo efectivo: débito y crédito no entran a la caja); lo demás, en «Ver más detalle». Las ventas se pueden editar o borrar. Montos en pesos enteros. Si se borra una venta «Deuda + cliente», ese cobro se revierte en la deuda (vuelve a deberse y, si era un producto, la línea vuelve a pendiente); a esas ventas se les puede cambiar la forma de pago pero no el monto. |
| **Precios de venta** | Las listas de precios **al público** del negocio (PPN, PVC, Fusion, Sigas, Epoxi, Awaduct), en pestañas, y las que se creen con «+ Nueva lista». Se leen tranquilos en el mostrador y se editan con «✎ Editar». Ver abajo. |
| **Faltantes** | Anotar productos que hay que reponer (el producto es **texto libre**: mientras se escribe no aparece ninguna sugerencia) y a qué proveedor pedirlos (hasta 3): se elige escribiendo parte del nombre (↑ ↓ y Enter) y cada uno queda como etiqueta con ✕. Enter guarda el faltante. Estados: *pendiente* → *ya pedido* → *entregado*; por defecto se ven los pendientes y los ya pedidos. «Ver lo que se le puede pedir a» es un selector de proveedor escribiendo (con «Todos»): muestra solo los faltantes asignados a ese proveedor. Paginado de a 50 (ver «Paginado»). |
| **Productos** | Todas las listas de proveedores juntas: buscar un producto en todas las listas (palabras en cualquier orden, por nombre o marca: **el código no se busca**, ver «Búsqueda de productos») y ver proveedor y precio, filtrar por proveedor y, elegido el proveedor, por **sus** categorías (cada proveedor tiene las suyas, ver «Categorías de cada proveedor»), y **ordenar por precio** (más barato o más caro primero, con el descuento del proveedor aplicado). Paginado de a 100. |
| **Deudas** | Deudas de clientes. Al crearla: cliente (se puede crear ahí mismo), una **nota** corta ("paga el viernes"), lo que se llevó (líneas de texto libre: descripción, precio y cantidad; Tab en la última línea agrega otra y Enter guarda la deuda) y, si hace falta, un monto sin detalle. Con un clic se ve el detalle: se editan la nota y las líneas. **Saldo = total − cobrado**: agregar o quitar productos mueve el total y lo ya cobrado no se toca. **Cobrar**: «Cobrar el total» (el saldo, por defecto: no se escribe nada) u «Otro monto» (parcial, nunca más que el saldo), con las mismas formas de pago que una venta; en Mixto con el total se ve en vivo cuánto *falta cobrar* y cada importe tiene «usar el resto»; no deja confirmar hasta que los importes sumen. **Cobrar un producto**: cada línea tiene su botón «Cobrar» (por su subtotal, descuento incluido; si supera el saldo avisa y no deja); la línea queda tachada con «Cobrado» y la fecha, fija en el editor, y arriba se ve «N de M productos cobrados». «Deshacer cobro» (con confirmación) borra esa venta, resta lo cobrado y la línea vuelve a pendiente. «Guardar productos» nunca toca las líneas cobradas. Todo cobro se registra como venta `Deuda + <cliente>`; un cobro por monto no marca líneas. **Cuánto tardó:** en la lista, las pagadas dicen «Saldada en N días» (o «el mismo día»; la fecha al pasar el mouse) y las pendientes «Hace N días», en rojo si pasan los 30 días. El detalle muestra la fecha de alta, la fecha en que se saldó, los días y los cobros con su fecha. Ver «Deudas: cuánto tarda cada cliente en pagar». |

**Administración**

| Sección | Para qué sirve |
|---------|----------------|
| **Clientes** | Alta, edición y baja de clientes (con contacto). Columnas **Debe** y **Tarda en pagar (promedio)**, ordenables con un clic en el título, y la etiqueta «tarda» para los que conviene pensar antes de fiarles. Tocando un cliente se ve su detalle. Ver «Deudas: cuánto tarda cada cliente en pagar». |
| **Proveedores** | Alta, edición y baja de proveedores. |
| **Pedidos** | Pedidos a proveedores eligiendo productos de su lista, con descuento por producto (%) y sobre el total ($). |
| **Facturas y pagos** | Facturas de proveedores con su detalle (productos, cantidad, precio, descuento % por línea y descuento general en % o en $), editables. Al guardar, los productos que no están en la lista del proveedor se agregan y los que cambiaron de precio se actualizan (se muestra antes de guardar), así la lista de un proveedor sin lista se arma con sus facturas. Pagos en efectivo, transferencia o mixtos (a proveedores no hay débito ni tarjeta de crédito), a una factura o **al proveedor** (ver «Pagos a proveedores»), y cuánto se le debe hoy a cada proveedor y su saldo a favor. Filtro por proveedor escribiendo (con «Todos»): la lista y lo adeudado de arriba son de ese proveedor. Paginado de a 50. |
| **Historial de pagos** | Todos los pagos a proveedores (los cargados en Facturas y pagos), del más nuevo al más viejo, con forma de pago, a qué fue (una factura o «Al proveedor») y a qué facturas se aplicó (y lo que quedó a favor). Filtros por proveedor y fechas, con el total del filtro: cada pago cuenta una vez, por su monto. |
| **Importar listas** | Cargar la lista de un proveedor desde Excel o PDF, con vista previa y barra de progreso. |
| **Informes de listas** | Historial de qué cambió en cada carga de lista: aumentos, bajas, productos nuevos y los que dejaron de figurar. Las facturas que agregan productos o cambian precios en la lista de un proveedor también dejan su informe ("Factura #…", con botón para abrirla). |
| **Métricas** | Por período (7 / 30 / 60 / 100 días, este mes, mes pasado): resultado de caja por día y por semana, promedio por día y por cliente, mejor día de la semana, mejor y peor día, horas pico, formas de pago y comparación con el período anterior. Además, lo de hoy y la tabla por período. Ver «Métricas». |
| **📱 Usar en el celular** | Dirección de la PC en la red (grande) y su código QR para escanear, otras direcciones posibles y el PIN para entrar desde el celular. Ver «Usarlo desde el celular». |

## Búsqueda de productos

En todos los lugares donde se busca un producto escribiendo (Productos, el buscador de
productos de facturas, pedidos y deudas y el filtro del detalle de un informe), cada palabra se busca en el **nombre**, la **marca** y la
subcategoría (el título de sección de la lista, que es parte de la descripción). **El código
no se busca**: nunca se busca un producto por su código y traía cosas que no tenían nada que
ver («2114» encontraba productos de otras listas cuyo código es 2114). Los números se buscan
dentro del nombre como cualquier palabra: «cabezal 2114» encuentra el cabezal y «2114» solo,
los productos cuyo nombre contiene 2114. El código se sigue mostrando donde se mostraba y se
sigue usando por dentro (importación de listas, informe de cambios, facturas).

## Categorías de cada proveedor

Cada proveedor agrupa su lista a su manera (Rivera tiene 246 rubros, Bulones Sur 22 hojas, Mayorista Delta
ninguno), así que **las categorías son de cada proveedor** (`categorias.proveedor_id`): «Tuercas»
de Bulones Sur y «Tuercas» de Rivera son dos categorías distintas. Al importar una lista, sus
categorías se crean dentro de ese proveedor. En **Productos** el filtro de categoría se habilita
al elegir un proveedor y muestra solo las suyas («Sin categorías» si no usa); en el alta o
edición de un producto, las del proveedor elegido (si cambia de proveedor pierde la categoría
del anterior). El servidor no deja asignarle a un producto la categoría de otro proveedor, y al
borrar un proveedor se van sus categorías. `GET /api/categorias?proveedor_id=…`.

Migración (una sola vez, con copia del archivo antes:
`ferreteria.backup-antes-de-categorias-por-proveedor.db`): como SQLite no deja quitar el «nombre
único», se rearma solo la tabla `categorias`. Cada categoría queda del proveedor que más
productos tiene en ella (con el mismo id); para cada otro proveedor que la usaba se crea su
propia copia y sus productos pasan ahí; las que no usaba ningún producto se descartan. Con los
datos reales: 20 nombres estaban compartidos entre dos proveedores → 415 categorías, todas de
un proveedor.

## Deudas que se arman en varios días (fecha por línea)

El cliente se lleva cosas un día y al siguiente agrega más: **cada línea de la deuda tiene su
fecha** (`items_producto.fecha`). Al agregar una línea es hoy por defecto y se puede cambiar a un
día anterior (nunca al futuro), también al cargar una deuda anterior al sistema. En «Nueva deuda»,
la fecha de arriba es la de las líneas nuevas y la del importe sin detalle (al cambiarla, las
líneas que tenían la anterior pasan a la nueva).

- El **importe sin detalle** («me debe $5000») es una línea más, «Sin detalle», con su fecha. El
  total de la deuda es siempre la suma de sus líneas. Corregir el saldo a mano (API) agrega una
  línea «Ajuste de saldo» con la diferencia.
- La **fecha de la deuda** es la de su línea más vieja (se calcula sola): de ahí salen la
  antigüedad («Hace N días») y el «tardó N días en pagar». Cambiar la fecha de toda la deuda solo
  se puede si todas sus líneas son del mismo día (las mueve a todas); si no, se cambia en cada línea.
- En el **detalle**, las líneas agrupadas por día («Martes 17/11», «Miércoles 18/11»…) con el
  subtotal de cada día.
- Migración (una sola vez): las líneas que ya había tomaron la fecha de su deuda y lo que el total
  tenía de más que las líneas pasó a una línea «Sin detalle» con esa fecha. Los totales no cambian.

## Facturas: lo que se le debe a cada proveedor y el descuento general

**Lo que se le debe a cada proveedor** (arriba de Facturas y pagos), pensado para 30 proveedores
o más:

- El **total adeudado** grande arriba (y el saldo a favor total, si hay).
- Debajo, una **tabla compacta** ordenada de mayor a menor deuda: Proveedor · Fact. pend. ·
  A favor (la columna aparece solo si alguno de los que se ven tiene) · **Debe** (a la derecha, en
  negrita) · «Pagar». Debajo de cada nombre, una **barrita** con su deuda comparada con la mayor:
  de un vistazo se ve a quién se le debe más, sin leer cada número.
- Se ven los **10 que más se deben** y «Ver todos (N)» despliega el resto.
- **Clic en el nombre** filtra la lista de facturas por ese proveedor (el mismo filtro de abajo);
  «ver todos los proveedores» lo saca.
- En el celular, un renglón por proveedor: nombre (con sus facturas pendientes) a la izquierda,
  monto a la derecha y el botón Pagar chico. Sin scroll de costado en PC ni en 360 px.

**Descuento general de la factura en % o en $**: al lado del descuento, un selector «% / $» (por
defecto %). En % se calcula sobre el subtotal de la factura (después del descuento de cada línea)
y se ve cuántos pesos son («10% = $12.500»); si cambian las líneas, se recalcula solo. Se guardan
`descuento_tipo` y `descuento_valor` (lo que se escribió) y `descuento` sigue siendo el importe en
pesos que resulta. Sin líneas (total a mano) no hay descuento general. Los totales, el saldo, el
estado y los pagos aplicados se reacomodan como con cualquier cambio de la factura. Migración: las
facturas que ya había quedan en «$» con el importe que tenían (su total no cambia). La API sigue
aceptando solo `descuento` (en pesos) si no viene el tipo.

## Pagos a proveedores: a una factura o al proveedor

A algunos proveedores se les paga factura por factura y a otros «a cuenta». Los dos:

- **«+ Pago»** en una factura (como siempre) o **«💸 Pagar a proveedor»** (arriba, o «Pagar» en la
  tarjeta de cada proveedor): proveedor, monto, forma de pago y fecha, sin elegir factura.
- **Imputación** (`app/services/imputacion.py`): un pago al proveedor se aplica a sus facturas
  pendientes de la **más vieja a la más nueva** (por fecha de emisión) hasta agotar el monto. Un
  pago a una factura que supera su saldo la cubre y **el sobrante sigue igual que un pago al
  proveedor** (factura de $200.000, pago de $250.000 → esa queda pagada y $50.000 van a la
  pendiente más vieja). Antes de guardar se ve cómo se va a aplicar.
- Si sobra y no hay más pendientes, queda como **saldo a favor** del proveedor, que se aplica solo
  a las próximas facturas que se carguen. Un proveedor nunca tiene a la vez saldo a favor y
  facturas pendientes.
- **Modelo**: `pagos.proveedor_id` (obligatorio) y `factura_id` opcional; tabla
  `aplicaciones_pago` (pago, factura, monto aplicado). Lo pagado y el estado de cada factura
  (pendiente / parcial / pagada) salen de lo aplicado.
- **Borrar o editar un pago** deshace sus aplicaciones y las rehace (con el monto nuevo). Si se le
  baja el total a una factura, lo de más vuelve a su pago (pasa a otras facturas o queda a favor);
  si se le sube, la cubre el saldo a favor. **Borrar una factura no borra sus pagos** (la plata
  salió igual): lo aplicado pasa a otras pendientes o queda a favor.
- **Se muestra**: en cada factura, cuánto se le aplicó y de qué pagos («de un pago de $X»,
  «pago al proveedor», «sobrante del pago a la factura #N»); en cada pago (también en Historial
  de pagos), a qué facturas se aplicó; y el saldo a favor de cada proveedor junto a lo que se le debe.
- La **caja, las métricas y el historial** cuentan cada pago una sola vez, por su monto real.
- **Migración** (una sola vez, marca `pagos_imputados` en `ajustes`): cada pago viejo toma el
  proveedor de su factura y se aplica a ella; si alguno superaba lo que le faltaba, el excedente
  se imputa con la misma regla. Los montos no cambian.
- API: `POST /api/pagos` con `factura_id` o `proveedor_id`; `GET /api/pagos/simular?monto=…&proveedor_id=…`
  (o `factura_id`) para ver cómo se aplicaría sin guardar; `GET /api/facturas/deuda-por-proveedor`
  trae `saldo_a_favor`.

## Paginado (Facturas y Faltantes)

De a **50 por página**, paginado en el servidor y respetando los filtros, con «‹ Anterior ·
Página N de M · Siguiente ›» y el total de registros. Los totales de arriba (lo adeudado, el saldo
a favor, la cantidad de faltantes por estado) son de **todo lo filtrado**, no solo de la página.
API: `GET /api/facturas/listado` (filtros `proveedor_id`, `estado`: pendiente / parcial / pagada /
con_saldo) y `GET /api/faltantes/listado` (`proveedor_id`, `estado`, `ocultar_entregados`), con
`pagina` y `por_pagina`. Las listas completas (`GET /api/facturas`, `GET /api/faltantes`) siguen.

## Enter y Esc en todos los formularios

Una sola función para toda la app (`enterEnFormulario` en `frontend/app.js`), no una por formulario:

- **Enter** en cualquier campo hace lo mismo que el botón principal de su formulario o ventana
  (Guardar / Confirmar / Cobrar / Registrar…): deudas, cobros, pagos, pagar a proveedor, facturas,
  movimientos y cierre de caja, faltantes, clientes, proveedores, avisos, precios, PIN, etc.
- Si falta un dato obligatorio (los marcados con *), no guarda: lleva el foco a ese campo y lo dice.
- En un texto de varias líneas, **Shift+Enter** agrega una línea.
- En los formularios con líneas de productos (deudas, facturas, pedidos), Enter guarda el formulario
  completo; para agregar una línea están «+ Línea» y Tab desde el último campo.
- Enter **nunca** confirma un borrado (hay que tocar el botón; tampoco escribiendo el nombre para
  borrar una lista de precios). **Esc** cierra la ventana sin guardar.
- Anda con el Enter del teclado del celular (que dice «Listo»).
- Lo que tiene su propio Enter lo sigue teniendo: elegir de una lista (cliente, proveedores, producto
  de la lista del proveedor) y el editor de una celda de precios de venta.
- Cómo se marca: en una ventana, el botón principal se reconoce solo (o con `data-principal`); en
  una pantalla, el bloque lleva `data-form` y su botón `data-principal`.

## Deudas: buscador y cliente nuevo al cargar la deuda

- **Buscar cliente…** arriba de la lista de Deudas: filtra mientras escribís por nombre del
  cliente o por trabajo / a nombre de, sin importar mayúsculas ni acentos («jose perez» encuentra
  «José Pérez»; varias palabras: tienen que estar todas, «gomez playa» = la deuda «Casa de la
  playa» de María Gómez). Se combina con los filtros de cliente y trabajo, y el saldo pendiente
  de arriba es el de lo filtrado. Escape borra la búsqueda. API: `GET /api/deudas?q=...`.
- En **Nueva deuda**, el cliente se escribe en un campo con buscador (el mismo componente que el
  selector de proveedores de Faltantes, en modo de una sola selección): se filtra mientras
  escribís, se elige con ↑ ↓ y Enter o con clic/toque. El orden es: el que tiene ese mismo
  nombre, después los de **nombre parecido** (sin acentos, palabras en otro orden o una o dos
  letras distintas, marcados «¿es este?»), después los que contienen lo escrito y, al final,
  **«+ Cliente nuevo: «…»»** (solo si no hay uno con ese mismo nombre).
- Si lo escrito es un cliente nuevo aparece un recuadro «Cliente nuevo» con el **contacto
  (opcional)** y, si hay clientes parecidos, botones «Usar «Juan Pérez»» para no duplicarlo.
  No hace falta elegir de la lista: si el nombre escrito es igual a uno que existe (sin importar
  mayúsculas ni acentos) se usa ese.
- Al tocar **Guardar deuda** (o **Guardar y cargar otra**), el cliente nuevo y la deuda se
  guardan **juntos, en una sola operación**: `POST /api/deudas` acepta `cliente_id` o
  `cliente_nombre` (+ `cliente_contacto`). Si algo de la deuda está mal (fecha futura, línea
  vacía, monto negativo…), no se guarda nada: no queda un cliente suelto. Si ya hay un cliente
  con ese nombre escrito de otra forma («ruben ORTIZ» = «Rubén Ortiz»), se usa ese en vez de
  crear otro.

## Deudas por trabajo («a nombre de»)

Un cliente puede fiar para distintos trabajos u obras: el mismo Pérez saca cosas a nombre de
«Juancito» y a nombre de «Pepito». Cada deuda tiene un campo opcional **Trabajo / a nombre de**
(`deudas.trabajo`), al crearla y en su detalle, con autocompletado de los trabajos que ese
cliente ya usó. Si se escribe igual a uno existente sin importar mayúsculas ni acentos
(«juáncito»), se guarda como ya estaba escrito, para no tener el mismo trabajo de tres formas.

- **Lista de Deudas**: «Pérez · Juancito», con filtros por **cliente** y por **trabajo**
  (incluye «Sin trabajo») y el saldo pendiente de lo filtrado.
- **Detalle del cliente**: el saldo total y **por trabajo** (cuánto debe por Juancito y cuánto
  por Pepito), y el historial con el trabajo de cada deuda.
- **Cobrar todo un trabajo** («Cobrar todo» en el detalle del cliente): una sola forma de pago
  y **una sola venta** «Deuda + Pérez (Juancito)», repartida entre las deudas abiertas de ese
  trabajo, de la más vieja a la más nueva (con un monto menor, salda primero las más viejas).
  Lo que fue a cada deuda queda en `cobros_repartidos`: en el detalle de cada deuda aparece
  como «parte del cobro de un trabajo». Borrar esa venta revierte el cobro en todas las deudas
  que tocó; no se le puede cambiar el monto. `POST /api/deudas/cobrar-trabajo`,
  `GET /api/deudas/trabajos?cliente_id=…`.
- «Cuánto tarda en pagar» sigue siendo por cliente.

## Fechas editables (algo que pasó otro día)

Se puede registrar con su fecha real algo que pasó otro día (nunca en el futuro). Cuenta en la
caja, el resumen, el historial y las métricas **del día elegido**, no del día en que se cargó:

- **Pagos a proveedores**: fecha (y hora opcional) al registrarlo; en el Historial de pagos y en
  el detalle de la factura, ✎ para corregir el monto, la forma o el día (o borrarlo).
  `PUT /api/pagos/{id}`.
- **Cobros de deudas** (total, parcial, por producto y por trabajo): «Fecha del cobro» y hora; la
  venta «Deuda + cliente» queda con esa fecha. No puede ser anterior a la deuda. Si con ese cobro
  la deuda queda saldada, se salda ese día (para el «tardó N días»).
- **Movimientos de caja**: fecha y hora en el formulario (también al editarlos).
- **Deudas**: la fecha en que se la llevó, al crearla y en el detalle.

Sin hora: hoy es «ahora»; un día anterior queda un minuto después de lo último cargado ese día
(o a las 12:00). Cada venta, pago, movimiento y deuda guarda además, aparte y solo,
**cuándo se cargó** (`registrada_en`); la migración lo completó con la fecha que ya tenían. Se
ve como «cargado el …» cuando es otro día.

**Cierre desactualizado**: si se carga, cambia o borra algo de un día que ya tiene la caja
cerrada, avisa («La caja del 18/11 ya estaba cerrada: el cierre quedó desactualizado…») y el
cierre queda marcado **desactualizado** en el Inicio y en el historial de cierres
(`cierres_caja.desactualizado`), hasta que se vuelva a cerrar.

## Deudas anteriores al sistema (las del cuaderno)

Al crear una deuda, tildar **Deuda anterior al sistema**: se carga con su **fecha original**
(obligatoria) y el **saldo que debe hoy**, con o sin detalle de productos. Lo que el cliente pagó
antes **no** se registra como venta (no pasó por este sistema y no suma a las ventas de ningún
día). Quedan marcadas (`deudas.anterior_al_sistema`) con una etiqueta en su detalle y en el
historial del cliente. Al saldarse, el «tardó N días» se cuenta desde la fecha original.
**Guardar y cargar otra** guarda y deja el formulario listo para la siguiente (con el mismo
tilde), para pasar muchas seguidas.

## Deudas: cuánto tarda cada cliente en pagar

Cada deuda guarda **la fecha en que quedó saldada** (`deudas.fecha_saldada`): se pone cuando el
saldo llega a 0 (por un cobro total, parcial o de un producto, o al marcarla pagada) y se borra
si vuelve a tener saldo (deshacer un cobro, borrar la venta de un cobro, agregarle productos).
**Fecha de la deuda**: al anotarla se elige el día que se la llevó (hoy por defecto; nunca
futuro), por si se anota después; en el detalle se puede corregir («Fecha de la deuda», se
guarda al elegirla), pero nunca a un día posterior a su primer cobro. Un día anterior queda a
las 12:00. **Días que tardó** = de la fecha de la deuda a la fecha en que se saldó, en días corridos
(«el mismo día» si es 0). Para las deudas que ya estaban pagadas, la migración tomó la fecha
del último cobro vinculado (la venta del cobro); si no hay ninguno, queda «sin dato».

**Detalle del cliente** (tocar un cliente en Clientes), calculado en el servidor
(`GET /api/clientes/{id}/detalle`):
- **Lo que debe hoy**: saldo pendiente, cuántas deudas abiertas y la antigüedad de la más vieja.
- **Cuánto tarda en pagar**: promedio y máximo de días, y cuántas pagó en una semana (hasta 7
  días), en un mes (8 a 30) y en más de un mes. Solo deudas saldadas con fecha; con menos de 2,
  avisa que hay pocos datos.
- **Totales**: cuánto se le fió, cuánto pagó, cuántos cobros y cuántas deudas pagó en partes
  (2 cobros o más).
- **Historial de deudas** (fecha, total, estado y días), cada una abre su detalle.
- **Compras a su nombre**: ventas con ese cliente (sin contar los cobros de deudas).

**Lista de Clientes** (`GET /api/clientes/resumen`): columnas *Debe* y *Tarda en pagar
(promedio)*, ordenables (la primera vez de mayor a menor; «sin datos» siempre al final). La
etiqueta «tarda» marca a quien tarda en promedio más de **30 días** o tiene una deuda abierta
de más de 30 días; el umbral está en un solo lugar: `DIAS_ALERTA` en `app/services/clientes.py`
(también lo usa la lista de Deudas para resaltar las viejas).

## Precios de venta (listas al público)

Son las listas **propias del negocio**, con el precio final al público. No tienen nada que
ver con las listas de los proveedores (esas no se tocan).

Cada lista tiene **bloques** (tablas: Accesorios, Reducciones, Caños, Varios...). Cada bloque
tiene **columnas** (las medidas: ½, ¾, 40, 50, "25 x 20", "largo"...) y **filas** (las piezas:
Codo HH, Cupla...). Un bloque *simple* (cosas sueltas con un solo precio) es un bloque con
una sola columna "Precio"; el bloque **Varios** es eso, para lo que no entra en ninguna tabla.

- **Celda vacía ("—")** = esa medida no existe. **Precio 0 ("a definir")** = falta poner el precio.
- **Modo lectura** por defecto, para no cambiar un precio sin querer atendiendo. **✎ Editar** habilita:
  - precios: clic en la celda; *Enter* guarda y baja, *Tab* / *Shift+Tab* pasan a la celda de al lado,
    *Esc* cancela. Se aceptan `1700`, `1.700` y `1700,50`; borrar el número deja la medida como
    "no existe". Se guarda solo (aparece "✓ guardado" y cambia "Actualizada");
  - filas: agregar, renombrar, nota, subir/bajar (↑ ↓) y borrar;
  - columnas: agregar (ej. sumar el 160), renombrar y borrar;
  - bloques: nuevo (tabla con columnas o simple), renombrar, subir/bajar y borrar; "Varios" con un clic;
  - notas de una fila o de una celda (📝; en lectura se ven con un `*`).
  - Borrar siempre pide confirmación y dice cuántos precios se pierden.
- **Arriba de cada lista**, siempre a la vista aunque se baje: la fecha y hora de la última
  actualización y el botón **✎ Editar**.
- **+ Nueva lista** (al final de las pestañas): pide el nombre (obligatorio y sin repetir otra
  lista, sin importar mayúsculas ni tildes: «Fusión» = «fusion») y la crea vacía, seleccionada,
  con los botones para crear el primer bloque o el bloque «Varios».
- **🗑 Borrar lista** está siempre a la vista, al lado de «✎ Editar». Una lista **vacía** se
  borra con una confirmación común («¿Borrar la lista «X»? Está vacía…»); una **con precios**
  pide además **escribir el nombre de la lista** y avisa cuántos bloques y precios se pierden
  (el servidor también exige el nombre).
- **En modo edición, la lista entera**: ✎ Renombrar (mismo control de nombre) y ← → para
  cambiarla de lugar entre las pestañas.

API: `POST /api/precios-venta` (crear), `PUT /api/precios-venta/{id}` (renombrar, nota),
`POST /api/precios-venta/{id}/mover` (`{"direccion": "izquierda" | "derecha"}`, devuelve las
listas en su orden nuevo) y `DELETE /api/precios-venta/{id}?confirmar=<nombre>`.

### Carga inicial y cómo sumar una lista nueva

```bash
python seed_precios_venta.py
```

Lee los Excel de `listas-negocio/` con un **mapeo explícito de celdas** (en `MAPEOS`, dentro del
script) y no adivina nada. Es idempotente: una lista que ya tiene datos no se vuelve a cargar.
Al terminar muestra cuántos precios cargó por lista y todas las correcciones que hizo.

**No duplica ni pisa listas hechas a mano.** Las listas que crea el script quedan marcadas con su
nombre de origen (`listas_precios.clave_seed`; la migración marcó las 6 que ya había), así que las
reconoce aunque se les cambie el nombre desde la pantalla. Las creadas con «+ Nueva lista» no
tienen marca y el script nunca las toca: si una se llama igual que una del script, avisa y la
saltea. Una lista del script que se borró desde la pantalla queda anotada (`ajustes`) y no se
vuelve a crear. `--agregar-a` acepta el nombre de origen o el actual.

Las 6 listas ya están cargadas (Awaduct se sumó con `--agregar-a Awaduct`). Para sumar una lista nueva:

1. Copiá el Excel a `listas-negocio/`.
2. En `seed_precios_venta.py`, agregá su entrada en `MAPEOS` copiando una existente:
   `Bloque("Accesorios", "B2:F2", ["A3:F10"], encabezado="Diámetro (mm)")` = títulos de columnas
   en B2:F2 y filas en A3:F10 (la columna A es el nombre, el resto los precios). Para filas con
   nombre propio o precios sueltos: `Fila("Tapa larga", {"110": "G10"})`. Títulos de columna que
   están en celdas sueltas (no contiguas): `[Celda("B16"), Celda("D16")]`. Errores evidentes del
   original van en `correcciones={"texto original": "texto corregido"}`. Agregá también su nombre
   en `LISTAS_SEED` (`app/services/precios_venta.py`), en el orden de la pestaña (el mapeo de
   Awaduct sirve de ejemplo completo). Si la lista ya la creaste a mano con «+ Nueva lista», el
   script no la toca: cargala a mano o borrala y corré el script.
3. Corré el script. Si en esa lista ya cargaste cosas a mano (ej. un "Varios"), usá
   `python seed_precios_venta.py --agregar-a <Lista>`: agrega los bloques del Excel cuyo título
   todavía no esté en la lista y no toca los demás. Correrlo dos veces no duplica nada.

## Importación de listas e informes de cambios

En **Importar listas** se elige el proveedor y la pantalla muestra, bien visible, **qué
archivo se espera** («Bulones Sur · Excel (.xlsx) · hojas por rubro…»). Se sube la
lista y se **previsualiza** antes de guardar nada.

### Un formato por proveedor (obligatorio)

Cada proveedor tiene **un único formato de lista**, elegido en su ficha (Proveedores →
✎ → *Formato de lista*). **Sin formato no se importa**: «Primero elegí el formato de
lista de <proveedor> en su ficha». En la pantalla de importar ya no se elige formato.
Los formatos (*parsers*) están en `app/services/parsers/`:

| Formato | Proveedor | Qué lee |
|---|---|---|
| `pinturas_arco` | Pinturas Arco | Excel con dos bloques Código/Producto/Precio lado a lado |
| `trebol` | Distribuidora Trebol | Excel por secciones (ALIAFOR, HAMILTON, ...); la sección va como marca o categoría |
| `electro_andina` | Electro Andina | `.xls` viejo, hoja PRECIO POR ARTICULO, precio de la columna LISTA +IVA |
| `aguaplast` | Aguaplast | PDF: descripción ……… $ precio, con títulos de sección |
| `catalogo_rivera` | Catálogo Rivera | Catálogo PDF de 72 páginas; lee por posición de los caracteres |
| `ferretera_centro` | Ferretera Centro | PDF sábana de 225 páginas CÓDIGO / TÍTULO / PRECIO LISTA; precios `$ 1,217` (coma de miles); marca por "®" |
| `plasticos_meridiano` | Plásticos Meridiano | Excel con una hoja por rubro (se ignora INDICE); secciones con CÓDIGO / DESCRIPCIÓN / UNIDAD MED. / PRECIO |
| `sanitarios_rio` | Sanitarios Rio (o "Sanitarios Rio") | PDF de ~190 páginas con tablas chicas en dos columnas; nombre = título de la tabla + medida. **Precio sugerido de venta** |
| `pinturas_faro` | Pinturas Faro | PDF en matriz producto × tamaño (1Lt, 4Lts...): una variante por precio; precios `$ 4,222.00` |
| `adhesivos_cima` | Adhesivos Cima (Cima Plus, Cima Pro) | PDF Código / Descripción / Medida / Bulto / 3 precios / CodBarra. **Precio sugerido de venta** |
| `bulones_sur` | Bulones Sur | Excel con una hoja por rubro; **la unidad del precio cambia por hoja** (x 100 u, kg, unidad) y se guarda en cada producto. Precio de lista + descuento %. El código se repite entre hojas: se identifica con código + categoría |
| `distri_luna` | Distri Luna | Excel con nombre (B) y precio (C); filas sin precio = título de sección (categoría). Sin códigos |
| `mayorista_delta` | Mayorista Delta | PDF «CODIGO DESCRIPCION MARCA PRECIO VENTA», un producto por línea |
| `distri_sol` | Distri Sol | Excel sábana: Referencia interna / Nombre / Marca / Precio de venta con impuestos (fila 1) |
| `distri_lima` | Distri Lima | PDF «CATALOGO DE ARTICULOS», Descripción / Marca / Precio |

Mayorista Delta, Distri Sol y Distri Lima se leen con la misma lógica de siempre (el lector genérico,
sin cambios en lo que sale); lo nuevo es que tienen formato propio con su firma. **El
lector genérico ya no se puede asignar ni usar para importar**: queda como motor
interno de esos tres y para probar archivos al armar un formato nuevo.

Al actualizar, una migración (una sola vez) les asignó formato a los proveedores que
no tenían, según su nombre, solo si ese formato tiene firma. Los que no tienen lista
(Aberturas Rivera, Gasolero, etc.) quedaron **sin formato** y figuran así en Proveedores.

### Firma del archivo

Cada formato declara su **firma** (`Firma` en `base.py`): tipo de archivo (pdf / xlsx /
xls), títulos de columna y en qué fila, hojas que tienen que estar, textos fijos y una
cantidad mínima de productos. Se controla **en la previsualización y otra vez al
importar** (el servidor no confía en que hubo previsualización), en `parsers/firma.py`:

- El tipo se mira **por el contenido**, no por la extensión: un PDF renombrado `.xlsx`
  se rechaza («Este archivo es un PDF (aunque se llame «x.xlsx») y la lista de Distri Sol se
  carga en Excel (.xlsx).»).
- Si no aparecen los títulos/hojas/textos: «Este archivo no tiene el formato de la lista
  de X: no encontré … ¿Es la lista de otro proveedor?».
- Pocos productos reconocidos: «El archivo parece la lista de X, pero solo reconocí N
  productos (se esperan al menos M)».
- Archivo vacío, dañado o protegido con contraseña: mensaje claro, sin cortar la barra
  de progreso y sin guardar nada.

No hay «importar igual»: si no cumple la firma, no entra. Cada lista real pasa solo la
firma de su formato (lo verifica `python test_parsers.py --reales`).

### Coincidencia con la lista actual

La previsualización dice qué % de los productos del archivo ya están en la lista
actual del proveedor (por código o nombre normalizado; código + categoría en Bulones Sur).
Si es **menor al 20%**, aparece un aviso grande en rojo («¿No será la lista de otro
proveedor?») y para importar hay que tildar «Revisé el archivo y confirmo que es la lista
de X». El servidor también lo exige (`confirmar_coincidencia`). La primera carga de un
proveedor no se compara.

### Deshacer una importación

Cada importación guarda qué productos creó y cómo estaban los que modificó (tabla
`importacion_productos`). En el resultado de la importación y en el informe aparece
**«↩ Deshacer esta importación»** (con confirmación):

- borra los productos que creó y devuelve los modificados a como estaban;
- los productos creados que ya se usaron en un pedido, factura o deuda **no se borran**
  (se avisa cuáles);
- solo se puede deshacer **la última** importación de cada proveedor;
- el informe queda marcado «deshecho». Las importaciones de antes de este cambio no
  guardaban lo necesario y no se pueden deshacer.

`POST /api/informes/{id}/deshacer`.

Los precios se guardan **tal cual vienen** en la lista (ya traen el IVA). Si la lista
dice a qué cantidad corresponde el precio (por ciento, por kg, por caja...), se
guarda en `unidad` y se muestra junto al precio.

**Excepción — Sanitarios Rio y Adhesivos Cima:** de esas listas se carga el **precio sugerido de
venta** (Adhesivos Cima trae además "Comercio S/IVA" y "Sugerido ONLINE", que no se usan).
Está escrito en la descripción del formato, que se ve en pantalla al importar. La
ganancia del día no cambia (sale de las ventas, no del precio de los productos); lo
que sí: al armar un **pedido a esos proveedores**, el precio unitario que se propone
es el de la lista, o sea el sugerido de venta, y hay que corregirlo a mano.

**Formato de los números:** casi todas las listas usan formato argentino (`1.234,56`).
Ferretera Centro y Pinturas Faro usan coma de miles y punto decimal (`$ 1,217` = 1217, `$ 4,222.00` = 4222).
Cada parser lo declara en `CONFIG["formato_numeros"]` (`"ar"` o `"us"`) y convierte con
`base.precio_de(valor, formato)` (`a_float` para "ar", `a_float_us` para "us").

### Filas para revisar

La previsualización separa las filas **dudosas** y las muestra aparte (nunca se
descartan en silencio):

- sin precio (precio 0 o vacío),
- nombre vacío, muy corto o sin letras,
- código raro (muy largo, con símbolos, que parece un precio),
- código repetido con otro nombre o con otro precio,
- lo que el propio parser no pudo emparejar (por ejemplo, un nombre sin precio en su renglón).

Al importar se guardan las válidas; las dudosas solo si se tilda *Importar también
las filas para revisar* (las que no tienen nombre no se importan nunca). Las filas
repetidas exactamente iguales se cuentan aparte y se usa una sola.

### Informe de cambios

Si el proveedor **ya tenía una lista cargada**, la nueva la actualiza y se guarda un informe:

- **Aumentos** y **bajas** de precio (con precio anterior, nuevo y % de variación),
- **productos nuevos**,
- **productos que ya no figuran** en la lista nueva (se informan, *no* se borran),
- cuántos quedaron **sin cambios**.

Los productos se emparejan por **código** y, si no tienen, por **nombre**. En las listas donde el
mismo código aparece en categorías distintas con productos distintos (Bulones Sur), el formato
lo declara (`codigo_por_categoria=True` en su `Parser`) y se empareja por código + categoría: así
esos productos no se pisan ni se fusionan, y la previsualización no los marca como repetidos.

### Cómo sumar el formato de un proveedor nuevo

1. Copiá `app/services/parsers/_plantilla.py` a `app/services/parsers/<proveedor>.py`
   (sin `_` adelante: los que empiezan con `_` no se registran).
2. Ajustá `CONFIG` (hoja, títulos de columnas, etc.) y la función `parsear()`. Tiene que
   devolver una lista de `fila(nombre, precio, codigo=..., marca=..., categoria=...,
   unidad=..., origen="fila 12")`. Las herramientas comunes están en `base.py`:
   `leer_hoja()` / `leer_hojas()` (leen `.xlsx` y `.xls`), `buscar_encabezado()`,
   `precio_de(valor, "ar" | "us")`, `titulo()`, y para PDF `paginas_pdf()` (lee página por
   página, con varios procesos si el archivo es largo) y `renglones_de_palabras()`.
   Si el PDF tiene columnas o textos que se pisan, conviene leer por posición (x, y) de
   las palabras o letras en vez del texto plano: ver `ferretera_centro.py`, `sanitarios_rio.py` o `pinturas_faro.py`.
3. Renombrá `PARSER_DE_EJEMPLO` a `PARSER` y completá `clave`, `nombre`, `alias` y la
   **`firma`** (`Firma(tipo=..., archivo="lo que se muestra", encabezado=..., fila=...,
   hojas=..., textos=..., min_productos=...)`). Sin firma el formato no aparece para
   elegir. Se registra solo; después se elige en la ficha del proveedor.
4. No filtres filas dudosas: devolvelas igual (si sabés que algo está mal, pasalo en
   `duda="..."`). La validación común las separa.
5. Probalo con la previsualización y sumá un test chico en `test_parsers.py`
   (hay ejemplos de Excel armados en memoria y de PDF con caracteres de mentira), y la
   lista real a `MATRIZ` para comprobar que pasa solo su firma.

La configuración (hoja, columnas, sinónimos de marca...) está en el código de cada
parser y no en una tabla: va atada a cómo está armado el archivo de ese proveedor,
y cuando el proveedor cambia el formato hay que tocar el parser de todos modos. Lo
que sí se elige desde la pantalla es qué formato le toca a cada proveedor.

## Tests

```bash
python smoke_test.py
```

```bash
python test_parsers.py
```

Corren sobre una base temporal propia (nunca tocan `ferreteria.db`). La variable de
entorno `FERRETERIA_DB` permite apuntar la app a otro archivo de base.
El smoke test también prueba el acceso desde el celular: entra como si fuera
127.0.0.1 (la PC) o una IP de la red (sin PIN bloqueado, PIN, cookie, límite de
intentos, cambio de PIN), ventas simultáneas, la dirección con QR, los backups y que
el arranque no cargue las librerías de importación. Y las ventas por día (fecha
opcional, nunca futura), los cobros de deudas aparte, su migración, las métricas
de un período con datos armados a mano (incluye un día negativo y días sin
ventas) y `limpiar_ventas_prueba.py` (resumen, cancelar, borrar, backup, deudas,
programa abierto). También el detalle del día con datos armados (comparación con la
semana anterior y las últimas 4, día sin ventas) y los avisos (para mañana: no
aparece hoy y sí mañana; pendiente que sigue apareciendo; hecho y deshacer; editar
fecha; borrar).
Y lo de esta tanda: búsqueda sin código (el caso «2114»), crear / renombrar / mover / borrar
una lista de precios de venta sin nombre repetido (y que el seed no la duplique ni la pise),
deuda saldada en partes (fecha y días), que vuelve a pendiente al deshacer un cobro, al
agregarle productos o al deshacer el cobro de un producto, la migración que completa la fecha
de las deudas viejas, y el detalle de clientes (sin deudas, con una sola, con varias: promedio,
máximo, tramos, totales, pagos en partes, compras y alerta). Más: categorías por proveedor
(mismo nombre en dos proveedores, no se cruzan, se van con el proveedor) y su migración desde la
tabla vieja, la fecha elegida y corregida de una deuda, y borrar una lista vacía.
Y la tanda de trabajos y fechas: deuda con trabajo (el mismo trabajo escrito distinto se unifica),
filtros, saldo por trabajo, cobrar todo un trabajo repartido en varias deudas (y deshacerlo),
pago a proveedor, cobro y movimiento con fecha de ayer (cuentan ayer y no hoy; `registrada_en` es
hoy), editar el día de un pago, fecha futura rechazada, cierre desactualizado (y limpio al volver
a cerrar), deudas anteriores al sistema (no generan ventas, «tardó 60 días») y una base vieja
migrada sin perder datos. Y las deudas en varios días: fecha por línea (hoy por defecto, nunca
futura), «Sin detalle» como línea, fecha y días desde la línea más vieja, mover la fecha de una
deuda de un solo día, ajuste de saldo y la migración de las líneas viejas (totales iguales).
Y el buscador de deudas (acentos, mayúsculas, ñ, por trabajo, combinado con los filtros) y la
deuda con cliente: uno que existe, uno nuevo (se crean los dos, con contacto), el mismo nombre
escrito distinto (no duplica) y errores al guardar (no queda el cliente suelto).
Y los pagos a proveedores: pago mayor que la factura (el sobrante va a la siguiente más vieja),
pago al proveedor repartido entre varias facturas de la más vieja a la más nueva, saldo a favor
aplicado a una factura cargada después, borrar y editar un pago (las facturas vuelven a su
estado), bajar el total y borrar una factura (los pagos no se borran), que la caja y el
historial cuenten cada pago una sola vez, la migración de pagos viejos; el filtro por proveedor
y la paginación de facturas y faltantes (totales sobre todo lo filtrado) y el faltante en texto
libre (ya no hay sugerencias).
Y el descuento general de la factura: 10 % (pesos y total correctos, se recalcula al cambiar las
líneas, con el saldo y el estado), pasarlo a $, límites, la migración de facturas viejas (en $,
mismo total) y una venta de monto alto que se guarda sin confirmación.
Y llevar facturas y pagos a otra base: exportar e importar quedan iguales (estado y lo aplicado
de cada factura), correrlo dos veces no duplica, archivo dañado, una factura ya cargada a mano,
un proveedor con otro nombre y el cierre de caja que queda desactualizado.
Además: proveedor sin formato, firma (PDF a un formato Excel, PDF renombrado, vacío,
dañado, otro formato) en las cuatro rutas de importación, rechazo al importar sin
previsualizar, coincidencia baja frenada salvo confirmación, deshacer importación
(creados borrados, modificados restaurados, solo la última, producto usado en una deuda
conservado), cada tipo de movimiento y su efecto en efectivo en caja / resultado /
ventas, cambio en los dos sentidos, gastos por categoría, cierre con sobrante y
faltante, re-cierre, fondo propuesto al día siguiente y la misma clave dos veces (una
sola venta, movimiento o cobro), deshacer venta y umbrales de monto inusual.
`python test_parsers.py` prueba las firmas con archivos armados en memoria (incluye
protegido con contraseña y títulos en otra fila).
`python test_parsers.py --reales` además lee las listas de `listas-proveedores/` (y
`../ferre-listas-proveedores/`), verifica cuántos productos salen de cada una y arma la
**matriz de firmas**: cada lista real contra cada formato, cada una pasa solo la suya.

## Estructura

```
ferreteria-digital/
├── run.py                  # Lanzador: ventana (pywebview) o --servidor; --pin, --direccion
├── limpiar_ventas_prueba.py # Borra las ventas de prueba anteriores a una fecha (con resumen y backup)
├── servidor.pyw            # Modo servidor sin consola (lo usan servidor.bat y el Inicio de Windows)
├── servidor.bat            # Arrancar / volver a arrancar el modo servidor
├── detener-servidor.bat    # Detenerlo
├── instalar-inicio.bat     # Arrancar solo al prender la PC (quitar-inicio.bat lo saca)
├── abrir-firewall.bat      # Permiso del Firewall de Windows para el puerto 8000 (redes privadas)
├── DIRECCION.txt           # Dirección + QR para el celular (se escribe al arrancar)
├── backups/                # Copias diarias de la base (las últimas 30)
├── seed.py                 # Datos de ejemplo (solo para una base nueva)
├── seed_precios_venta.py   # Carga inicial de las listas de precios de venta (listas-negocio/)
├── smoke_test.py           # Test rápido de la API
├── test_parsers.py         # Tests de los formatos de lista de cada proveedor
├── requirements.txt
├── ferreteria.db           # Base SQLite (se crea sola)
├── app/
│   ├── main.py             # App FastAPI, migraciones y montaje del frontend
│   ├── acceso.py           # PIN para los que entran desde otra IP (el celular)
│   ├── database.py         # Conexión SQLite
│   ├── models.py           # Tablas
│   ├── schemas.py          # Validación Pydantic
│   ├── routers/            # Endpoints por sección (avisos.py: los post-its del Inicio)
│   └── services/           # Lógica: importación + informes, cobros, métricas,
│       │                   #   red.py (IP local), qr.py (QR sin dependencias), respaldo.py (backups)
│       └── parsers/        # Un formato de lista por proveedor (+ genérico y validación)
└── frontend/
    ├── index.html
    ├── styles.css          # (lo del celular está al final, en @media max-width 768px)
    ├── app.js              # Toda la interfaz (vanilla JS)
    ├── pin.html            # Pantalla del PIN (celular)
    ├── manifest.json       # "Agregar a pantalla principal"
    └── icono-192.png, icono-512.png, favicon.png
```

## Notas

- Al iniciar, la app migra sola las bases de versiones anteriores. La migración que
  quitó el control de stock dejó una copia previa en
  `ferreteria.backup-antes-de-quitar-stock.db` (se puede borrar cuando ya no haga falta).
- Los precios se guardan como `float`.
- No hay usuarios ni roles: desde la PC se entra directo y desde otros dispositivos
  de la red, con un PIN único.
