# INI Firma · contexto para continuar el desarrollo (traspaso a cpitti, 2026-12-01)

Este documento es el punto de entrada para quien continúe el desarrollo (Carlos Pitti, con su propia sesión de
Claude Code). Resume **qué hay, dónde está, cómo se cambia sin romper producción y qué calidad se exige**.
Léelo entero antes de tocar un flujo. Los detalles finos están en los README que enlaza; no los duplica.

> Alcance inmediato de Carlos: **flujos de Power Automate (almacenamiento de documentos)**. El API de Azure no se toca.
> La app de lienzo solo si un cambio de flujo lo exige (p. ej. una columna nueva que la app deba leer).

---

## 1. Qué es y cómo está armado

**INI Firma** permite que la secretaria registre un documento (uno o varios PDF) y el gerente lo revise, ubique su
firma (y opcionalmente una fecha) con un clic y lo apruebe; un API en Azure estampa la firma y el PDF firmado vuelve
a SharePoint. Todo el estado vive en SharePoint (máquina de estados en `FIRMA_Solicitudes`); la app **no llama
flujos**: escribe la columna-marca `Accion` y los flujos reaccionan (patrón columna-marca, §2.10 del skill).

| Pieza | Dónde | Quién la toca |
|---|---|---|
| SharePoint (listas + biblioteca) | sitio `…/sites/Ingenieria/ini/ini-ca/FirmaMemos` (prod) y subsitio `…/FirmaMemos/dev` (desarrollo) | Carlos (columnas nuevas), siempre primero en dev |
| Flujos F01–F05, F07 | `api-ini-firma/flujos/*.json` **generados** por `generar_f0N.py` / ajustados por `ajustar_*.py`; se suben con `subir_flujo.py` | **Carlos** |
| API de firma (Azure Functions, Python) | `api-ini-firma/` (`function_app.py`, `firma/`) · dev `func-ini-firma-dev` · prod `func-ini-firma-prod` | jlmunoz (no tocar) |
| App de lienzo `INI Firma` | `app/src/*.pa.yaml` (fuente de verdad) + `app/despliegue/*.py` (scripts de cambio) + `app/README.md` | jlmunoz; Carlos solo si hace falta |
| Documentación | `PLAN.md` (diseño, modelo de datos §5), `docs/TRASPASO.md` (historia y procedimientos), `app/README.md`, `api-ini-firma/README.md`, `api-ini-firma/flujos/README.md` | todos: **cuando cambies un comportamiento, busca quién lo describe** |
| Lecciones del tenant | `api-ini-firma/docs/skills/power-platform-acp/SKILL.md` (copia del skill de jlmunoz) | leer antes de diseñar o depurar |

**Flujo de un documento (resumen):**

1. Secretaria: solicitud en `FIRMA_Solicitudes` con los PDF como **adjuntos del elemento** y `Accion = Enviar`
   (desde la app, `Origen = App`; o desde SharePoint, `Origen = SharePoint`).
2. **F01 Registrar envío** (disparo: elemento modificado, cada minuto, concurrencia 1): valida los adjuntos, genera
   `Codigo` = `FIRMA-<año>-<ID 6 dígitos>`, crea la **carpeta** en la biblioteca `FIRMA_Documentos`, copia cada
   PDF como `Original_NN_<nombre>.pdf`, fija metadatos, publica el visor (API `/visor`), crea **una fila por
   documento** en `FIRMA_Solicitud_Documentos`, mueve los anexos, quita los adjuntos del elemento, pasa la solicitud a
   `Pendiente de firma`, escribe la bitácora y avisa al gerente (si la app no lo hizo ya).
3. Gerente (app): revisa, ubica firma/fecha por documento, aprueba → la app escribe `Accion = Aprobar` y guarda
   página/punto/tamaño en las filas hijas.
4. **F02 Aprobar y firmar**: por cada fila hija pendiente, baja el original, llama al API `/firmar` (imagen de firma
   del adjunto de `FIRMA_Roles`, posición, textos), guarda `Firmado_NN_<nombre>.pdf` en la misma carpeta, actualiza la
   fila hija (hash, código de verificación, URL) y, si todos quedaron firmados, la solicitud pasa a `Firmado`. El
   correo al solicitante lo manda **la app** desde el buzón del gerente; **F07** (cada hora) lo respalda a las 4 h.
