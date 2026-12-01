# Decisiones y replan 2026-10-20

## D-001 - Recuperar la fuente primaria sin instalar un lector incompleto

Hipotesis: el archivo BIFF8 aportado permite extraer encabezados, catalogos y registros DV con un lector acotado y de solo lectura. Alternativas: instalar xlrd, convertir el libro con otra suite, o leer los registros necesarios directamente. La conectividad de este entorno impide instalar; ademas xlrd documenta que no interpreta validaciones de datos. Se eligio el lector acotado, sin macros ni evaluacion de formulas.

Evidencia: `scripts/audit_xls.py`, hash y doce DV en `evidence/template-audit.json`. Todos los tokens DV encontrados se resolvieron; estructuras no soportadas se rechazan. No se afirma compatibilidad con todo XLS.

Fuentes primarias: [MS-XLS DV](https://learn.microsoft.com/en-us/openspecs/office_file_formats/ms-xls/862bbc7c-009a-4fd6-a93e-3e32e591c2f8), [xlrd](https://pypi.org/project/xlrd/). El informe conserva valores observados; no ejecuta formulas del libro.

## D-002 - Una instalacion Python; interfaz web sin compilador Node

Hipotesis: para una herramienta local de un operador, FastAPI/Pydantic + SQLite + HTML/CSS/JavaScript nativo puede cubrir los flujos sin un build React. La alternativa React/TypeScript original era una preferencia a validar, no un requisito cerrado.

Comprobacion inicial: API real mediante TestClient, servidor loopback arrancado durante smoke y UI real renderizada con API simulada en Chromium. La conexion de Chromium a localhost esta bloqueada por politica de este entorno; no se cuenta como E2E pasado. JavaScript se comprueba con `node --check`. Elegida la alternativa sin build Node para simplificar instalacion. Migracion a React sigue siendo reversible: la API y el motor estan separados. Posteriormente el navegador conectado y el portapapeles pasan en GitHub Actions; ver evidence/ci-verification.json.

Fuente primaria: [FastAPI deployment](https://fastapi.tiangolo.com/deployment/manually/), [SQLite backup](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup).

## R-001 - Separar desarrollo verificable de aceptacion operativa

La autorizacion del usuario permite iterar todas las fases sin pedir permiso para cada tarea reversible. El gate previo a generadores se satisface tecnicamente al contrastar A:Z, catalogos, DV y reglas conocidas con la plantilla y las instrucciones aprobadas. No se elimina el gate de aceptacion real: se mantiene en T-008 y el despliegue T-014.

Los cinco o mas pares aceptados en operativa real no se inventan. Los ejemplos nuevos son sinteticos. El portapapeles del runner queda verificado por CI. El ensayo de pegado en Wtransnet y la aceptacion humana permanecen pendientes. T-009 a T-013 pueden desarrollarse y probarse en rama sin esperar a la liberacion del MVP; ahora dependen del motor/modelo ya verificados, no de la aprobacion de produccion. No hay cambios en objetivos, exposicion de red, limites comerciales, ni envio automatico.

Fuera de la cobertura de la primera iteracion (estado historico, ampliado en D-003): multi-parada, patron Norauto multientrega, importacion XLS general, editor arbitrario de clientes, calibracion real de tarifas. Se bloquean o documentan; no se sustituyen por conjeturas. En esa primera iteracion T-006 permanecia en REVIEW; la ampliacion posterior y el cierre tecnico se registran en D-003 y ROUTE.

## Research Exit Gate

PASS para desarrollo en rama: formato primario resuelto; alternativas tecnicas evaluadas de forma acotada; ausencia de tarifas reales tratada como pendiente; incertidumbre empirica de E2E/uso real reservada a T-008 y despliegue a T-014. No es una aprobacion de produccion.


## D-003 - Completar rutas y metraje sin reinterpretar datos confirmados

Extension posterior: modelo tipado de paradas intermedias y dimensiones, aliases secundarios y patron Norauto NT014 con identidad/itinerario exactos. Todas las rutas se validan completas y ordenadas. FOTE/texto/Excel pueden detectar el contador de paradas, pero el detalle desconocido se completa en el editor; no se descarta.

La formula dimensional solo se usa en grupaje, con confirmacion y ML ausentes. Los valores actuales prevalecen. Una regresion del ensayo de navegador esperaba incorrectamente reemplazar 13,6 m recuperados del historial: se corrigio el ensayo para vaciar ese valor de forma expresa, sin cambiar la regla del programa. Se mantienen el limite de comentarios, el bloqueo de rutas incompletas y el rechazo de precios directos para multientrega.

La extension agrega 39 casos a los 78 existentes. El estado actual y la ejecucion CI de 117 pruebas estan en evidence/ci-verification.json. Persisten exclusivamente los gates de aceptacion real/despliegue y la evaluacion de capturas/tarifas reales; no se consideran completados por los tests sinteticos.


## D-004 - Motor en navegador para el portatil corporativo (aprobada 01/12/2026)

Contexto: el uso final es el navegador del portatil corporativo Windows, sin instalar Python, Docker, Node, VPN ni herramientas de desarrollo. La app actual exige Python y un servidor loopback. El usuario aprobo la arquitectura el 01/12/2026.

Decision: motor TypeScript ejecutado en el navegador que consume el paquete de reglas (D-005). El motor Python se conserva como referencia: CI exigira salidas identicas byte a byte (texto Markdown/plano/HTML y TSV) sobre un corpus sintetico compartido. Interfaz basada en `static/`, historial en IndexedDB con copia exportable, portapapeles con HTML y texto plano, XLSX con libreria empaquetada. Se distribuye como un unico HTML autocontenido; la via de entrega (fichero local u hospedaje estatico con Cloudflare Access sin API ni base de datos) requiere autorizacion de XPO (T-025).

Alternativas descartadas como via principal: Pyodide (sin duplicar algoritmo, pero >10 MB, arranque lento, no funciona desde file:// y expuesto a proxies corporativos); Worker Python + D1 de PR #4 (persiste cargas en un servicio externo). Revisable: si la equivalencia TS/Python resulta costosa de mantener, Pyodide sigue disponible.

Limites: el corpus generado por el motor Python sirve para equivalencia entre implementaciones; no sustituye la evidencia primaria (plantilla auditada, reglas del operador, aceptacion T-008).

## D-005 - Paquete de reglas unico (T-018)

`rules/xpo-rules-pack.json` (`xpo-rules-pack@1`, version 1.0.0) contiene todos los datos de reglas: paises, alias de clientes, mercancias, centros y alias de localidad, codigos de servicio, defaults, reglas parametrizadas por cliente (LG, Diversey, Danone/L'Oreal, PEPCO, Norauto, SEB), contrato de salida (etiquetas ES/EN, TSV, comentarios), validacion y vocabulario de parsers. Fija el SHA-256 de `evidence/template-audit.json`; si no coincide, la carga falla. `loadstudio/rules_pack.py` lo valida con esquema estricto y coherencia cruzada (clientes con alias, switches conocidos, columnas TSV sin solape, codigos FOTE con regla).

Los algoritmos siguen en codigo y no se ejecuta nada del paquete. Un cambio de regla es un cambio de datos versionado, con prueba, compartido por Python y TypeScript.

Evidencia de no regresion: 117 pruebas previas sin cambios mas 9 nuevas (126 PASS). Ademas, un arnes de caracterizacion temporal comparo el motor de `bf48cc4` con el refactorizado sobre 14 634 cargas sinteticas (40 151 renderizados con variantes de reglas, tarifas y revision, 5 405 exportables), 7 entradas FOTE/texto y las constantes publicas: salida JSON identica byte a byte (SHA-256 `48e7f10c...92ae`). Una mutacion deliberada del paquete (LG 2000 -> 2001 kg) fue detectada, y una plantilla alterada fue rechazada por hash. El arnes no se versiona: T-019 lo sustituye por un corpus revisado y estable.
