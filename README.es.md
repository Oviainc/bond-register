# Bond Register: Cautionnement Tenu

![Bond Register](docs/banner.svg)

Un registro de cartera de fianzas, capacidad y renovaciones
para contratistas y corredores de fianzas (idea n.º 50 del
programa de ideas de ingresos de OVIA). La capacidad de
afianzamiento de un contratista decide cuánto trabajo puede
licitar la empresa, y sin embargo las fianzas vigentes, la
capacidad ya comprometida, los límites por proyecto y los
límites agregados, los vencimientos y las liberaciones aún
pendientes suelen estar en tres lugares a la vez: el portal
de la afianzadora, la hoja de cálculo del corredor y un
archivador, conciliados solo cuando una licitación ya está
sobre la mesa. El registro conserva cada fianza en un único
expediente vivo, desde la emisión hasta la liberación, y
produce los dos artefactos que el trabajo necesita: un
**registro fechado** por contratista (capacidad comprometida
y libre, fianzas vigentes por acreedor, renovaciones en
cuenta regresiva, liberaciones en curso, primas verificadas)
y un **borrador de lista de seguimiento de liberaciones**,
una entrada por cada fianza que retiene capacidad, listo
para una sola aprobación humana.

Solo biblioteca estándar de Python. Solo local: archivos que
entran, archivos que salen, nada se envía a ninguna parte y
no se llama a ningún sistema de afianzadora.

## Qué calcula

| Resultado | Regla |
|---|---|
| Capacidad comprometida | Suma de los montos penales de las fianzas en estado `live`, nada más |
| Capacidad libre | Límite agregado menos la capacidad comprometida, declarado solo cuando la configuración de límites incluye al contratista |
| Exceso del límite por proyecto | Una fianza vigente cuyo monto penal supera el límite por proyecto, marcada con su exceso |
| Exceso del límite agregado | Total comprometido por encima del límite agregado, marcado con su exceso; estar exactamente en un límite es estar dentro de él |
| Cuenta regresiva de renovaciones | Una fianza vigente con fecha de vencimiento, clasificada en bandas de 90, 30 y 7 días, solo la banda más ajustada |
| Candidata a liberación | Una fianza vigente cuyo proyecto lleva una fecha de finalización, o cuya fecha de vencimiento ya pasó; la capacidad retenida es el monto penal |
| Etapa de seguimiento | Contada desde la fecha de anclaje: etapa 1, primera solicitud (menos de 30 días), etapa 2, paquete de pruebas (30 a 89), etapa 3, escalación (90 a 179), etapa 4, vencida hace mucho (180 y más) |
| Prima marcada | Una prima facturada contra una fianza en un estado cerrado (liberada, vencida, cancelada, nunca emitida) |
| Prima verificada | Una prima facturada sobre una fianza vigente |

La disciplina de estados está documentada en
`bond_register/model.py`: solo el estado `live` compromete
capacidad. Un estado fuera de la lista documentada nunca se
adivina: la fianza queda fuera de todos los totales y el
registro la nombra como no reconocida, de modo que un error
de escritura en la fuente no puede convertirse en silencio
en capacidad ni en prima. Una fianza es candidata a
liberación como máximo una vez (la fecha de finalización
ancla el seguimiento cuando está presente; en su defecto, el
vencimiento ya pasado), de modo que la capacidad retenida
nunca se cuenta dos veces. Los montos que la entrada deja en
blanco permanecen desconocidos: la fianza se registra y se
cuenta, queda excluida de los totales en dólares, y el
número de fianzas con monto desconocido se imprime para que
la brecha siga visible. Los dólares de primas y los dólares
de capacidad son cantidades distintas y se totalizan por
separado en todo el registro.

## Formato de entrada

CSV de fianzas con una fila de encabezado. Columnas
requeridas:

```
bond_id, contractor, project, obligee, amount, premium_billed,
rate, issue_date, expiry_date, completion_basis, status,
completion_date
```