5. F03 Rechazar, F04 Cancelar, F05 Recordatorios: línea base de cpitti con ajustes por script.

---

## 2. Ambientes: LA regla que protege producción

| | IN_DevTest (desarrollo) | IN_Prod (producción, en uso real desde 2026-11-26) |
|---|---|---|
| Ambiente | `e42f9227-da75-e921-a616-9693cdb45315` · `https://org76e0c9a2.crm.dynamics.com` | `9abd7fc3-6832-e290-b7fb-b9274ab38415` · `https://org5f846991.crm.dynamics.com` |
| Solución | `FirmadeDocumentos` (de cpitti, con los flujos de jlmunoz) + `INIFirma` (copia para exportar) | `INIFirma` (no administrada) |
| Flujos | 6 flujos de jlmunoz, **encendidos**, apuntando al **subsitio dev** | 6 flujos de jlmunoz, encendidos, apuntando a FirmaMemos |
| SharePoint | `…/FirmaMemos/dev` (listas clonadas, GUID propios) | `…/FirmaMemos` |
| `ini_FIRMA_ModoPrueba` | `SI` → **todo correo va a `Correo_Soporte`** (`cpitti;jlmunoz`) | `NO` |
| App | `fd2f1901-4445-4bf4-80e6-364dec2c6ba0`, orígenes = subsitio dev | `59681bd8-5fff-4f30-a270-a4552a1ff8d2` |
| API | `https://func-ini-firma-dev.azurewebsites.net/api/v1` (0.6.0) | `https://func-ini-firma-prod.azurewebsites.net/api/v1` (0.5.1) |

- **Todo cambio se hace y se prueba en IN_DevTest contra el subsitio dev.** Nada de DevTest toca producción:
  las listas de dev son otras (GUID distintos) y los correos van solo a soporte.
- Los scripts eligen el ambiente con la variable de entorno **`DATAVERSE_URL`** (sin ella, DevTest). Para prod:
  `DATAVERSE_URL=https://org5f846991.crm.dynamics.com`. `validar_parametros.py` tiene su propio `--env` (por defecto
  DevTest; para prod `--env 9abd7fc3-6832-e290-b7fb-b9274ab38415`).
- **A producción solo se sube lo que el cliente aprobó**, con la secuencia de `docs/TRASPASO.md` («Migración a
  IN_Prod» y «2026-12-01»). Hoy hay funcionalidad en dev que NO está en prod (fecha estampada, tamaño, precisión).
- Las listas y la biblioteca se resuelven por **variables de entorno** (`ini_FIRMA_SitioUrl`, `ini_FIRMA_BibliotecaId`,
  `ini_FIRMA_ListaSolicitudes/Documentos/Roles/Bitacora/Parametros`): el mismo JSON sirve en los dos ambientes.
  Nunca escribas un GUID de lista literal en un flujo.

Roles en el subsitio dev (`FIRMA_Roles`): Gerente jlmunoz (con imagen de firma), Secretaria cpitti, Administradores
cpitti y jlmunoz. Para probar como gerente, pedirle a jlmunoz que apruebe, o cambiar temporalmente la fila Gerente a
cpitti (sin imagen propia el API usa `gerente.png` del blob de dev).

---

## 3. Requisitos de tu máquina y accesos (ya concedidos)

- **Repositorio**: `https://github.com/ioseluiz/api_firma_digital` (carpeta `api-ini-firma`). La carpeta `app/` y
  `PLAN.md`/`docs/` del nivel superior viven en OneDrive de jlmunoz (`…\INICA\02_software\app_firma_web_version`);
  pídele acceso de lectura/escritura a esa carpeta si necesitas la app.
- **Python 3.12+** con `requirements-dev.txt` (solo para `pytest` del API; los scripts de flujos usan la librería estándar).
- **pac CLI** (`pac auth create --environment e42f9227-…`) y **Azure CLI** en un venv
  (`%USERPROFILE%\.venv-azcli\Scripts\az.bat`; `az login` con tu cuenta). `flujos/dataverse.py` obtiene el token con
  `az account get-access-token --resource <org>`: con eso los scripts hablan con Dataverse. Si tu `az` está en el PATH
  normal, también sirve.
