# INI Firma · instrucciones para Claude Code

Proyecto: firma de documentos de la División de Ingeniería (INI) de la ACP. SharePoint (estado) + Power Automate
(flujos como código en `flujos/`) + API de firma en Azure Functions (`firma/`, `function_app.py`) + app de lienzo
(`../app`, en OneDrive). Idioma del proyecto: **español** (código, comentarios, commits, textos de la app).

## Lee esto primero

1. `docs/CONTINUACION_CPITTI_2026-12-01.md` — contexto completo, ambientes, procedimiento de cambio de flujos y
   reglas de almacenamiento. Es el punto de entrada.
2. `docs/skills/power-platform-acp/SKILL.md` — lecciones del tenant (apps de lienzo, flujos, SharePoint). Consultarlo
   **antes** de diseñar o depurar un flujo, una lista o la app, y ante cualquier síntoma raro (§9: índice de síntomas).
3. `flujos/README.md` — tabla de flujos, comandos y reglas que cuestan horas.

## Reglas duras

- **Producción está en uso.** Todo se hace y se prueba en IN_DevTest contra el subsitio `…/FirmaMemos/dev`
  (`DATAVERSE_URL` sin definir = DevTest). A IN_Prod solo se sube lo aprobado y siguiendo `docs/TRASPASO.md`.
- Los flujos **no se editan en el diseñador**: se cambia el generador (`flujos/generar_f0N.py` / `ajustar_*.py`),
  se regenera el JSON, `validar_parametros.py` con **cero hallazgos**, `subir_flujo.py --flujo … --si --activar`,
  y se comprueba el estado con `pac org fetch --xmlFile flujos/fetch/workflows.xml`.
- Listas y biblioteca de SharePoint **siempre por variable de entorno** (`ini_FIRMA_Lista*`, `ini_FIRMA_BibliotecaId`,
  `ini_FIRMA_SitioUrl`); nunca un GUID literal en un flujo. Nombres internos de columna: consultarlos, no deducirlos.
- Correos: todo destinatario real pasa por el modo prueba (`if(equals(MODO,'SI'), SOPORTE, …)`); usar los helpers de `comun.py`.
- Scripts que editan JSON/YAML: reemplazo literal con conteo exacto, idempotentes, con ensayo en seco.
- Verificar contra el ambiente (REST, `pac org fetch`, bitácora) antes de dar algo por hecho; probar de punta a
  punta en dev con una solicitud real del subsitio y anotarlo en el commit.
- El API (`firma/`, `function_app.py`) **no se modifica** en esta etapa; si un cambio lo exige, se consulta a jlmunoz.
- Al cambiar un comportamiento, actualizar la documentación que lo describe (README del flujo, `PLAN.md` §5 para
  columnas, `docs/TRASPASO.md` para procedimientos).

## Comandos habituales

```
python flujos/generar_f02.py && python flujos/validar_parametros.py flujos/FIRMA_F02_Aprobar_y_firmar.json
python flujos/subir_flujo.py --flujo flujos/FIRMA_F02_Aprobar_y_firmar.json            # diff vivo → repo
python flujos/subir_flujo.py --flujo flujos/FIRMA_F02_Aprobar_y_firmar.json --si --activar
python flujos/variables_entorno.py --listar
pac org fetch --xmlFile flujos/fetch/workflows.xml
pytest -q                                                                               # solo si se toca el API
```

## Trampas de herramientas (medidas en este proyecto)

- El token de `az` no sirve para la REST de SharePoint: las consultas y columnas se hacen desde una pestaña del
  sitio en el navegador (`fetch` a `_api/...` con `X-RequestDigest`), ver `scripts/clonar_listas_dev.js`.
- En la terminal de Claude Code, un heredoc con Python que lleve `\n` u otras barras acaba con saltos reales en el
  archivo: los scripts se escriben con la herramienta de edición de archivos, no por heredoc.
- Studio de Power Apps se congela a menudo en el navegador automatizado: cerrar la pestaña y abrir otra.
