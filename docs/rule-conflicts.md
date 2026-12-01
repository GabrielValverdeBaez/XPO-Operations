# Registro de conflictos de reglas y reconciliacion de ramas (T-017)

Fecha: 01/12/2026. Fuentes comparadas: motor de Load Studio (`bf48cc4`, ahora datos en `rules/xpo-rules-pack.json`) y skill consolidada `skills/xpo-operations` de la rama `feat/xpo-operations-skill` (`ef073db`, PR #5). Las seis skills XPO originales **no estan disponibles en este equipo**; la comparacion se limita a la version consolidada.

**Politica mientras no decida el operador:** se conserva el comportamiento actual del motor, que es el que tiene pruebas y CI. Ningun conflicto se resuelve por inferencia. La decision se registra en T-026 y entra en el paquete de reglas como nueva version, con pruebas.

## Conflictos que requieren decision del operador

| ID | Tema | Motor actual (se conserva) | Skill XPO | Decision |
|---|---|---|---|---|
| C-001 | Posicion de la nota del cliente | `NOTA:` despues de los dos precios (`customer-rules.md`, contrato de formato) | "Observaciones si necesarias" antes de Precio cliente (`references/cargas.md:7`) | PENDIENTE |
| C-002 | Referencia ausente | Cabecera `Ref.: ?` y exportacion bloqueada (campo obligatorio) | Omitir "Ref.:" si falta (`references/cargas.md:5`) | PENDIENTE |
| C-003 | Tamano maximo de lote Wtransnet | DV de la plantilla hasta fila 39: 38 ofertas; el validador avisa por encima (`wtransnet-schema.md`) | "Maximo de 50 ofertas: filas 2-51" como restriccion verificada (`references/opciones-wtransnet.md:127`) | PENDIENTE. La plantilla auditada no demuestra validaciones en filas 40-51 |
| C-004 | Columna U, Sirve Frigorifico | `S` por defecto salvo FASSA, tambien para clientes desconocidos | Vacio cuando la fuente no permite confirmarlo (`references/opciones-wtransnet.md:101-106`) | PENDIENTE |
| C-005 | NTIE1 | Rellena 24 t por codigo de servicio si falta el peso; regla presente en codigo pero no en `customer-rules.md` | Usar el peso real; no sustituirlo por la capacidad del vehiculo (`references/opciones-wtransnet.md:57`) | PENDIENTE. Confirmar si 24 t es un dato de servicio o una capacidad |
| C-006 | Precio de mercado | Mediana de comparables de corredor aportados por el operador, redondeo a 25 EUR; sin comparables, "Por confirmar" | Metodologia y benchmarks del especialista (`references/cargas.md:11`) | PENDIENTE. Ambos excluyen porcentaje del ingreso |
| C-007 | Reglas solo en la skill | No implementadas | `Chemical Tank` -> Traileres Completos/Trailer (`opciones-wtransnet.md:140`); excluir filas seleccionadas con fondo negro y deduplicar por referencia (`cargas.md:3`); con ambas salidas, primero TSV y despues texto (`cargas.md:13`) | PENDIENTE de confirmar cada una |

## Diferencia tecnica (sin decision comercial)

**C-008 - Dos validadores Wtransnet.** `scripts/validate_wtransnet.py` (lee el catalogo auditado) y `skills/xpo-operations/scripts/validate_wtransnet_rows.py` (catalogo copiado a mano) discrepan: "Pais por defecto", peso/largo vacio o cero, referencia obligatoria, formulas y caracteres de control, longitud de localidad, numeracion de filas, aviso de mas de 38 filas. Resolucion propuesta: un unico validador que consuma `rules/xpo-rules-pack.json` y `evidence/template-audit.json`; la skill debe llamarlo en vez de mantener su copia. No se modifica la rama de la skill en esta tarea.

## Afirmaciones desactualizadas en la rama de la skill

No se corrigen desde aqui (no se sobrescriben ramas). Quedan anotadas para PR #5:

- `.project/departments/load-studio/PROJECT.md:55`: "No se implementara codigo". Existe la app y 126 pruebas.
- `.project/departments/load-studio/ROUTE.md:69-72`: desarrollo "NO INICIADO" y DV "todavia no auditadas". T-001 audito 12 DV.
- `.project/evidence/load-studio-contract-review.md:8`: Wtransnet "Identico". Omite C-003 y C-008.

## Estado de ramas (sin fusionar ni borrar)

| Rama | PR | Estado tras la reconciliacion |
|---|---|---|
| `feat/load-studio-implementation-20261020` | #3 | Base tecnica. 117 pruebas, navegador conectado PASS (verificado de nuevo en local el 01/12/2026) |
| `feat/browser-engine-rules-pack-20261201` | nuevo | T-017/T-018 sobre la base anterior |
| `feat/cloudflare-deployment` | #4 | Congelada. Guarda cargas en D1: incompatible con no enviar datos corporativos a servicios externos sin autorizacion. Se reutilizaran sus controles para alojar solo codigo estatico si se autoriza (T-025) |
| `feat/xpo-operations-skill` | #5 | Skill operativa. Fuente de C-001..C-008 |
| `main` | - | Solo T-001 |

Las issues #1 y #2 siguen abiertas aunque T-001 esta cerrada en la ruta; se dejan para decision del propietario.