- **Permisos**: eres **copropietario** de los 6 flujos de DevTest (2026-12-01), **control total** en el subsitio dev,
  copropietario de la app de DevTest, y Full Control en el sitio de prod. En IN_Prod los flujos siguen siendo de
  jlmunoz: la subida a prod la hace él o te comparte igual cuando toque.
- **Claude Code**: abre la sesión en la raíz del repo (`api-ini-firma`) o en la carpeta superior si tienes la app;
  ambas tienen un `CLAUDE.md` que carga este contexto y el skill de lecciones.

---

## 4. Cómo se cambia un flujo (el único camino aceptado)

Los flujos **no se editan en el diseñador**. Son código: Python que genera JSON. Si alguien toca el portal,
`subir_flujo.py` lo muestra en el diff antes de pisarlo (y hay respaldo en `flujos/respaldo/`).

```
cd api-ini-firma
python flujos/generar_f01.py                      # F01: transforma la línea base flujos/base/… + ajustes
python flujos/generar_f02.py                      # F02: construido entero en Python (helpers de comun.py)
python flujos/generar_f07.py                      # F07
python flujos/ajustar_f03.py                      # F03: línea base + condición Avisar_solicitante
python flujos/ajustar_listas.py                   # F03/F04/F05: GUID de listas → variables (idempotente)
python flujos/validar_parametros.py flujos/FIRMA_F0*.json     # CERO hallazgos antes de subir
python flujos/subir_flujo.py --flujo flujos/FIRMA_F02_Aprobar_y_firmar.json          # solo diff
python flujos/subir_flujo.py --flujo flujos/FIRMA_F02_Aprobar_y_firmar.json --si --activar
```

- `comun.py` tiene los helpers (`sp`, `http_api`, `compose`, `scope`, `foreach`, `condicion`, `patch_solicitud`,
  `patch_documento`, `bitacora`, `correo`, `ok`/`despues` para `runAfter`, constantes `SITIO`, `BIBLIOTECA`,
  `LISTA_*`, `MODO`, `SOPORTE`, `PRUEBA`). Úsalos: así todos los flujos comparten las convenciones (Try/Catch,
  bitácora, correos con `[PRUEBA]` y redirección a soporte, `secureData` en el HTTP).
- Un flujo nuevo: `subir_flujo.py --crear <json> --solucion FirmadeDocumentos --si` (queda en borrador) y luego
  `--flujo … --si --activar`. Elige **conexiones por referencia de la solución** (`ini_firma_sp`, `ini_firma_o365`).
- Tras cada subida comprueba el estado: `pac org fetch --xmlFile flujos/fetch/workflows.xml` (todos `Activated`).
- Los nombres de parámetro salen del **swagger del conector**, no de la documentación (§2.15b): por eso
  `validar_parametros.py` es obligatorio. Un nombre mal escrito no falla al subir; falla al encender.
- **Prueba** en dev: crea una solicitud en el subsitio (desde la app como Secretaria, o por REST con `MEMO_*.pdf`
  adjunto y `Accion = Enviar`), espera 1–2 min (el disparador sondea cada minuto) y revisa `FIRMA_Bitacora`,
  las filas hijas y la carpeta. Lee las ejecuciones en el portal (Flujos → el flujo → ejecuciones) si algo falla.
- **Commit** en `api-ini-firma` con un mensaje que diga qué cambió y qué se probó (mira `git log`: ese es el estilo).
  Push cuando el cambio esté probado.

---

## 5. Almacenamiento de documentos: lo que vas a tocar

Hoy (F01, `generar_f01.py`; F02, `generar_f02.py`):