- `bond_id`: el número propio de la fianza, tal como está
  escrito
- `contractor`: la empresa a la que pertenece la fianza; las
  filas se agrupan por este campo, de modo que un solo
  archivo puede llevar toda la cartera de un corredor
- `project`, `obligee`: tal como están escritos en la fuente
- `amount`: monto penal, la capacidad que la fianza
  compromete mientras está vigente
- `premium_billed`: prima facturada por el período actual
- `rate`: tasa de prima tal como está escrita; se conserva
  como texto, nunca se usa para recalcular una prima
- `issue_date`, `expiry_date`, `completion_date`:
  AAAA-MM-DD; en blanco cuando la fuente no tiene ninguna
  (una fianza nunca emitida no tiene fecha de emisión; una
  fianza con base de finalización no tiene fecha de
  vencimiento)
- `completion_basis`: `date` o `completion`
- `status`: `live`, `released`, `expired`, `cancelled` o
  `never_issued`

Configuración de límites, en CSV o JSON, una entrada por
contratista:

```
contractor, single_limit, aggregate_limit
```

La forma JSON acepta una lista de objetos con esas claves,
un objeto con una lista `limits`, o un objeto que asigna a
cada nombre de contratista sus dos límites. Un contratista
sin entrada se declara con su capacidad comprometida visible
y su capacidad libre desconocida.

## Ejecución

```
python -m bond_register samples/bonds-sample.csv --limits samples/limits-sample.csv --out out --today 2026-12-13
python -m unittest discover -s tests -v
```

`--today` fija la fecha desde la cual se miden las cuentas
regresivas y las etapas de seguimiento (por defecto: la
fecha real del día). `--limits` puede omitirse, en cuyo caso
la capacidad libre es desconocida para cada contratista. Por
cada contratista, la ejecución escribe
`register-<contractor>-<date>.md`,
`register-<contractor>-<date>.json` y
`chase-<contractor>-<date>.md` en el directorio de salida, e
imprime una línea de resumen por contratista.

La cartera de ejemplo es ficticia de principio a fin: tres
contratistas, catorce fianzas, construida para ejercitar cada
regla (una cartera por encima de sus límites, una cartera
limpia con una candidata joven a liberación, y un contratista
sin límites en el expediente).

## Límites honestos

- Solo entrada CSV. Esta versión no tiene conectores con
  portales de afianzadoras, ni flujos de sistemas de
  corredores, ni lectura automática de las condiciones de
  las fianzas: la cartera llega como una exportación o una
  hoja de cálculo guardada como CSV, y los límites llegan
  como configuración.
- El registro lee la cartera que recibe. Una fianza ausente
  de la exportación está ausente del registro; un estado
  erróneo en la fuente se propaga, salvo que un estado no
  reconocido se aparta y se nombra en lugar de adivinarse.
- La lista de seguimiento es un borrador. Una persona
  aprueba cada paquete antes de que algo salga, y solo la
  afianzadora suscribe, continúa y libera: el registro
  reúne las pruebas y cuenta los días, y no toma ninguna
  decisión por su cuenta.
- La reverificación de primas prueba una sola cosa: si la
  fianza contra la que se facturó una prima está vigente en
  el registro. Si el monto facturado coincide con la tasa y
  el plazo de la fianza es una lectura aparte que el
  registro no realiza; la tasa se conserva tal como está
  escrita y nunca se recalcula.
- Las fechas se toman al pie de la letra. Una fecha de
  finalización en la entrada se trata como la finalización
  del proyecto; el registro no verifica las pruebas de
  finalización, reúne el seguimiento alrededor de la fecha
  dada.
- Un archivo, una ejecución, una fecha de registro. La
  actualización continua, los paquetes de límites por
  afianzadora y los conectores de portales son capas
  posteriores, nombradas aquí para que el límite de esta
  versión quede claro.
