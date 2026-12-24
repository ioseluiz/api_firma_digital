# Flujos de Power Automate como código

Los flujos de la solución `FirmadeDocumentos` (IN_DevTest) viven aquí como JSON de definición
(`clientdata` de Dataverse) y se suben con scripts. Nada se edita en el diseñador salvo el esqueleto
inicial de un flujo nuevo; si alguien lo hace, `subir_flujo.py` lo muestra en el diff antes de pisarlo.

| Archivo | Qué es |
|---|---|
| `FIRMA_F01_Registrar_envio.json` | Generado por `generar_f01.py`: transforma la base y, desde 2026-11-24, crea **una fila de `FIRMA_Solicitud_Documentos` por documento** a firmar (su propio visor, código `<codigo>-NN`, página). Para `Origen = App` cuenta todo PDF que no empiece por `ANEXO_`; para `Origen = SharePoint`, la regla `MEMO_`/`ANEXO_`. Avisa al gerente con `ReplyTo` del correo de quien registró |
| `FIRMA_F02_Aprobar_y_firmar.json` | Generado por `generar_f02.py`: llama al API (`/firmar`) y guarda `Firmado.pdf`. Desde 2026-11-24 **firma documento a documento** (las filas de `FIRMA_Solicitud_Documentos` en Pendiente o Error, cada una en su propio Scope con Catch); la solicitud pasa a Firmado solo si todos quedaron firmados, y el reintento firma solo los que fallaron. En `posicion` manda `pagina` y, si el gerente marcó un punto, `x_pct`/`y_pct`/`lienzo`, **por documento**, y `ancho_mm` en cascada (desde 2026-11-25): `Firma_Ancho_mm` de la fila hija (deslizante «Tamaño» de la app) → `Ancho_Firma_mm` del firmante en `FIRMA_Roles` («Mi firma») → parámetro `Firma_Ancho_mm` → 50. Al terminar publica cada PDF firmado en su visor y marca `Correo_Firmado_Pendiente`; el correo al solicitante ya **no** lo manda F02 (lo envía la app desde el buzón del gerente, con respaldo F07). La imagen de firma sale del adjunto PNG/JPG de la fila del firmante en `FIRMA_Roles`; sin adjunto, `Imagen_Firma_Id`. Desde 2026-12-01 manda además `textos` (API 0.6.0): la **fecha estampada** que el gerente ubicó con un clic en ese documento (`Fecha_Texto`, `Fecha_Pagina`, `Fecha_X_pct/Y_pct`, `Fecha_Lienzo`, `Fecha_Tamano_pt` de la fila hija; `Textos_doc`), y anota `fecha=…@pN · textos_mm=…` en la bitácora. Desde 2026-12-16 (API 0.7.0, en dev): si la fila hija trae `Firmas_JSON` / `Fechas_JSON` (varias marcas, una por página, escritas por la app), manda `firmas` = ese JSON y `textos` = ese JSON tal cual (`json(...)`), y `posicion`/`Textos_doc` quedan de respaldo para filas sin JSON; bitácora con `firmas_mm=…`. Desde 2026-12-23 (API 0.8.0) la app mezcla **fecha + nombre escrito + marcas ✓/X** en una sola columna `Textos_JSON`, ya con la forma de `textos[]` (incluidos `simbolo` y `tipo`), y F02 la manda tal cual: la cascada de `textos` es `Textos_JSON` → `Fechas_JSON` → `Textos_doc`. No se combinan listas en el flujo a propósito: `union()` es el único combinador de arrays de Power Automate y **elimina duplicados en silencio**. Manda además `firmar` = falso cuando la fila hija tiene `Sin_Firma` = Sí (formulario que solo lleva marcas y nombre). Bitácora con `nombre=…` y el número de marcas |
| `flujos/ajustar_listas.py` | Desde 2026-12-01 los **GUID de las cinco listas** van en variables de entorno (`ini_FIRMA_ListaSolicitudes`, `ListaDocumentos`, `ListaRoles`, `ListaBitacora`, `ListaParametros`), como ya iba la biblioteca: así IN_DevTest apunta al subsitio `…/FirmaMemos/dev` y producción a `…/FirmaMemos` con el mismo JSON. `comun.py` emite las expresiones en los flujos generados; este script las aplica a la línea base de F03/F04/F05 (idempotente, `--ensayo`) y `generar_f01.py` lo usa sobre su base. GUID de prod en `comun.LISTAS_PROD_GUID`; los de dev: Solicitudes `67b06b40-c25f-42ec-b587-8ea9cf5d0731`, Documentos `fe6062fc-7698-469c-bfb6-99b5fc652cb4`, Roles `cbf6aca7-a06c-44d1-b002-9aaf8776c5e6`, Bitacora `a0908ec5-8952-4ea8-9cd3-1c139f3abe0e`, Parametros `337bd65a-dbaf-4abc-8f9a-4b0e98ebc7ab`, biblioteca `452bd33e-260a-4d2b-966a-c2a698f5bd17`. El subsitio y sus listas los crea `../scripts/clonar_listas_dev.js` (consola del navegador, con ensayo) |
| `FIRMA_F03_Rechazar.json` | Línea base + `ajustar_f03.py`: envuelve `Correo_solicitante` en la condición `Avisar_solicitante`, que lo **omite cuando `Correo_Rechazo_Enviado = Sí`** (la app ya mandó el rechazo desde el buzón del gerente). Así no se duplica |
| `FIRMA_F04_Cancelar.json` | Línea base del 2026-11-23 + `ajustar_f04.py` (2026-12-24): registra el **motivo de la anulación** (`Motivo_Cancelacion`) en la bitácora y en el correo al gerente. Dispara con `Accion = 'Cancelar'` + `Accion_Fecha` vacía + `Estado` en (`Borrador`, `Pendiente de firma`); autoriza al solicitante, a quien registró, al autor o a cualquier Secretaria/Administrador activo (por `Editor`), pasa a `Cancelado`, escribe bitácora y avisa al gerente **solo si ya estaba en su bandeja**. Hasta el 2026-12-24 nunca se había ejecutado: ningún botón de la app escribía la acción |
| `FIRMA_F05_Recordatorios.json` | Línea base exportada el 2026-11-23 (sin cambios) |
| `FIRMA_F07_Respaldo_correos.json` | Generado por `generar_f07.py`: recurrencia **cada hora**. Toma las solicitudes en `Estado = Firmado` con `Correo_Firmado_Pendiente = Sí` y `Fecha_Firma` de hace más de 4 h; **reclama** la fila (pone pendiente = No + un token de ejecución, relee y solo envía si el token quedó puesto), y envía el correo de firmado al solicitante (Cc secretaria) con los **PDF adjuntos** (los baja con la conexión del flujo); si el total supera 18 MB, solo enlaces |
| `FIRMA_F08_Archivar_firmados.json` | **De cpitti (2026-12-01)**, generado por su `generar_f08.py` (pendiente de subir al repo). Disparo: `FIRMA_Solicitud_Documentos` modificada (cada 5 min, concurrencia 1) con `Estado_Doc = Firmado`, `Url_Firmado` lleno y `Archivo_Url` vacío. Copia el PDF firmado a `FIRMA_Documentos/Firmados/<Tipo> firmados/<aaaa-MM Mes>/<Codigo_Doc> - <nombre>.pdf` (crea la carpeta), fija metadatos, escribe `Archivo_Url` (columna Note nueva en la fila hija, «URL del archivado») y la bitácora «Archivado»; Catch → bitácora + correo a soporte. Exportado del flujo vivo de DevTest; en el repo lleva las referencias de conexión de la solución (`ini_firma_sp`/`ini_firma_o365`) y defaults `SIN_CONFIGURAR` (en DevTest el flujo de cpitti usa sus propias referencias, por eso el diff las muestra) |
| `dataverse.py` | Web API de Dataverse con el token de `az` (sin SDK) |
| `comun.py` | Helpers compartidos (acciones, correos HTML, constantes de lista) que usan `generar_f01/f02/f07.py` |
| `validar_parametros.py` | Valida acciones contra el swagger real del conector (`pac connectivity`) y la coherencia interna |
| `subir_flujo.py` | Respaldo + diff + comprobaciones + PATCH de `clientdata`; `--crear` para un flujo nuevo, `--exportar` para bajar el clientdata vivo (el `%` del `--help` ya va escapado como `%%` para Python 3.14) |
| (nota) | `ini_FIRMA_AppUrl` la usan **solo los flujos** (F02, F07). La app lee su URL de `FIRMA_Parametros.App_Url` (2026-12-11); mantener las dos iguales por ambiente |
| `variables_entorno.py` | Lista, define y fija valores de las variables `ini_FIRMA_*` |
| `fetch/*.xml` | Consultas para `pac org fetch --xmlFile` (flujos, referencias de conexión, variables, ejecuciones) |
| `swagger/`, `respaldo/` | Caché del swagger y respaldos del clientdata vivo (gitignored) |