| Paso | Acción (nombre en el flujo) | Qué hace | Dónde se decide |
|---|---|---|---|
| Carpeta | `Carpeta` (Compose) → `Crear_carpeta` (`CreateNewFolder`, **GUID de la biblioteca**, ruta relativa a la biblioteca) | `<año>/<Codigo> - <título limpio 40 chars>` (p. ej. `2026/FIRMA-2026-000012 - Memo prueba`) | línea base de F01 (`flujos/base/FIRMA_F01_base_2026-11-24.json`, acción `Carpeta`) |
| Originales | `Cada_documento` → `Contenido_doc` (`GetAttachmentContent`) → `Nombre_doc` (`Original_NN_<nombre>`) → `Crear_doc` (`CreateFile`, **URL del sitio**, `folderPath = /FIRMA_Documentos/<Carpeta>`) → `Propiedades_doc` (`PatchFileItem`: `Solicitud_ID_Num`, `Codigo`, `Tipo_Archivo = Original`, `Orden_Anexo`) | copia cada PDF a firmar | `generar_f01.py` (bloque `Cada_documento`) |
| Fila hija | `Fila_doc` (`PostItem` en `FIRMA_Solicitud_Documentos`): `Url_Original` **absoluta** (`SITIO + /FIRMA_Documentos/<Carpeta>/<Nombre_doc>`), `Url_Visor` | la app y F02 leen de aquí | `generar_f01.py` |
| Anexos | `Cada_anexo` (línea base): `ANEXO_*` → `Tipo_Archivo = Anexo` | acompañan, no se firman | línea base |
| Quitar adjuntos | `Quitar_adjuntos` (línea base) | «vaciar el saco» (§1.2 del skill) | línea base |
| Solicitud | `Pasar_a_pendiente`: `Carpeta_Url`, `Url_Original`/`Url_Visor` del documento 01, `Cantidad_Documentos`, `Cantidad_Anexos` | compatibilidad con bandeja y F05 | `generar_f01.py` |
| Firmados | F02 `Ruta_original` (relativa, para `GetFileContentByPath`) → `Obtener_original` → API → `Nombre_firmado` (`Firmado_NN_<nombre>`) → `Crear_firmado` (`CreateFile` en `Carpeta_relativa`) → `Propiedades_firmado` (`Tipo_Archivo = Firmado`) → `Actualizar_documento` (`Url_Firmado = Carpeta_Url + / + nombre`, hash, verificación, bytes) | un PDF firmado por documento, en la misma carpeta | `generar_f02.py` (`firmar_doc`) |
| Respaldo | F07 `Obtener_firmado` (`GetFileContentByPath` sobre `Url_Firmado` relativo) → adjuntos del correo | | `generar_f07.py` |

Reglas duras del almacenamiento (todas costaron horas; §3.9 del skill):

- `CreateNewFolder` usa **GUID de biblioteca + ruta relativa a la biblioteca**; `CreateFile` usa **URL del sitio +
  ruta relativa al sitio** (`/FIRMA_Documentos/…`). Mezclarlas da errores que no dicen nada.
- Las URL guardadas en las filas (`Url_Original`, `Url_Firmado`, `Carpeta_Url`) son **absolutas**; para leer el
  archivo se recorta el sitio (`replace(url, SITIO, '')`, ver `Ruta_original`). Si cambias la estructura de
  carpetas, cambia **las dos** cosas: dónde se escribe y cómo se recompone la ruta para leer.
- Respeta la carpeta ya fijada en la fila (`Carpeta_Url`): nada debe cambiar de sitio a mitad del proceso. Si
  cambias la convención de nombres, las solicitudes ya registradas siguen con la suya (`coalesce`, §3.6).
- Metadatos de la biblioteca (`Solicitud_ID_Num`, `Codigo`, `Tipo_Archivo`, `Orden_Anexo`): la app **no** usa la
  biblioteca como origen (no delega, §1.12); si la app necesita algo del archivo, va en la fila hija.
- El nombre interno de una columna se saca con `_api/web/lists/getbytitle('X')/fields` o
  `get_data_source_schema`, nunca se deduce (SharePoint trunca a 32 caracteres, §3.12).
- Columnas nuevas: `createfieldasxml` con `Options: 8` (nombre interno ASCII, nombre para mostrar en español),
  primero en el subsitio dev, documentadas en `PLAN.md` §5 y en `app/README.md` (tabla interno → para mostrar); si
  la app las lee, hay que **refrescar el origen en Studio** (§1.7). `scripts/clonar_listas_dev.js` es la provisión
  reproducible: añade ahí la columna (bloque `EXTRA`) para que prod la reciba al migrar.
- Biblioteca de dev: `452bd33e-260a-4d2b-966a-c2a698f5bd17`; prod: `dced1bdc-5677-4eba-939c-a75321210eeb`
  (`ini_FIRMA_BibliotecaId`). GUID de listas: `flujos/README.md`.

Antes de cambiar el almacenamiento, escribe en dos líneas qué cambia para una solicitud **nueva** y qué pasa con
las **existentes** (ventana de inconsistencia, §3.5), y pruébalo con una solicitud de 2 documentos + 1 anexo.

---

## 6. Calidad: lo que no se negocia

- **Cero hallazgos** de `validar_parametros.py` y **cero advertencias de delegación** en la app (§1.12).
- **Idempotencia** y **ensayo en seco** en todo script que se vaya a repetir (`--ensayo`, `ENSAYO = true`).
- **Reemplazos literales con conteo exacto** en los scripts que editan JSON/YAML (`rep(s, a, b, n)`), nunca regex a ciegas (§6.1).
- **Verificar contra el ambiente**, no suponer: `pac org fetch` para flujos, `pac canvas download` + `grep` para la
  app, una consulta REST para SharePoint. Mira las marcas de tiempo.
- **Probar de punta a punta** en dev antes de dar algo por hecho; anotar en el commit qué solicitud se usó.
- **Documentar al cambiar comportamiento**: README del flujo, `PLAN.md` §5 si hay columnas, `docs/TRASPASO.md`
  si cambia un procedimiento. Las convenciones de la división mandan en nombres y textos (§6.6).
- **Modo prueba**: cualquier correo a una persona real pasa por `if(equals(MODO,'SI'), SOPORTE, …)` (To) y Cc vacío.
  Si añades un correo nuevo, cópialo del helper `correo` + patrón de F07 (`destinatario()`/`copia()`).
- Secretos: la clave del API vive en `ini_FIRMA_ApiKey` (variable de entorno); nunca en JSON ni en commits.

---

## 7. Qué está pendiente (para que no lo descubras a golpes)

- Presentación al cliente de la fecha estampada / tamaño / precisión; si aprueba, migración a prod según
  `docs/TRASPASO.md` (columnas `Fecha_*` en prod, API prod 0.6.0, flujos, app).
- Deuda conocida (`docs/TRASPASO.md`): conexiones y remitente ligados a jlmunoz (buzón compartido / cuenta de
  servicio), Easy Auth del API, `VISOR_SECRETO` de prod solo en app settings de la Function.
- `cpitti` tiene 4 flujos viejos apagados en `FirmadeDocumentos` y la solución `FirmadeMemorando` en IN_Prod
  (3 flujos de otra persona): limpiar cuando se confirme que nadie los usa.
- Las imágenes de firma (`gerente.png`) del blob de prod no existen a propósito: cada firmante sube la suya en «Mi firma».

---

## 8. Mapa rápido de archivos

```
api-ini-firma/
  CLAUDE.md                      ← contexto para Claude Code (apunta aquí)
  flujos/                        ← FLUJOS COMO CÓDIGO (tu zona)
    comun.py                     helpers y constantes compartidas
    generar_f01.py / generar_f02.py / generar_f07.py / ajustar_f03.py / ajustar_listas.py
    FIRMA_F0*.json               definiciones generadas (lo que se sube)
    base/                        líneas base exportadas (F01 2026-11-24)
    subir_flujo.py validar_parametros.py variables_entorno.py dataverse.py
    README.md                    tabla de flujos, procedimiento, reglas que cuestan horas
  scripts/clonar_listas_dev.js   provisión de listas (subsitio dev; referencia para prod)
  docs/TRASPASO*.md              historia de decisiones y procedimientos (prod, dev)
  docs/skills/power-platform-acp/SKILL.md   lecciones del tenant (LEER)
  docs/power-automate-accion-http.md        cuerpo de la llamada al API desde un flujo
  firma/ function_app.py tests/ ← API (no tocar)
app/ (OneDrive)
  src/*.pa.yaml  despliegue/*.py  README.md
PLAN.md  docs/TRASPASO.md        nivel superior (OneDrive)
```