## Procedimiento

```
# 0. una vez por máquina: az login (cuenta jlmunoz) y pac auth select del perfil IN_DevTest
python flujos/variables_entorno.py --listar                      # todas con fila de valor; SIN_CONFIGURAR es el centinela
python flujos/generar_f02.py                                     # regenera F02 desde el código
python flujos/ajustar_f01.py                                     # aplica (idempotente) el ajuste del visor a F01
python flujos/validar_parametros.py flujos/FIRMA_F0*.json        # cero hallazgos antes de subir
python flujos/subir_flujo.py --flujo flujos/FIRMA_F01_Registrar_envio.json          # solo muestra el diff
python flujos/subir_flujo.py --flujo flujos/FIRMA_F01_Registrar_envio.json --si --activar
python flujos/subir_flujo.py --flujo flujos/FIRMA_F02_Aprobar_y_firmar.json --si --activar
pac org fetch --xmlFile flujos/fetch/workflows.xml               # cinco flujos Activated, owner jlmunoz
```

Un flujo **nuevo** se crea con `subir_flujo.py --crear <json> --solucion FirmadeDocumentos --si`: lo
inserta por Web API (category 5) dentro de la solución, en borrador y con las referencias de conexión
que nombra el JSON. F02 se creó así el 2026-11-23 (`51b850f0-6ae7-f111-84e9-000d3a9cf3ce`).

El respaldo de correos (F07) es un flujo nuevo del 2026-11-24:

```
python flujos/ajustar_f03.py                                     # aplica (idempotente) la condición Avisar_solicitante a F03
python flujos/generar_f07.py                                     # escribe FIRMA_F07_Respaldo_correos.json
python flujos/validar_parametros.py flujos/FIRMA_F07_Respaldo_correos.json
python flujos/subir_flujo.py --flujo flujos/FIRMA_F03_Rechazar.json --si --activar
python flujos/subir_flujo.py --crear flujos/FIRMA_F07_Respaldo_correos.json --solucion FirmadeDocumentos --si --activar
```

## Reglas que cuestan horas si se olvidan

- **Nombres de parámetro del conector**: salen del swagger, no de la documentación. Un nombre mal
  escrito no falla al subir: falla al encender (`WorkflowOperationParametersExtraParameter`). Por eso
  `validar_parametros.py` corre antes de cada subida.
- **Variables de entorno sin fila de valor** impiden encender el flujo que las nombra
  (`XrmEnvironmentVariableAttributeNotFound`). Cadena vacía no crea fila: usar `SIN_CONFIGURAR`.
- **Apagar y encender** tras cambiar la definición o las referencias: si no, el sondeo del
  disparador se queda mudo sin ningún error. `subir_flujo.py` lo hace.
- **`runAfter` dentro de un `Scope`** solo puede apuntar a hermanos del mismo Scope.
- **`actions('X')?['outputs']`**, no `outputs('X')`, para leer una acción que pudo quedar omitida
  (p. ej. la HTTP en el Catch).
- **`concurrency.runs = 1`** en el disparador de F02 no se puede deshacer sin recrear el flujo.
- La **clave del API** vive en `ini_FIRMA_ApiKey` (String; el tipo Secreto exige Key Vault). Es la
  clave de función dedicada `powerautomate`, rotable con `az functionapp keys set` y
  `variables_entorno.py --fijar ini_FIRMA_ApiKey --desde-az`. Las acciones HTTP llevan `secureData`.

## Propiedad y licencias

Los flujos corren con el plan de su propietario principal. La acción HTTP (F01 y F02) es premium:
el propietario debe ser jlmunoz y las referencias de conexión deben apuntar a sus conexiones. El
procedimiento está en `../../docs/TRASPASO.md`.

Medido el 2026-11-23: subir la definición de F01 (que ahora lleva la acción HTTP) mientras el
propietario es cpitti devuelve `MissingAdequateQuotaPolicy … to save this flow with connection: 'Http'`.
El orden obligado es: traspaso (propietario jlmunoz + referencias re-apuntadas) → `subir_flujo.py --flujo
FIRMA_F01… --si --activar` → `--flujo FIRMA_F02… --si --activar`. Hasta entonces F01 sigue con la
definición de cpitti (sin visor) y F02 queda en borrador.
