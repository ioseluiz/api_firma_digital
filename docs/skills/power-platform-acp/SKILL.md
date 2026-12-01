---
name: power-platform-acp
description: Lecciones aprendidas construyendo soluciones Power Platform (apps de lienzo, Power Automate, SharePoint, Power BI) en el tenant de la Autoridad del Canal de Panamá. Consultar ANTES de diseñar o depurar una app de lienzo, un flujo, una lista o un tablero, y ante cualquier síntoma raro de publicación, adjuntos, permisos o sincronización con Studio. Incluye el REQUISITO NO NEGOCIABLE de cero advertencias de delegación en apps de lienzo (§1.12). Cada regla aquí costó horas de depuración real.
---

# Power Platform en la ACP — lo que ya pagamos por aprender

Todo lo de aquí salió de romper algo o de perder horas persiguiendo un síntoma que apuntaba al
sitio equivocado. Nada es teórico. Origen: el proyecto de circulación del Formulario 2992
(septiembre–octubre de 2026) y el de revisión de submittals PDMS / ING-008 (octubre de 2026).

**Si estás depurando**, empieza por §9: índice inverso de síntomas.

---

## 0 · La regla que resume todas las demás

**El síntoma casi nunca está donde está la causa.** Las depuraciones más caras del proyecto
tuvieron todas la misma forma: el sitio que fallaba y el sitio que había que arreglar eran
distintos.

| Lo que se veía | Dónde estaba de verdad | Coste |
|---|---|---|
| Los adjuntos no se guardan | una llave `{}` que faltaba en `DataField` | 5 intentos |
| El botón nuevo no aparece ni en incógnito | una propiedad mal escrita rompía la compilación | 2 horas |
| Todas las tarjetas de la página en blanco | un `visualType` inventado en **otro** visual | 1 pasada |
| El revisor no puede responder | permiso de ejecución del flujo | 1 día |

Antes de atacar el síntoma, **confirma con un dato crudo que la causa está donde crees**. Una
consulta de dos minutos contra la lista o el Monitor ahorra la tarde.

Corolario: **no concluyas con diez segundos de diferencia**. Una vez dimos por muerto un flujo
consultando la fila diez segundos antes de que terminara. Mira las marcas de tiempo.

---

## 1 · Apps de lienzo

### 1.1 Adjuntos: la llave que costó cinco intentos

```yaml
DataField: ="{Attachments}"       # nombre LOGICO, con llaves
Default:   =ThisItem.Attachments  # Power Fx: nombre PARA MOSTRAR
Update:    =dcvAdjuntos.Attachments
```

**Una columna de SharePoint tiene dos nombres, y la tarjeta de datos usa los dos a la vez**: el
lógico (entre llaves) en `DataField`, el de mostrar en las fórmulas.

Con `="Attachments"` el formulario envía `changeRecords: {Attachments: …}` contra un `baseRecord`
que trae `{Attachments}`, y **no pasa nada**: sin error, sin aviso, el archivo no se guarda y el
formulario reporta éxito.

Cuatro hipótesis cayeron antes de dar con ella —macro resuelta al empaquetar, `Navigate` abortando
el envío, etag viejo en la variable, dos escrituras en el mismo tick—. Ninguna era. **El Monitor lo
decía desde el primer intento**: estaba en la diferencia entre `Attachments` y `{Attachments}`, y
hubo que poner los dos nombres uno al lado del otro para verla.

### 1.2 El resto de las reglas de adjuntos

- El control **solo funciona dentro de un `Form`** enlazado a la lista. Si el resto de tu app usa
  controles sueltos y `Patch`, este es un patrón distinto conviviendo: dilo en la documentación o
  alguien lo descubrirá a golpes.
- En `FormMode.New` los archivos viven en memoria hasta `SubmitForm`. **Si la fila se crea con
  `Patch` en otro sitio, los adjuntos se pierden en silencio.** Crea la fila primero y ten el
  formulario siempre en `FormMode.Edit`. Esto puede obligarte a partir un paso en dos pantallas:
  es el precio correcto.
- El control contiene **siempre el juego completo** del elemento. No hay forma de dar a una segunda
  persona un control «solo con lo suyo»: al guardar borraría lo de la primera. La salida es vaciar
  el saco en cada paso — un flujo copia lo recién entregado a su destino y lo quita del elemento.
- Los adjuntos de elemento **no tienen versiones ni metadatos**. No se puede saber quién subió qué
  ni validar que falte un documento. Solo queda el nombre del archivo y la fecha.
- Hay que **habilitar adjuntos en la lista**; vienen deshabilitados. Si no, la tarjeta no se
  renderiza y el diagnóstico desconcierta.

### 1.3 La coautoría lee y valida, pero NO escribe

Esto costó media hora de insistencia y semanas previas de dictar fórmulas para pegar a mano.

El MCP de coautoría conecta (hay que pasarle `cluster_category` / `environment_category: prod` en el
`connect`; sin eso devuelve **HTTP 422** y parece que la sesión está rota) y `sync_canvas` trae las
pantallas vivas. Parece que ya se puede autorar desde aquí. **No se puede.**

Escribir los `.pa.yaml` locales deja el cambio **en el servidor de la sesión** —se comprueba
volviendo a sincronizar: ahí está— pero **Studio no lo ve**, ni recargando la pestaña, y por tanto
nunca se publica. Peor: es **inconsistente**. Las pantallas **nuevas** sí aparecen; un contenedor
nuevo insertado dentro de una pantalla existente, no. Esa inconsistencia es justo lo que hace
perder el tiempo, porque el primer intento parece funcionar.

**El camino determinista, el único que hay:**

```
pac canvas unpack --msapp app.msapp --sources src --layout SourceCode
    → editar los .pa.yaml
pac canvas pack  --msapp nuevo.msapp --sources src --layout SourceCode
    → sustituir el .msapp dentro del .zip de la solución → importar → publicar
```

**`--layout SourceCode` es obligatorio en los dos.** Sin él, `unpack` usa el diseño antiguo y
escribe `.fx.yaml`, que es otro esquema y no sirve.

Y los fuentes tienen que venir de ese `unpack`, **con la versión de cada control**
(`Control: Foo@1.2.3`). Los del sincronizado de coautoría la pierden, y sin versión cambia el
pintado de toda la app. Comprueba que ningún `Control:` se quedó sin `@` antes de empaquetar.

**Procedimiento fiable, verificado 2026-10-04 (proyecto PDMS Submittals), para cambiar la app ya desplegada:**

```
pac solution export  --name <Sol> --managed false --path exp.zip --overwrite
pac solution unpack  --zipfile exp.zip --folder sol --packagetype Unmanaged
pac canvas unpack --msapp sol/CanvasApps/<app>_DocumentUri.msapp --sources msappsrc --layout SourceCode
    → editar SOLO lo necesario en msappsrc/Src/*.pa.yaml (p. ej. reemplazar un color),
      sin tocar las líneas `Control:` (conservan su @version)
pac canvas pack  --msapp nuevo.msapp --sources msappsrc --layout SourceCode
    → copiar nuevo.msapp SOBRE sol/CanvasApps/<app>_DocumentUri.msapp
pac solution pack   --zipfile imp.zip --folder sol --packagetype Unmanaged
pac solution import --path imp.zip --publish-changes
```

**Caveat que costó varias vueltas:** un `.msapp` empaquetado con `--layout SourceCode` **NO lo
sirve el reproductor hasta abrirlo una vez en Power Apps Studio (Editar), que lo valida**. Tras la
importación, el play sigue mostrando la versión vieja con el banner *"You're using an old version…
Refresh"* que no se va por más que recargues. La secuencia que cierra: importar → **abrir la app en
Studio** (valida; ahí ya se ve el cambio) → **Publicar** → el play directo y el play desde la
solución quedan correctos. `pac canvas pack` lo avisa: *"Canvas apps packed using yaml SourceCode
must be validated first by opening the app for edit within Power Apps studio."*

**Por qué NO basta la coautoría para desplegar:** `compile_canvas` deja el cambio en la sesión del
MCP, pero tras cualquier reconexión (p. ej. `HTTP 401 Invalid session state` por expiración) esa
sesión **se desincroniza de la pestaña de Studio del usuario**. Entonces el usuario publica su
versión de Studio —sin tus cambios— y el play no los muestra, aunque `sync_canvas` confirme que la
sesión del MCP sí los tiene. Las pantallas nuevas a veces sí llegan; las ediciones finas (un color)
casi nunca. Para desplegar de verdad: el método de solución de arriba, o que el usuario haga
Ctrl+R en Studio, **confirme visualmente el cambio en el lienzo** y recién entonces publique.

**El orden importa, y equivocarlo cuesta una publicación en falso** (medido el 2026-10-07): `connect`
→ editar los `.pa.yaml` → `compile_canvas` **PASSED** → el usuario pulsa Ctrl+R → confirma en el lienzo
→ guarda y publica. Si el Ctrl+R va ANTES de que la compilación pase, la pestaña recarga del servidor,
el usuario publica la versión vieja y todo parece haber salido bien: Studio no se queja y el usuario
dice «ya publiqué». Pedir Ctrl+R solo después del PASSED.

Y no se da por hecho: se **verifica contra el ambiente**. `exportar_solucion.ps1` y un `grep` sobre
`solucion/canvas/*/Src/*.pa.yaml` por algo que el cambio debía quitar o poner. Es el único control que
distingue «publicado» de «publicado con mis cambios».

**Para qué sí sirve la coautoría, y no es poco:**

- `sync_canvas` trae el estado vivo — es como se recupera lo que alguien editó a mano en Studio.
- `compile_canvas` y `get_appchecker_errors` **validan sin publicar**. En una sola pasada cazaron:
  `ModernIcon` usa `IconColor` y no `Color`; `Form` exige la palabra `Layout`; la variante de la
  tarjeta de adjuntos es `ModernAttachmentsEdit`; `ModernTextInput` usa `Type`, no `Mode` ni
  `MultiLine`; y una variable global que no estaba declarada en ninguna parte.

Eso vale mucho: cada una de esas habría sido una publicación fallida de varios minutos.

### 1.4 El `.msapp` guarda el YAML literal

`%QUALIFIED_DATACARD_FIELD_VALUE.ID%` **no** se resuelve al empaquetar: se guarda tal cual y lo
resuelve **Studio al abrir**, a partir de `DataField`. Si ves la macro literal en pantalla, el
problema está en `DataField`, no en la macro. (Comprobado abriendo el zip publicado.)

### 1.5 `pac canvas pack` no valida nada

Ni el YAML ni las propiedades de control. Deja pasar `Default: ={Value: "X"}` —que YAML lee como un
mapa— y el error solo aparece al abrir Studio. **Pasa cada `.pa.yaml` por un analizador YAML antes
de empaquetar y aborta si alguno falla.**

Tres trampas de sintaxis, una iteración cada una:

- **Un `: ` dentro de un escalar plano rompe el YAML.**
  `Items: =Office365Users.SearchUser({searchTerm: …})` necesita escalar de bloque (`|-`). Lo mismo
  le pasó a un `AccessibleLabel` que llevaba dos puntos en el texto.
- **Los nombres de columna llevan sus tildes**: `'Días de ejecución estimados'`, no sin ellas.
- **Un contenedor con altura fija no crece.** Un bloque nuevo no se veía porque la tarjeta medía
  520 y ya estaba llena: el contenedor exterior tenía scroll, la tarjeta no.

### 1.6 Una propiedad inválida rompe la compilación EN SILENCIO

`Url` en vez de `URL` en un `ModernLink` → `PA2108` → **el paquete del reproductor no se construye**,
pero el servidor sigue diciendo *Live* y la app sigue sirviendo la versión anterior. Dos horas
persiguiendo lo que parecía caché del navegador, incluso en incógnito.

**Los dos banners del reproductor dicen exactamente qué pasó:**

| Banner | Significa |
|---|---|
| «A new version of this app is coming» y nunca llega el botón | **no compiló** |
| «You're using an old version of this app… Refresh» | compiló; es caché de la pestaña |

Antes de escribir un nombre de propiedad, compruébalo con `describe_control`. Y usa
`get_appchecker_errors` antes de publicar: es gratis.

### 1.7 El esquema del origen está cacheado dentro de la app

La app guarda el esquema en `References/DataSources.json`. **Una columna nueva en SharePoint
devuelve blanco, sin ningún error**, hasta que se refresca el origen en Studio. Si un dato que
existe sale vacío, descarta esto primero.

### 1.8 Exportar trae lo publicado, no lo guardado

Tres veces en dos días un export trajo la versión anterior porque la app estaba guardada sin
publicar. **Publica antes de exportar**, y si un export sale raro, mira esto antes que nada.

### 1.9 Variables globales que nadie limpia

`scrDetalle` dejaba `gblCircSel` apuntando a la última circulación consultada y **nunca lo
limpiaba**. Reutilizarla para decidir si crear o actualizar habría producido esto: consultar el
detalle de una circulación, volver, crear una nueva y enviarla — y **sobrescribir la anterior**, en
silencio y sin recuperación.

**Una global que otra pantalla deja sucia no se reutiliza: se crea una nueva y se limpia en todos
los puntos de reinicio.** Y esa limpieza lleva prueba propia.

### 1.10 El estado que tiene que sobrevivir a un cambio de persona

La modalidad de revisión se elegía en una pantalla, viajaba en una variable global y la escribía
otra — las tres cosas dentro de **una sesión de una persona**. Al partir el proceso en dos roles,
quien elegía y quien enviaba pasaron a ser personas distintas en días distintos: la global llegaba
vacía y el `Coalesce(…, "Secuencial")` **convertía en secuencial toda circulación concurrente, sin
error y sin aviso**.

**Si un dato tiene que cruzar de una sesión a otra, va en la fila, no en una variable.** Y el valor
por omisión del `Coalesce` es justo lo que te impide enterarte.

### 1.11 La fórmula de la que cuelga todo se escribe larga

Cuando `scrResumen` pasó de crear a actualizar, el cambio se escribió como **dos ramas explícitas
de un `If`**, no como una expresión ingeniosa dentro de un solo `Patch`. De esa fórmula cuelga el
sistema entero: la claridad vale más que las líneas ahorradas.

### 1.12 Delegación: CERO advertencias, requisito obligatorio

**Ninguna app de lienzo de la ACP se da por terminada con una advertencia de delegación.** No es
preferencia ni "ya lo arreglamos luego": es requisito del usuario (fijado el 2026-10-04 en el
proyecto PDMS) y aplica a cada pantalla, cada fórmula, cada entrega. No vale "son pocas filas" ni
"es una bandeja personal": las listas crecen durante años y una fórmula no delegable trunca en
silencio a 500/2000 filas, y el error aparece en producción sin aviso.

**Cómo se verifica:** `compile_canvas` tiene que decir `Validation PASSED` sin ninguna línea
*Delegation warning*. Si dice FAILED solo por advertencias, sigue siendo FAILED.

**Lo que NO delega en SharePoint y cómo se reescribe** (todo verificado con el compilador):

| No delega | Se reescribe como |
|---|---|
| `CountRows(Filter(SP, …))`, `Sum`, `Average` | `ClearCollect(col, Filter(SP, predicadoDelegable))` en `OnVisible` y `CountRows(col)` |
| `CountRows(FormulaConNombre)` donde la fórmula es un `Filter(SP…)` | **igual que la anterior**: el analizador ve a través de la fórmula con nombre |
| `Columna.Value in [a, b]` | `Columna.Value = a \|\| Columna.Value = b` — dos igualdades sobre la misma columna Choice **sí** delegan |
| `Columna.Value <> x` | traer el conjunto con igualdad a una colección o `With` y filtrar el `<>` en local |
| `Switch(…)` / `If(…)` dentro del `Filter` | calcular el valor fuera con `With({v: Switch(…)}, Filter(SP, Col = v))` |
| `IsBlank(Columna)` sobre la lista | modelar un estado explícito ("Pendiente asignación") y filtrar por igualdad |
| `Lookup.Id = n`, `Lookup.Value = "x"` | **columna espejo numérica indexada** (`Revision_ID_Num`) escrita junto al lookup, y filtrar por ella |
| `Persona.Email = x` | columna espejo de texto indexada (`CDP_Email`, `AM_Email`), ya es el patrón de la ACP |
| `Filter('Biblioteca', '{IsFolder}' = true)` | un flujo que devuelve JSON; no un origen tabular |
| `UpdateIf`, `ForAll(…, Patch(…))` | `Patch(DS, ForAll(colLocal As c, {ID: c.ID, Campo: …}))` — una sola llamada, sin aviso |
| `condiciónDelCliente \|\| Col = x` dentro del `Filter` (ej. `drp = "(Todos)" \|\| Col.Value = drp`, `!miFlag \|\| Email = User().Email`) | **Compila y delega, pero SharePoint lo rechaza en ejecución** (ver abajo). Decidir fuera: `If(cond, tabla, Filter(tabla, Col = x))` encadenando `With` |

**El conflicto conocido con App Checker.** Las colecciones de solo lectura disparan el aviso
*CollectingReadOnlyTable* (Medium, rendimiento) y el Checker propone fórmulas con nombre. Seguirlo
**reintroduce la delegación**. Manda la regla de delegación: se dejan las colecciones y se escribe
un comentario en el `OnVisible` explicando por qué, para que nadie lo "arregle".

**Dentro de un `OnSelect`**, cuando el conjunto solo se usa ahí, `With({t: Filter(SP, …)}, …)`
evita la colección y tampoco emite advertencia.

**El patrón «filtro opcional» que compila, delega y falla igual.** `Filter(SP, cond || Col = x)`,
con `cond` calculada en el cliente (`drp.Selected.Value = "(Todos)"`, `IsBlank(txt.Text)`, una variable
de `With`), pasa el compilador sin aviso de delegación. En ejecución, Power Apps puede mandar el
booleano literal a SharePoint —`(true or Col eq 'x')`— y SharePoint responde **«The requested
operation is invalid. The query is not valid»** en toda la galería. Dos horas y dos hipótesis
falsas (columnas de varias líneas; comparar un Choice contra `""`) antes de dar con ello el
2026-10-04. La forma que funciona, verificada y con cero advertencias:

```
With({base: If(drp.Selected.Value = "(Todos)", SP, Filter(SP, Col.Value = drp.Selected.Value))},
With({bus:  If(IsBlank(txt.Text), base, Filter(base, StartsWith(Col2, txt.Text)))},
    SortByColumns(bus, "Fecha", SortOrder.Ascending)))
```

A SharePoint solo le llegan igualdades y `StartsWith` sobre columnas; la decisión de aplicar o no
cada filtro la toma la fórmula fuera del `Filter`. Los `Filter` anidados y el `If` entre tablas
delegan igual. Y cuando el síntoma sea ese mensaje, **el Monitor muestra el `$filter` enviado**:
léelo antes de tocar nada.

**Cuando faltan columnas espejo**, se piden y se crean antes de seguir —se puede desde la consola
del navegador con `createfieldasxml` (`Type="Number" Decimals="0" Indexed="TRUE"`) o con
`Add-PnPFieldFromXml`— y después hay que refrescar el origen en Studio (§1.7). No se deja la
fórmula no delegable "mientras tanto".

Mídela, no la supongas: compilar tras cada pantalla, y **una fórmula que se sabe que no delega**
como sonda para comprobar que el analizador está vivo. Un comprobador que no avisa de nada puede
estar apagado.

### 1.13 Selector de personas: NO uses el ComboBox clásico con un conector

Un `Classic/ComboBox` con `Items = Office365Users.SearchUserV2({searchTerm: Self.SearchText}).value`
—el patrón de todos los tutoriales— **mostraba el flyout vacío** en la app PDMS (2026-10-04): se
escribía, la búsqueda devolvía resultados, y la lista se veía en blanco. `Color`, `Fill`,
`HoverColor`, `DisplayFields` y `SearchFields` estaban correctos; cambiarlos no sirvió de nada.

**Cómo se aisló** (y es el método, no el caso): una etiqueta temporal **al lado del control**
que imprimiera lo que el control veía:

```
"SearchText=[" & cmb.SearchText & "]  resultados=" &
IfError(Text(CountRows(Office365Users.SearchUserV2({searchTerm: cmb.SearchText, top: 20}).value)),
        "ERROR " & FirstError.Message) &
"  seleccionado=[" & Coalesce(cmb.Selected.DisplayName, "") & "]"
```

Dio `SearchText=[jlmunoz] resultados=1 seleccionado=[]`: el texto llegaba, el conector respondía,
el flyout no dibujaba. Con eso la decisión fue inmediata y sin más hipótesis.

**La solución que funciona:** caja de texto + galería. `TextInput` con `DelayOutput = true`,
`Gallery` con `Items = Office365Users.SearchUserV2({searchTerm: txt.Text, top: 10}).value`,
visible solo con `Len(txt.Text) >= 2`, filas con `DisplayName` y `Mail` en etiquetas normales,
`OnSelect = Set(gblElegido, ThisItem)`, y una etiqueta "Seleccionado: …" que confirma. El botón
que consume la selección lee la variable, no el control. Para selección múltiple, la galería
agrega a una colección en vez de `Set`.

Dos detalles de YAML que volvieron a morder al escribirlo: `{searchTerm: x, top: 10}` y
`"Seleccionado: "` llevan `: ` y **rompen un escalar plano** —van en bloque `|-` (§1.5)—.
Antes de compilar, pasa un script que convierta a bloque toda propiedad de una línea cuyo
valor contenga `: `; cuesta menos que dos iteraciones del compilador.

**Regla general que deja esto:** cuando algo "no se ve", separa primero **datos** de
**presentación** con una etiqueta de diagnóstico al lado del control. Si los datos están y el
control no los dibuja, no se depura el control: se cambia por uno que dibuje con etiquetas.

### 1.14 Todo dato en pantalla lleva su rótulo, y el vacío se ve como vacío

Regla del usuario (2026-10-04), vista repetirse en varias apps: **un valor suelto no se distingue
de un hueco**. Una fila que dice `CT-2026-14` no le dice nada a quien no sabe que ahí va el
contrato; y si el campo está vacío, la fila queda muda y nadie se entera de que falta un dato.

- **Rótulo siempre**: `"Contrato: " & valor`, o un rótulo pequeño encima de la caja. En filas de
  galería, el rótulo va en la misma línea (`Sección: 03 30 00 · Fecha límite: 19-oct-2026`).
- **Vacío visible**: `Coalesce(valor, "—")`. Para fechas, `If(IsBlank(f), "—", Text(f, "dd-mmm-yyyy"))`
  (un `Text()` de fecha vacía devuelve `""`, no `"—"`). Nunca `"(sin descripción)"` ni textos
  distintos por campo: una sola marca, el guion largo, para que el ojo la reconozca.
- **Cajas de solo lectura** (`TextInput` con `DisplayMode.View`) **no son etiquetas**: necesitan
  su rótulo encima igual que un campo editable. Es el patrón que llegó sin rótulos en dos
  pantallas de la app PDMS.
- Las excepciones son las **tablas con encabezado de columna**: ahí el encabezado es el rótulo.
  Pero las columnas vacías siguen mostrando `—`.
- En YAML, `"Contrato: "` lleva `: ` → la propiedad va en bloque `|-` (§1.5). El normalizador
  de escalares planos lo resuelve antes de compilar.

### 1.15 Colecciones enriquecidas: tres trampas que compilan hasta que no

Patrón útil para una bandeja: `ClearCollect(col, Filter(SP, delegable))` y luego
`AddColumns(col, rev, LookUp(OtraLista, ID = ColumnaId))` para pegarle a cada fila su registro
padre. Funciona, delega y no da avisos. Pero (2026-10-04, app PDMS):

1. **Dentro de la colección los campos llevan su nombre LÓGICO.** Contra la lista escribes
   `No_Entregable` y `Descripción`; dentro de `col.rev` son `NoEntregable` y
   `Descripci_x00f3_n`. Las columnas cuyo nombre lógico coincide con el de mostrar siguen
   funcionando, lo que hace que el error parezca aleatorio. `get_data_source_schema` muestra
   los dos nombres: míralo antes de escribir contra una colección.
2. **No asignes a una variable global un registro anidado de la colección**
   (`Set(gblRevision, ThisItem.rev)`): el compilador infiere para la variable ese tipo más
   pobre y **rompe todas las fórmulas de las demás pantallas** que leen la variable: 52 errores
   de golpe en controles que nadie había tocado. La variable se llena siempre desde la lista:
   `Set(gblRevision, LookUp(PDMS_SUB_Revisiones, ID = ThisItem.Revision_ID.Id))`.
3. **`Coalesce` sobre columnas dentro del predicado del `LookUp` rompe la delegación**
   (`LookUp(SP, ID = Coalesce(ColA, ColB))`). Calcula primero la clave como columna local
   —`AddColumns(col, revId, Coalesce(ColA, ColB))`— y después `LookUp(SP, ID = revId)`.
   `Coalesce` sobre un escalar global (`gblX.Campo`) sí delega.

Y lo que ya sabíamos: el registro que va a un `Patch` tiene que ser el **puro** de la lista, sin
columnas añadidas; se vuelve a leer con `LookUp(..., ID = ThisItem.ID)` antes de parchear.

### 1.15b Todo `TextInput` lleva `HintText` en español y `Default: =""`

Un `Classic/TextInput` sin `Default` arranca con el texto literal **«Text input»** (es su valor por omisión,
lo dice `describe_control`), no vacío. Se vio en la Lista Master INI (2026-10-06): la caja de búsqueda de
personas nacía con «Text input», `Len(txt.Text) >= 2` era verdadero y la galería de resultados se abría sola
tapando los controles de abajo. Regla: toda caja de captura lleva `Default: =""` (o el valor del registro) y
`HintText` en español; un script que recorra los `.pa.yaml` y lo agregue cuesta menos que verlo en Studio.

Un `Classic/TextInput` sin `HintText` muestra el placeholder por defecto de Power Apps, **«Text
input» en inglés**. Regla del usuario (ACP, español): todo campo de captura lleva `HintText`
explícito en español. Revisa la pantalla entera, no solo el campo que te señalaron:
`get` de todos los TextInput y comprueba que ninguno quede sin `HintText` o con texto en inglés.
Los de solo lectura (`DisplayMode.View` con `Default` siempre con valor) no muestran placeholder,
pero por consistencia tampoco está de más. Y recuerda: un `HintText` con `: ` va en bloque `|-`.

### 1.16 Filas de galería clicables: botón transparente, no `Select(Parent)`

En la bandeja del SM (2026-10-04), cuya galería se alimenta de una colección enriquecida con
`AddColumns`, tocar una fila daba en ejecución **«Select of a control that is within a container
control, such as a gallery, from outside the container»** sobre las etiquetas con
`OnSelect = Select(Parent)` — el mismo patrón que funciona en las demás galerías de la app.
No encontré la causa raíz y no la busqué más: el patrón alternativo es mejor de todos modos.

- Quitar los `Select(Parent)` **no basta**: una etiqueta sin `OnSelect` **no** pasa el clic a la
  galería (lo comprobamos: la fila dejaba de responder).
- **Patrón que funciona:** un `Classic/Button` transparente como **último hijo** del template,
  del tamaño de la fila (`Fill`, `Color`, `HoverColor` = `Color.Transparent`, `HoverFill` con
  alfa 0.06 para que se note), con la acción en su `OnSelect`. Los demás hijos de la fila llevan
  `OnSelect = Select(btnFila)`: `Select` entre controles **del mismo** contenedor sí está
  permitido, y así toques donde toques dispara el botón.
- Para **selección múltiple** (toggle agrega/quita de una colección), no uses botón+`Select`: pon la
  fórmula de toggle DIRECTA en el `OnSelect` de cada control de la fila (fondo, etiquetas y una
  marca `+`/`✓`), usando `ThisItem`. Sin `Select` de por medio funciona siempre; y da a la galería
  de resultados una **banda propia** en el layout para que no tape los campos de debajo
  (instrucciones, botón) cuando queda abierta.
- Si la galería es de **selección** simple (un panel de lectura depende de la fila elegida), el botón
  hace `Set(gblSel, ThisItem)` y todo lo que antes leía `gal.Selected` lee `gblSel`; se limpia en
  `OnVisible` y tras cada acción. No dependas de que `gal.Selected` cambie al pulsar un botón hijo.
- Residuo de Studio: tras quitar una propiedad por coautoría, Studio puede seguir marcando el
  control con el error viejo mostrando `false`. Darle a esa propiedad un valor explícito nuevo
  (`Select(btnFila)`) la hace reevaluar y limpia la marca.

### 1.16b `Select(botónOculto)` desde `OnVisible` no es una forma fiable de ejecutar código

En el Gantt de la Lista Master INI (2026-10-07) toda la matemática vivía en el `OnSelect` de un botón con
`Visible = false`, y `OnVisible` terminaba con `Select(btnRecalcular)`. En Studio parecía bien; en ejecución
la pantalla abría **vacía**: `Select` **encola** el `OnSelect` del destino (lo dice la documentación) y, con
el botón oculto al abrir la pantalla, no llegó a correr. Los datos estaban (se comprobó por REST).

**Regla:** el código que una pantalla necesita al abrir va **inline en `OnVisible`**. Si varios botones
repiten el mismo bloque, que lo repita un generador (`scripts/generar_gantt.py` inyecta `RECALCULAR` en
`OnVisible` y en cada botón); no un botón oculto. `Select` queda para lo que es: propagar un clic real
entre controles de la misma fila (§1.16).

### 1.16c `With(...)` envolviendo el `Items` de una galería devolvió 0 filas en ejecución

Gantt de la Lista Master INI (2026-10-07): `Items = With({f: Coalesce(drp.Selected.Value, "(Todos)")}, SortByColumns(Filter(col, ...), ...))`
compilaba sin avisos y la **misma** expresión evaluada en una etiqueta daba 3 filas, pero la galería mostraba 0
(`AllItemsCount = 0`). Quitar el `With` y poner las condiciones directas en el `Filter` (el patrón de siempre:
`drp.Selected.Value = "(Todos)" || Col = drp.Selected.Value`) lo arregló al instante. No se encontró la causa
raíz y no se buscó más.

**Regla:** en el `Items` de una galería, nada de `With`. Los valores de los filtros se leen directamente de
los controles. Y el método que lo aisló en tres pasos es el de §1.13: una etiqueta de diagnóstico que
evalúe por separado cada pieza de la fórmula (`CountRows(Filter(...))`, `CountRows(SortByColumns(...))`)
junto a `gal.AllItemsCount`; cuando las piezas dan filas y la galería no, el problema es la galería.

### 1.16d Si `compile_canvas` dice que `If` o `RGBA` "no son funciones", la sesion esta rota

Lista Master INI (2026-10-07): una compilacion devolvio **19 481 errores** del tipo `'RGBA' is an unknown
or unsupported function`, `'If' is an unknown or unsupported function`, `'Set' is a recognized but not
supported function` y cientos de `Name isn't valid` sobre nombres obvios. Ninguno era real: el codigo
habia compilado limpio minutos antes.

**Como se reconoce:** el compilador niega funciones del lenguaje base (`If`, `IsBlank`, `Set`, `RGBA`,
`ColorValue`, `Date`). Ninguna edicion puede provocar eso. Es la sesion de autoria del servicio sin su
contexto (pariente del warning *No active coauthoring canvas designer session* y de §1.3).

**Que hacer, en este orden:** `connect` otra vez; si sigue, pedir al usuario **Ctrl+R en la pestaña de
Studio** y volver a compilar. En este caso bastaron las dos cosas y la misma carpeta paso a
`Validation PASSED`. Lo que NO hay que hacer es "arreglar" las formulas que el compilador senala: se
rompe codigo bueno persiguiendo un fantasma.

### 1.17 Una named formula de COLOR no resuelve en el reproductor (sale negro)

Un `=Theme = { Navy: ColorValue("#.."), Field: ColorValue("#..") }` en `App.Formulas` funciona en la
vista previa de Studio (F5) pero **`Theme.Field`, `Theme.Navy`, etc. salen NEGRO en la app publicada
(play)**. Confirmado dos veces en PDMS Submittals: la última, un `Rectangle` de nivel raíz con
`Fill: =Theme.Field` — sin galería, sin `ThisItem` — negro en el player; el mismo control con
`ColorValue("#F4F4F4")` literal, bien. No es solo el caso galería+`ThisItem`; es el player no
resolviendo la named formula de color.

**Regla:** CERO `Theme.*` (ni ninguna named formula) en propiedades de color. Escribe el
`ColorValue("#hex")` literal en cada control. Puedes dejar la definición en `App.Formulas` sin uso,
es inofensiva, pero no la referencies para colores.

**Trampa de diagnóstico que costó una ronda entera:** convertir las referencias a literal y "no ver
cambio" NO prueba que la named formula sirva. Dos cosas lo enmascaran: (1) si lo subiste por
coautoría, probablemente no se desplegó (§1.3); (2) si el hex elegido ya era casi negro (p. ej.
#092162), el literal correcto tampoco se distingue del negro del bug. Despliega por la vía de
solución (§2.1) y usa un hex claramente legible para comprobar.

### 1.18 Cabecera estándar de las apps INI: el mismo componente y el mismo logo siempre

Regla del usuario (2026-10-06): **todas las apps de lienzo de INI llevan la misma cabecera**, para que se
reconozcan como una familia. No se rediseña por app; se copia.

- **Plantilla**: `assets/cmpHeader.pa.yaml` de este skill (componente `cmpHeader`, `AccessAppScope: true`,
  1366×70, fondo `ColorValue("#092162")`). Propiedades de entrada `ShowBack` (Boolean) y `TitleText` (Text).
  Hijos: fondo, `imgLogo`, `btnBack` (`Back()`, X 232), `lblTitle` (Open Sans Semibold 22, blanco, X 280),
  `lblUsuario` (`User().FullName`, a la derecha), `icoHome` (`Navigate(scr_Inicio)`) e `icoRefresh`
  (los `Refresh(...)` de los orígenes de la app: **es lo único que se adapta por app**, junto con el nombre de
  la pantalla de inicio).
- **Logo**: `assets/logo_acp_bw.png` — letras blancas sobre fondo transparente, 180×34 en X 24, Y 18. Es el
  mismo recurso `logo_acp_bw` de la app PDMS (ING-008); no usar otra versión ni otro color.
- **Cómo se mete**: la coautoría (MCP) **no sube recursos multimedia**, así que la plantilla lo lleva
  incrustado en `Image` como data URI (`="data:image/png;base64,..."`, ~12 KB); compila y se pinta sin
  registrar nada. Si la app se autora en Studio, vale igual subirlo en Multimedia como `logo_acp_bw` y poner
  `Image: =logo_acp_bw`. Las dos formas son equivalentes; la data URI es la que no depende de nadie.
- **Instanciación** en cada pantalla, siempre con el mismo nombre de patrón:

```yaml
- cmpHeaderInicio:
    Control: CanvasComponent
    ComponentName: cmpHeader
    Properties:
      Fill: =ColorValue("#092162")
      Height: =70
      ShowBack: =false          # true en todas las demás pantallas
      TitleText: ="Título de la pantalla"
      Width: =1366
```

- **Paleta que acompaña a la cabecera** (hex literal en cada control, §1.17): Navy `#092162`, Chrome
  `#003E6B`, fondo de pantalla `#F4F4F4`, texto `#201F1E`, atenuado `#605E5C`, borde `#C8C6C4`, fila
  seleccionada `#D0DBE3`, Ok `#107C10`, Warn `#F2A900`, Danger `#A4262C`. Fuente `Font.'Open Sans'`.

### 1.19 App NUEVA por coautoría: sí funciona, y lo que el compilador exige (2026-10-07, Estatus INIC-IE)

Para una app **recién creada en blanco**, `compile_canvas` sobre una carpeta con `App.pa.yaml`, el componente
`cmpHeader.pa.yaml` y las pantallas **empujó todo a la sesión y Studio lo mostró al recargar** (7 pantallas, el
`OnStart`, el componente con el logo). El usuario guardó desde Studio y quedó. La inconsistencia de §1.3 aplica a
**ediciones finas sobre pantallas existentes**; una app completa nueva es el caso bueno. Requisitos y trampas:

- **Coautoría apagada por defecto**: `connect` devuelve *"Coauthoring is not enabled for this app"*. Se activa en
  Studio → Configuración (engrane abajo a la izquierda) → Actualizaciones → pestaña **New** → *Coauthoring*; Studio
  guarda y recarga solo.
- **`pac canvas list` no da el ID de la app** y `canvasapp` en Dataverse devolvió vacío. El ID sale de la URL de
  Studio al abrir la app desde make.powerapps.com (`app-id=...%2Fapps%2F<GUID>`).
- **`sync_canvas` no puede escribir en rutas de OneDrive** (*Access to the path ... is denied*). Sincroniza y compila
  desde el scratchpad y copia los fuentes a la carpeta del proyecto después.
- **Los orígenes de datos tienen que estar agregados en Studio** (Agregar datos) antes de compilar: el MCP no los crea
  y `list_data_sources` los ve en cuanto Studio los agrega, aunque la app no esté guardada.
- Lo que el compilador rechazó, en orden de aparición: `Rectangle` **no tiene** `Radius*` (sí los tienen botones y
  cajas de texto); `Navigate` **no se permite en `OnVisible`** ("would automatically always navigate away"): la
  guardia de rol se hace con un rectángulo + etiqueta de bloqueo como **últimos hijos** con `Visible = !gblEsAdmin`;
  **los nombres de control son únicos en toda la app**, no por pantalla; `Icon.Hierarchy` no existe (`Icon.Items` sí);
  `Filter(Table({...}), false)` para una colección vacía tipada da aviso: usar `ForAll(Sequence(0), {...})`.
- **`Classic/DropDown` no acepta `Value` en YAML** (*Unknown property 'Value'*). Para una tabla se proyecta la
  columna: `Items: =AddColumns(SortByColumns(Filter(SP, ...), "Orden"), Value, Title)`; compila sin aviso de
  delegación y `.Selected.ID` / `.Selected.Title` siguen disponibles. `AllowEmptySelection: =true` y `Default: =""`
  para "sin selección".
- **El flyout del `Classic/ComboBox` también sale en blanco sobre una tabla de SharePoint** (no solo con el conector
  de §1.13): barra de scroll, cero texto. Para elegir de un catálogo, `Classic/DropDown` con `AddColumns`; para buscar
  personas, caja + galería (§1.13).
- `Classic/Toggle` (no `Toggle`, que es el moderno con `Checked`/`Label`) para tener `Default`, `Value`,
  `TrueText`/`FalseText` y `TrueFill`/`FalseFill`.
- App Checker: `CountRows(gal.AllItems)` → `gal.AllItemsCount`; una colección que solo se usa dentro de un `OnSelect`
  → `With({t: Filter(...)}, ...)`. Con eso, cero incidencias.
- **El servidor no respeta el orden de hijos (z-order) de tu YAML para un control que cambió de tipo** (p. ej.
  ComboBox → DropDown con el mismo nombre): lo recoloca y puede quedar **detrás** del rectángulo de su panel, invisible
  en la vista previa aunque compile. `sync_canvas` lo delata (el control aparece en otra posición de la lista).
  Solución: **renombrar el control**; el servidor lo trata como nuevo y lo añade al final (encima). Los controles nuevos
  sí conservan el orden del archivo.
- El campo mostrado de un `Classic/DropDown` se expresa en YAML como **`Items.Value: =Title`** (lo escribe el servidor
  al sincronizar). `AddColumns(..., Value, Title)` también funciona y es lo que se usó.
- `Text(x, "0%")` **no multiplica por 100** en este reproductor: 0.25 salió "0%". Usar `Text(Round(x * 100, 0)) & "%"`.
- **Insertar un control en medio de la lista de hijos también desordena**: el servidor mantiene su orden para los
  controles existentes y manda al final los que no casan por posición (un rectángulo de panel acabó encima de sus
  hijos). La forma limpia de **reordenar una pantalla es renombrarla** (`scr_AdminRoles` → `scr_Roles`, actualizando
  los `Navigate`): el servidor la recrea completa con el orden del archivo y elimina la vieja. Para añadir controles
  sin renombrar, ponlos **al final** de la lista de hijos (antes de la capa de bloqueo, que también hay que mover al final).
- **Acceso desde la app**: `PowerAppsforMakers.EditAppRoleAssignment(appId, {put: Table({properties: {roleName:
  "CanView", principal: {email, id, type: "User", tenantId}, NotifyShareTargetOption: "Notify"}})})` comparte la app;
  `{delete: Table({id: "/providers/Microsoft.PowerApps/apps/" & appId & "/permissions/" & objectId})}` la retira;
  `Office365Groups.AddMemberToGroup(groupId, upn)` mete a la persona en el grupo M365 del sitio. Corre con las conexiones
  de quien pulsa (debe ser copropietario de la app y dueño del grupo). El `id`/`tenantId` del principal salen de
  `Office365Users.SearchUserV2` (`Id`) o `UserProfileV2` (`id`); el tenant, de la configuración OpenID del dominio.
- La **sonda** de §1.12 funciona: `CountRows(Filter(SP, ...))` en una etiqueta produjo *Delegation warning*, así que
  un PASSED sin avisos es fiable.

---

### 1.20 Los valores por defecto de los controles: la causa más frecuente de un defecto visual

En una sola jornada de retoque visual, **siete propiedades que nadie declaró** explicaron siete
síntomas distintos. El patrón se repite tanto que conviene tenerlo como lista de comprobación:

| Control | Propiedad | Por defecto | Qué provoca si no se declara |
|---|---|---|---|
| `ModernText` | `PaddingTop` / `PaddingBottom` | **5** | el texto no cabe en su `Height` → **flechas de desplazamiento** |
| `GroupContainer` | `Height` | **200** | desborda a su padre |
| `GroupContainer` | `LayoutMinHeight` / `LayoutMinWidth` | **100 / 250** | un separador de 1 px exige 100 de alto |
| `GroupContainer` | `DropShadow` | **Light** | halo difuso alrededor de **cada** contenedor |
| `Gallery` | `FillPortions` | **1** | absorbe el espacio sobrante y **se estira** |
| `Form` | `NumberOfColumns` | **3** | sus tarjetas ocupan **un tercio** del ancho |
| `Attachments` | `Width` / `Height` | **330 / 300** | el botón queda en una franja estrecha |

**La regla:** cuando generas controles con un script en lugar de arrastrarlos en Studio, **se hereda
todo lo que no declaras**, y los valores por defecto de Power Apps están pensados para un control suelto
en una pantalla vacía, no para una fila de 64 px. Studio escribe todas las propiedades; un script, solo
las que uno recuerda.

**El atajo que ahorra horas:** antes de depurar un control nuevo, **compáralo con uno equivalente que ya
funcione en la app**. Los textos bien construidos del proyecto ya llevaban el relleno a cero desde el
primer día; mirar uno de ellos habría ahorrado cuatro despliegues y cinco idas y venidas con el usuario.

**Y el barrido que detecta el caso más común**, un texto que no cabe en su caja:

> un `ModernText` sin `PaddingTop` declarado cuyo `Height` sea menor que `Size × 1,35 + 10`

En este proyecto encontró 17 controles con el defecto latente, entre ellos los títulos de cabecera de
cinco pantallas. No se veían porque el resto de la pantalla tenía bastante ruido; al limpiarla,
aparecieron todos a la vez.

### 1.21 Mirar la pantalla no es opcional

Tres defectos de esta jornada **no se deducen del YAML**: un texto truncado —`Wrap: =false` solo corta
cuando el texto no cabe, y eso depende de cuántos botones tenga al lado—, unas flechas de
desplazamiento, y un contenedor estirado. Los tres se vieron en el reproductor en segundos.

Y al mirar, **comprobar primero el banner**: *«You're using an old version of this app. Refresh»*
significa que estás juzgando la versión anterior. Me pasó cuatro veces en una tarde, y dos de ellas
fotografié lo viejo creyendo que era lo nuevo.

Para verificar sin navegador: `pac canvas download` trae el `.msapp` publicado y se puede comprobar el
contenido exacto. Dice si el cambio llegó, no si se ve bien.

## 2 · Soluciones y flujos

### 2.1 El idioma de despliegue

Exportar sin administrar → sustituir el JSON o el `.msapp` **dentro del `.zip`** → reimportar con
`--publish-changes`.

Sirve para **modificar**. **No sirve para crear** un flujo nuevo: habría que tocar
`customizations.xml` y `Solution.xml` a mano. Un flujo nuevo se crea en el portal con un esqueleto
mínimo —para que Dataverse le asigne GUID y referencias— y después se le sube la definición
completa por JSON.

Al crearlo, **elige las conexiones desde las referencias de la solución**. Si las eliges del
desplegable normal del diseñador, crea referencias `new_*` **fuera de la solución** y en producción
apuntarán a algo que no existe.

### 2.2 Compara lo vivo contra el repo ANTES de subir

El repo es lo que crees que hay; el export es lo que hay. Normaliza ambos JSON y haz el diff. Si
aparece algo que no es tu cambio, **alguien tocó el flujo en el portal** y copiar el archivo del
repo encima lo perdería sin decir nada.

Y lee el diff de verdad. Si tu cambio era de estados y aparece **una línea de HTML**, es un error
de edición, no una mejora — salvo que puedas señalar carácter a carácter qué cambió y por qué.

### 2.3 Los disparadores de sondeo se quedan mudos tras cada importación

Después de **cada** importación hay que apagar y encender los flujos de sondeo para que avance la
marca de agua. Si no, no se vuelven a disparar y **no hay ningún error que lo delate**. `pac` lo
insinúa: *«The original workflow definition has been deactivated and replaced»*.

### 2.4 El reenganche del disparador

Un flujo que **modifica la lista que lo dispara** se vuelve a disparar a sí mismo. Se ataja con una
condición de disparador que la primera acción invalida: `Estado = 'X'` **y** `FechaAsignacion`
vacía, donde la primera acción rellena esa fecha.

Verificado: dos pasos, dos ejecuciones, ninguna duplicada.

### 2.5 Variables de entorno

- **No se registran en `solution.xml`**: se recogen de `environmentvariabledefinitions/<nombre>/`,
  así que se pueden crear por cirugía de zip.
- Cada parámetro necesita su bloque **`metadata.schemaName`**. Sin él, Power Automate se queda con
  el `defaultValue` y **el flujo miente en silencio**.
- `runtimeSource` debe ser `embedded` cuando el disparador no es de tipo Request.
- El selector del portal puede negarse a abrir la variable (*«We are unable to find the list»*)
  porque resuelve la lista a través de una conexión: si esa conexión no responde, no deja ni editar
  el campo. Se escribe por la API de Dataverse, que además **no deja los flujos en borrador**.
- **Enlazar orígenes por variable de entorno vuelve premium una app de lienzo.** Con enlace literal
  basta la licencia de M365. El precio: la app escribe siempre en las listas que lleva escritas
  dentro del `.msapp`, también cuando corre en el ambiente de pruebas — y entonces el flujo de
  pruebas busca la fila en su propia lista y da *not found* sin más pista.

### 2.5b Una variable sin fila de valor impide ENCENDER el flujo que la referencia

Dejar una variable de entorno «para después» no es gratis. Si un flujo la nombra y la variable no
tiene fila de valor, la solución importa sin problema y el flujo falla al encenderlo:

```
XrmEnvironmentVariableAttributeNotFound
Attribute 'value' was not found for environment variable 'ini_LM_PBI_DatasetId_SR'.
```

Y **cadena vacía no sirve**: Dataverse no guarda una fila de valor vacía, así que la variable queda
igual de huérfana que si no se hubiera tocado. La salida es un **centinela explícito** y una guarda
que lo trate como «sin configurar»:

```json
"value": "SIN_MODELO"
```
```
@or(empty(parameters('... (ini_LM_PBI_DatasetId_SR)')),
    equals(parameters('... (ini_LM_PBI_DatasetId_SR)'), 'SIN_MODELO'))
```

El centinela tiene además la ventaja de verse en el portal: quien abra la variable entiende por qué
el flujo termina cancelado, cosa que un vacío no cuenta. Vale para todo flujo que se despliega antes
de que exista el origen que va a consumir.

Relacionado: **importar una solución apaga el flujo cuyo definición cambia** (*The original workflow
definition has been deactivated and replaced*). Los flujos que no cambian conservan su estado. Tras
cada importación se revisan los estados con `pac org fetch` sobre `workflow` y se vuelven a encender
los que corresponda.

### 2.6 Una variable de entorno huérfana parece configuración vigente

Un dato se mudó de una variable de entorno a una lista —el correo de un rol, que así se mantiene sin
tocar la solución—. Se creó la lista, se cambiaron los flujos, la app empezó a leerla. **La variable
nunca se retiró.**

Semanas después, preparando un despliegue, la vi en la solución, di por hecho que alguien la leía y
estuve a punto de propagarla a producción con su valor de pruebas dentro, avisando de que había que
confirmar el real. No había nada que confirmar: ningún flujo la lee desde hace semanas.

**Cuando un dato se muda de sitio, retirar la fuente vieja es parte de la mudanza**, no una limpieza
para después. Y antes de dar por buena una variable, `grep` de su nombre en los flujos: si no aparece,
no es configuración, es escombro.

El patrón bueno del caso, por si sirve: el flujo lee el rol de la lista y **cae a un correo de soporte
si la lista viniera vacía**, para no quedarse nunca sin destinatario.

### 2.7 Desplegar a producción no es encender un interruptor

Antes de activar nada en producción, comprueba **tres cosas que no se ven desde el número de versión**:

- **Qué tiene dentro de verdad.** Una solución administrada no se puede exportar, así que la versión
  es lo único visible — y no cambia si importas sin subirla. Mira la fecha del último despliegue
  documentado, no el número.
- **Si dos ambientes apuntan a las mismas listas**, no pueden estar los dos encendidos: cada fila se
  procesaría dos veces. Es la razón por la que alguien apagó algo, y conviene saberla antes de
  desencenderlo.
- **El modo de prueba contra los datos que hay.** `ModoPrueba = NO` con datos de prueba dentro de las
  listas significa que cualquier movimiento sale a personas reales. **Limpiar va antes de encender.**

Y al importar una administrada, **sube la versión primero** (`pac solution online-version`): con la
misma versión la actualización no es fiable.

Una variable que falta en el archivo de despliegue llega con su `defaultValue` —vacío— y el flujo que
la usa falla sin decir por qué. Compara la lista de variables de la solución contra la del settings
antes de cada despliegue; las que nacieron después del último son justo las que faltan.

### 2.8 Importar una solución ACTIVA los flujos nuevos

Los flujos **nuevos** de una solución llegan activados; los que ya existían conservan su estado. Si
estás desplegando a un ambiente que debe quedarse apagado, **cuenta con tener que apagarlos a mano**:
no hay comando en `pac` para cambiar el `statecode` de un flujo.

### 2.9 Una capa no administrada eclipsa toda actualización, en silencio

Tocar un componente de una solución administrada en producción —renombrar la app, por ejemplo— crea
una **capa no administrada** sobre él. Esa capa tiene prioridad, así que **ninguna importación
posterior reemplaza ese componente** y la importación no da ningún error: la solución sube de
versión, los demás componentes entran, y ese se queda congelado.

**Cómo se detecta** (y es la única forma fiable, porque la tabla de capas devuelve vacía por consulta):

```
pac org fetch --environment <prod> --xmlFile app.xml   # canvasapp: name, appversion
```

Si el `appversion` de producción es anterior al `<AppVersion>` del `customizations.xml` del paquete,
hay una capa. **Se quita solo desde el portal**: la solución → el componente → ⋮ → *See solution
layers* → *Remove unmanaged layer*, y después reimportar.

**Lo que la capa hace, con precisión:** no impide que el componente **llegue** — la importación lo
instala en su capa administrada — sino que se **vea**. Por eso reimportar no arregla nada y por eso
alguien encadenó tres importaciones sin entender por qué no pasaba nada. En cuanto se quita la capa,
**el componente que ya estaba importado emerge solo**: el `appversion` salta sin necesidad de volver a
importar. Comprueba antes de reimportar; lo más probable es que ya esté hecho.

**La regla:** no tocar nada de una solución administrada en producción, ni siquiera renombrar. Un
cambio cosmético de un minuto dejó una app imposible de actualizar durante meses sin que nada avisara.

> `pac org fetch` sirve para esto y para ver el `statecode` de los flujos. **`pac env fetch` no
> existe** y falla con `XmlException`, lo que es fácil confundir con «no se puede consultar».

### 2.10 Columna-marca en vez de llamar al flujo desde la app

Cada persona que invoca un flujo necesita permiso de ejecución sobre él. Eso costó un día entero,
dio `0x80048306`, no se arregló con la asociación app↔flujo y acabó en co-owners que siguen siendo
deuda.

**Con una columna-marca el flujo corre como su dueño y nadie necesita permiso sobre nada.** El
patrón: disparador por modificación, condición sobre la marca, y **limpiar la marca como primera
acción, antes de leer nada**. Al revés, una respuesta que llegue entre medias apagaría su propia
marca y el proceso quedaría colgado para siempre; limpiando primero, lo peor que pasa es una
evaluación de más, que es inocua si el flujo es idempotente.

De paso, la asociación app↔flujo no hay que rehacerla tras cada importación, porque no existe.

El precio es la latencia del sondeo: hasta un minuto. Avísalo en pantalla.

**Por qué esto es OBLIGATORIO con ALM managed (lección PDMS Submittals, 2026-10-05):** una app de lienzo que llama un flujo con conexión de **invocador** (`runtimeSource: invoker`, el modo normal de un trigger PowerApps V2) guarda la asociación app↔conexiones del flujo en el `.msapp`. Al empaquetar/importar esa asociación **se rompe** (el `pac canvas pack` no la codifica en los `.pa.yaml`; cada import "reemplaza" el flujo), y en ejecución la app lanza **`InvokerConnectionOverrideFailed: failed to parse invoker connection from trigger`** — el flujo **ni corre**. El parche conocido (quitar y re-agregar el flujo a la app en Studio) funciona en DEV, pero **en PROD la solución es managed y NO deja editar la app → el parche es imposible y el error queda clavado**. Por eso, para cualquier app que vaya a desplegarse managed, **NO llamar flujos desde la app**: disparador automático (SharePoint) + condición de marca/estado. Los flujos automáticos no tienen asociación con la app, corren con la conexión de su **connection reference** (que SÍ se liga por ambiente aunque la solución sea managed) y migran limpio.

**Contrapartida del remitente:** un flujo automático manda el correo desde la cuenta de la **connection reference**, no desde el usuario que actuó. Si se necesita que "se vea de la persona", va en el **cuerpo** ("Juan Pérez envió…"), no en el From. "Enviar como" el buzón de la persona exige permiso **SendAs** de Exchange (admin). Para un remitente institucional sin cuenta de servicio: ligar la conexión de Outlook a un **buzón compartido** M365 (gratis, sin licencia, más fácil que una cuenta de servicio). El conector **Mail** ("notificación por correo", sale de Microsoft, sin conexión) sirve para avisos impersonales de bajo volumen, pero tiene tope ~100/día y puede caer en no deseado.

### 2.11 Ninguna ejecución debe esperar más de una aprobación

Power Automate **cancela toda ejecución a los 30 días** y el techo no se puede subir. Siete
aprobaciones de 15 días suman 105; a cuatro días por revisor ya son 28. **El estado vive en la
lista, no en la ejecución**: un flujo enciende a quien toque y termina, otro atiende **un** paso.

Latencia medida entre encender un paso y que arranque la ejecución: **37–40 segundos**.

### 2.12 Concurrencia

- Un `Apply to each` que reparte aprobaciones necesita **concurrencia activada con grado 1**, o
  salen todas a la vez. No se ve en el diseñador: está en la configuración de la acción.
- `concurrency.runs = 1` en un disparador **no se puede deshacer** sin recrear el flujo.
- Si N ejecuciones pueden responder en paralelo, **ninguna sabe si es la última**. Hace falta un
  evaluador aparte, con concurrencia 1, que sea el único que decide cerrar.

### 2.13 Un flujo con un `Select` de proyección de texto no abre en el diseñador

Es el precio de armar HTML dentro del flujo. Anótalo el día que lo crees, o el siguiente que lo
intente pierde una tarde. Todo va por JSON.

### 2.14 El diseñador puede negarse a dibujar un flujo válido

`Cannot read properties of undefined (reading 'dynamicallyAddedInfo')`: al parámetro del disparador
de Power Apps (V2) le faltaban `description`, `x-ms-content-hint` y `metadata.operationMetadataId`.
El flujo era **válido y se activaba**; solo el diseñador no podía pintarlo.

### 2.15 `Get items` sin `Order By` no garantiza el orden

Siempre `Order By` explícito y `Top`. El conector no promete nada.

### 2.15b Los nombres de parámetro de una acción salen del swagger del conector, no de la documentación

La página de referencia de un conector en Microsoft Learn lista la **hoja** del parámetro, no la ruta
que espera el motor. Si el parámetro vive dentro del cuerpo de la petición, el nombre real lleva el
prefijo del parámetro de cuerpo del swagger y cada nivel anidado se separa con `/`. Autorar un flujo
como código con el nombre de la documentación produce, al activarlo:

```
Flow save failed with code 'WorkflowOperationParametersExtraParameter' and message
'The API operation does not contain a definition for parameter 'query'.'
```

Caso medido el 2026-10-07 con Power BI, acción *Ejecutar una consulta en un conjunto de datos*
(`ExecuteDatasetQuery`). La documentación y el enlace que genera Copilot Studio dicen `query` e
`includeNulls`; el swagger declara el cuerpo como el parámetro `specification` (definición
`QuerySpecification`), así que lo correcto es:

```json
"parameters": {
  "groupid": "...", "datasetid": "...",
  "specification/query": "EVALUATE ...",
  "specification/serializerSettings/includeNulls": true
}
```

La salida de esa acción es `body('Accion')?['firstTableRows']` (no `results[0].tables[0].rows`, que es
la forma cruda de la API REST).

Segundo caso medido el mismo día: **`Get items` de SharePoint NO admite `$select`**. El swagger solo
declara `$filter`, `$orderby`, `$top`, `folderPath`, `viewScopeOption` y `view`, y en el diseñador esa
acción tampoco ofrece elegir columnas (solo *Limitar columnas por vista*). Pedir menos columnas no es
una opción: o se envían todas, o se crea una vista en la lista y se usa `view`.

Importante: el fallo **no aparece al importar**. La solución entra sin quejarse y el flujo solo revienta
al encenderlo, un parámetro por intento, así que conviene validar todos de una vez.

**Cómo obtener la verdad sin adivinar ni abrir el diseñador** (no hace falta token ni navegador):

```
pac connectivity get-connector-by-id --environment <env> --connector-id shared_powerbi     --filter "environment eq '<env>'"
```

Devuelve el swagger completo del conector tal como existe en el tenant. Se busca el `operationId`, se
leen sus `parameters` y, si hay uno `"in": "body"`, su `name` es el prefijo de todas las propiedades
del esquema. Lo mismo aplica a `shared_office365` (`emailMessage/To`) y a `shared_sharepointonline`
(`item/<columna>`). Antes de autorar una acción de un conector que no se haya usado antes en el repo,
se mira el swagger: es un comando y evita un ciclo de empaquetar, importar y fallar.

Mejor aún, se valida el repo entero contra los swagger antes de empaquetar. En `ini-lista-master` está
`flows/validar_parametros.py`, que recorre cada acción `OpenApiConnection` de los flujos generados,
aplana el esquema del parámetro de cuerpo y avisa de cualquier nombre que el conector no declare.
Copiarlo a cada repo que autore flujos como código.

### 2.16 Empacar la app por SourceCode PRESERVA, no CREA, las asociaciones de flujo

Una app de lienzo que llama un flujo (`F_X.Run(...)`) guarda la **asociación** app↔flujo en las
partes binarias del `.msapp`, **no** en los `.pa.yaml` de `--layout SourceCode`. Consecuencia, medida
en PDMS Submittals (2026-10-05):

- `pac canvas pack --layout SourceCode --msapp <base> --overwrite` reescribe las pantallas desde los
  Src **pero conserva del `<base>` las asociaciones de flujo que ese msapp ya tenía**. No puede
  **agregar** una nueva (no está en los Src).
- Por eso: si empacas sobre un base que **no** tiene asociado el flujo que tu fórmula llama, al
  importar el `F_X.Run` sale **rojo en Studio** y no corre (el botón "no hace nada"). Los flujos que
  **sí** estaban asociados en el base sobreviven el round-trip intactos.

**Procedimiento para activar una llamada a un flujo recién creado:** (1) el usuario crea el esqueleto
del flujo en la solución y **lo agrega a la app en Studio** (asocia) + publica; (2) **exporta la
solución** para obtener un msapp base que YA trae esa asociación; (3) empaca tus Src sobre ESE base;
(4) importa. Si saltas el paso 2 y empacas sobre un base viejo, rompes la asociación y toca
reagregar el flujo en Studio. Un flujo nuevo cuya asociación aún no exista saldrá rojo la primera
vez: el usuario lo agrega una vez en Studio y, desde el siguiente export, ya viaja en el base.

**Corolario — si el cambio es SOLO del flujo, NO reempaques el msapp.** Exporta, edita/reinyecta
solo los `.json` de los flujos, `pac solution pack` dejando el `.msapp` exportado **tal cual**, e
importa. La app vuelve idéntica (los bytes que publicó el usuario), las asociaciones quedan intactas
y no hay que reabrir Studio ni reconectar nada. Reempaca el msapp **únicamente** cuando de verdad
cambió la app.

Combínalo con: el msapp SourceCode **debe abrirse una vez en Studio** para que el reproductor lo
sirva (§1.3), y la importación puede dejar flujos en **Draft** sin avisar (§2.3) — verifica los
estados con `pac org fetch` (fetchxml `workflow`, `name like ...`, `type=1`) tras CADA import.

---

## 3 · SharePoint

### 3.1 Modificar un Choice: manda la colección COMPLETA

Si mandas solo el valor nuevo, SharePoint **sustituye** la lista: los elementos existentes
conservan su texto como opción inválida y las vistas filtradas dejan de encontrarlos.

### 3.2 Renombrar una opción NO migra los elementos

Son dos operaciones, y el orden importa: **primero el Choice, después las filas**. Al revés, el
`MERGE` rechaza el valor nuevo porque todavía no existe.

(Y todo `MERGE` de elemento tiene que arrastrar `Title`: SharePoint lo exige.)

### 3.3 Cuando dos estados intercambian nombres, el orden lo es todo

Caso real: `Revisores.Estado` «En revisión» → «Con el revisor», y `Circulaciones.Estado`
«En circulación» → «En revisión».

**Primero el que cede el nombre; después el que lo recibe.** Mientras «En circulación» siga en su
sitio, todo «En revisión» que aparezca en el código es necesariamente del otro, así que ningún
reemplazo puede equivocarse. Al revés, los dos se llaman igual durante un rato y ya no hay forma de
distinguirlos.

Se hizo mal la primera vez y hubo que revertir con `git checkout --`. No hubo consecuencias porque
no se había desplegado: esa es toda la diferencia entre un susto y un incidente.

### 3.4 Un script de provisión desactualizado revierte tu migración

El peligro no es el script que falla: es el que **funciona**. Un script idempotente mandaba la
colección completa del Choice —correcto— pero con el valor viejo dentro. Parecía seguro de
re-ejecutar y habría reinstalado el estado antiguo, dejando huérfanas las filas migradas.

**Cuando migres un valor, busca todos los scripts que lo escriben y actualízalos en el mismo
commit.** Un script de provisión que revierte una migración es una trampa esperando a alguien.

### 3.5 La ventana de inconsistencia

Entre migrar los datos y desplegar el código que los lee, el sistema filtra por los valores viejos
y no encuentra nada. **Planifica los dos pasos seguidos.** Es barato cuando nadie usa el sistema y
deja de serlo el día del piloto, que es cuando pide ventana anunciada.

### 3.6 Un valor por omisión solo aplica a elementos nuevos

Añadir una columna con default **no rellena las filas que ya existen**: quedan en NULL. Dos
consecuencias:

- Toda lectura va envuelta en `coalesce(…, '<valor por omisión>')`, en los flujos y en la app.
- Si de esa columna depende un filtro, hace falta **relleno retroactivo**. Olvidarlo deja una
  pantalla en blanco — fallo ruidoso, pero fácil de diagnosticar mal.

Y para probar el `coalesce` de verdad hace falta **una fila creada antes de provisionar la
columna**; con una fila nueva solo pruebas el default.

### 3.7 Columnas de persona

- `Patch` desde Canvas exige el record `SPListExpandedUser` completo, con `Claims` en minúsculas.
- **El `Title` de una columna Persona en este tenant viene como `<login> - <nombre>`**
  (`jlmunoz - Jose Muñoz`), no como el nombre limpio. Si lo muestras, quítale el prefijo.
- El nombre de una persona puede venir de **tres sitios** —la columna Persona expandida, un espejo
  de texto que escribe la app, y el correo— y **dan tres formatos distintos**. En una línea de
  tiempo se leían los tres seguidos, de la misma persona. Elige una fuente y úsala en todas partes;
  deja las otras como respaldo para las filas viejas.
- En REST se expanden con `$expand=Campo` y `$select=…,Campo/Title`.

### 3.8 Relaciones padre-hijo: Number indexado, no Lookup

`Get items` filtra `IDPadre eq 42` directo; con Lookup habría que escribir `IDPadre/Id eq 42`, que
exige indexar y choca con el umbral de vista. Y `Patch` de un Lookup desde Canvas exige
`{Id, Value}` con el `Value` coincidiendo exactamente con el Title del padre. SharePoint no impone
integridad referencial de todos modos, así que el Lookup no aporta la garantía que parece.

### 3.9 Carpetas: dos acciones, dos convenciones de ruta

| Acción | sitio / `table` | ruta |
|---|---|---|
| `CreateNewFolder` | **GUID de la biblioteca** | relativa **a la biblioteca** |
| `CreateFile` | **URL del sitio** | relativa **al sitio** |

Mezclarlas da errores que no dicen nada útil.

Y si creas carpetas, **que el nombre diga de qué son**: solo el código no basta cuando una misma
obra puede tener dos documentos distintos — apuntarían a la misma carpeta y mezclarían todo.
Respeta siempre una carpeta ya fijada en la fila: nada debe cambiar de sitio a mitad del proceso.

### 3.10 Nombres internos en ASCII

Crea las columnas con nombre interno ASCII y el nombre para mostrar con tildes. Las listas creadas
a mano acaban con internos tipo `Divisi_x00f3_n`, y los arrastras para siempre.

### 3.11 Power Fx usa el nombre PARA MOSTRAR

Si el ambiente de pruebas y el real tienen displays distintos, las fórmulas se rompen al cambiar de
ambiente. Alinea los títulos antes de autorar.

### 3.12 El flujo usa el nombre INTERNO, y SharePoint lo TRUNCA a ~32 caracteres

El contrapunto de §3.11: **la app (Power Fx) lee por nombre para mostrar; el flujo (expresiones
`items(...)?['...']` / `body(...)?['...']` y los `$filter`) lee por nombre INTERNO.** Es facilísimo
copiar al flujo el nombre que se ve en la app y que devuelva `null` sin ruido.

Caso real (app PDMS Submittals): la columna display `Supervisor_Multidisciplinario_Email` tiene
interno **`Supervisor_Multidisciplinario_Em`** — SharePoint corta el interno a ~32 caracteres. El
flujo `F_Notificar_SM` ponía `['Supervisor_Multidisciplinario_Email']` en el `To` → vacío →
*"To Field cannot be null or empty"*. El síntoma aparecía en el envío del correo, no en la lectura.

**Regla:** antes de escribir cualquier `['Columna']` en un flujo, saca el nombre interno con
`get_data_source_schema` (lo da entre el interno y el `Display:`) o `_api/.../fields`. Nunca lo
deduzcas del nombre para mostrar. Ojo especialmente con las columnas espejo `*_Email` largas.

**Campos de persona:** en `Get items` vienen anidados. El saludo se accede
`items('x')?['Persona']?['DisplayName']`, no `['Persona/DisplayName']` (la forma con barra no
resuelve). El correo del espejo plano `*_Em` sí es texto directo.

### 3.13 Una columna espejo NUNCA se llama `<Lookup>Id`: choca con el nombre REST del lookup

En la API REST de SharePoint, un lookup `Macrocuenta` se lee y se escribe como **`MacrocuentaId`**. Si además
creas una columna Número con nombre interno `MacrocuentaId` (el espejo para delegación), los dos nombres
colisionan: el POST escribe el número y **el lookup queda vacío, sin error** (visto el 2026-10-07 en el sitio
Estatus INIC-IE: 17 filas con el espejo lleno y el lookup en blanco). El conector de SharePoint en Power Apps y
Power Automate usan la misma convención.

**Regla:** el espejo se llama `<Lookup>_ID_Num` (`Macrocuenta_ID_Num`, `Revision_ID_Num`), nunca `<Lookup>Id`.
Y al cargar datos por REST, el lookup se asigna con `<Lookup>Id` y el espejo con su nombre propio, en la misma llamada.

---

## 4 · Power BI

### 4.1 Renombrar una medida rompe los visuales

El informe referencia las medidas **por nombre**. Renombrar en el modelo no actualiza el JSON del
visual: lo rompe. Y hay que arreglarlo **en orden**:

1. la forma larga: `"queryRef": "Tabla.Medida"`
2. después la corta: `"Property"`, `"nativeQueryRef"`

Al revés, el reemplazo de la corta ya cambió el prefijo de la larga y no queda nada que buscar.

**Y el diccionario de Q&A** (`cultures/*.tmdl`) queda con entradas huérfanas: media docena de
identificadores derivados del nombre de la medida. Renombrar no los arrastra.

### 4.2 Un `visualType` inválido deja la página entera en blanco

`stackedColumnChart` **no existe** — el apilado es `columnChart`, el agrupado
`clusteredColumnChart`. Con un tipo inventado, **todas** las tarjetas de la página salieron vacías
aunque sus medidas devolvían datos perfectos contra el modelo vivo. El síntoma señalaba a las
medidas; la causa estaba en otro visual.

> Antes de escribir un `visualType`, comprueba que ya aparece en el informe:
> `grep -rho '"visualType": "[a-z]*"' definition/pages | sort -u`

### 4.3 `UTCNOW()` dentro de una tabla calculada se congela

Se evalúa en el refresco. Una antigüedad calculada así **deja de crecer** y miente más cuanto más
vieja sea la actualización. Todo lo que dependa de «ahora» va en una **medida**.

### 4.4 Restar dos fechas devuelve una fecha

`[Ahora] - [Asignado]` da `12/30/1899 3:00:19` en vez de `0.1`. Usa
`DIVIDE(DATEDIFF(a, b, SECOND), 86400.0)`.

### 4.5 Guardar desde Desktop reescribe el informe desde memoria

Si editas el JSON de los visuales en disco con el `.pbip` abierto, **el siguiente guardado los
pisa**. La secuencia que funciona:

1. el modelo en vivo por MCP (así se puede validar con DAX contra datos reales),
2. el usuario **guarda y cierra**,
3. entonces los visuales en disco.

Y haz los scripts de visuales **idempotentes**, porque vas a tener que repetirlos.

### 4.6 Un filtro guardado envejece

Una selección de slicer grabada en el informe apunta a un texto concreto. Si la columna que lo
produce cambia —porque cambió un estado, por ejemplo—, ese texto deja de existir y el filtro no
encuentra nada. Y un tablero no debe abrir filtrado en una fila de prueba: quita la selección en
vez de actualizarla.

### 4.7 Una tabla que sale cortada es peor que una tabla pequeña

Parece completa. Si una lista puede tener diez filas, dale sitio para diez o deja claro que hay
más.

### 4.8 Cuidado con lo que una medida deja fuera

Una línea de tiempo construida sobre `NOT ISBLANK(FechaRespuesta)` **no muestra a quien todavía no
ha respondido** — justo la fila accionable. Cuando filtres por «el evento ocurrió», pregúntate si
lo que importa es precisamente lo que aún no ha ocurrido.

Lo mismo con las duraciones: una medida que solo calcula pasos cerrados deja en blanco la columna
del único paso que interesa.

### 4.9 Otras

- `id` es identificador reservado en DAX.
- Una tabla calculada en `SemanticError` **no se repara con Update** —el servidor valida la
  expresión guardada—: hay que borrarla y recrearla.
- Tras cambiar la expresión de una tabla calculada hace falta **Refresh**, o las consultas fallan
  con «does not hold any data».
- **Valida una expresión nueva con `EVALUATE` antes** de meterla en la tabla.
- Los marcadores guardan **visibilidad, no posición**: mover un visual no los rompe. Compruébalo
  igualmente antes de borrar uno.
- Parametriza el origen (un `Sufijo` en Power Query) para construir contra pruebas y pasar a
  producción cambiando un valor.
- **Las fechas de SharePoint vienen en UTC.** Panamá es UTC−5 sin horario de verano: convierte en
  Power Query o los agregados por día salen corridos.
- Modo **importación**: quien ve el informe **no necesita permiso en SharePoint**. Es la forma de
  dar seguimiento a mucha gente sin repartir tres permisos por cabeza.

---

## 5 · Permisos y licencias en este tenant

- **Las tarjetas de aprobación no funcionan en Outlook**: solo Teams y el portal, y el portal filtra
  por ambiente.
- **Los grupos de M365 no sirven para compartir una app de lienzo**: hay que repartir persona a
  persona.
- En PnP.PowerShell **solo funciona `Connect-PnPOnline -UseWebLogin`**; `-Interactive` y
  `-DeviceLogin` fallan porque la app *PnP Management Shell* no está consentida.
- Desde Git Bash, los parámetros de PowerShell que empiezan por guion van con dos puntos:
  `-Sufijo:"-DEV"`.
- Las conexiones se crean con una **cuenta de servicio**, no con una cuenta personal: atarlas a una
  persona las rompe el día que cambia de puesto.
- No des por buena una lectura de permisos: **un 403 puede ser caché de sesión**, no el estado real.

---

## 6 · Método

### 6.1 Reemplazos literales, nunca expresiones regulares

Dos veces en este proyecto una expresión regular se desbordó y tocó el resto del archivo. Reemplaza
**cadenas completas** y **exige el número exacto de ocurrencias**: si esperabas una y hay tres, el
script aborta en vez de adivinar.

### 6.2 Un script de un solo uso no se reejecuta sin releerlo

El script que completaba un archivo de despliegue llevaba una variable fija en su lista. Al volver a
ejecutarlo para añadir otro valor, **reintrodujo la que acababa de quitar a mano**. Hace lo que dice,
no lo que uno recuerda que quería.

Si lo vas a repetir, hazlo idempotente **sobre el resultado deseado**, no sobre la lista de acciones.

### 6.3 Verifica en los ejes que importan

Una comprobación de solapamiento de visuales que comparaba solo el eje Y dio **diez falsos
positivos** con elementos que estaban lado a lado. Una verificación que grita por todo no sirve:
hay que poder distinguir el ruido conocido de lo que hay que mirar.

### 6.4 Antes de borrar, separa lo que creaste de lo que ya estaba

En un sitio compartido, de catorce carpetas que aparecían en los datos de prueba **trece ya
existían**: se habían elegido de un desplegable. Borrarlas habría sido borrar trabajo ajeno.
Mantén un registro de lo que el sistema creó — y que lo borre la persona, no tú.

### 6.5 La documentación envejece en silencio

Dos archivos decían que «el formulario selecciona una carpeta existente; **no las crea**» mucho
después de que el sistema empezara a crearlas. Es la clase de frase que alguien lee en seis meses y
da por buena. **Cuando cambies un comportamiento, busca quién lo describe.**

Y distingue lo que es **regla** de lo que es **historia**: en un changelog el valor viejo es
correcto y no se toca; en una regla, miente.

### 6.6 Las convenciones de la división no se negocian

Si el cliente dice que a esto se le llama *circulación* y a aquello *revisión*, eso manda — en las
pantallas, en los correos, en las tarjetas de aprobación y en los nombres de medida del tablero.
Una terminología propia inventada por quien construye se propaga rapidísimo y crea confusión real.

Los **nombres internos** (listas, columnas, variables, flujos) pueden quedarse como están:
renombrarlos toca todo a la vez y cada rename es una oportunidad de romper algo que funciona.

### 6.7 Hazlo reversible mientras decides

Cuando un cambio tenga varias etapas, deja cada una verificable por separado y no empieces la
segunda hasta que la primera esté decidida. Un reemplazo hecho antes de que estuviera elegido el
nombre definitivo obligó a revertir con `git checkout --` y rehacerlo en el orden correcto.

---

## 7 · Patrones que funcionaron y conviene repetir

- **Cero advertencias de delegación** antes de entregar; colecciones para contar, columnas espejo
  numéricas para lookups, `||` de igualdades en vez de `in` (§1.12).
- **Fila clicable = botón transparente** como último hijo + `Select(btnFila)` en los demás hijos;
  selección en variable, no en `gal.Selected` (§1.16).
- **Rótulo en cada dato y `—` cuando falta** (§1.14); nunca un valor suelto.
- **Cabecera y logo estándar** copiados de `assets/` del skill, no rediseñados (§1.18).
- **Selector de personas = caja de texto + galería** sobre `Office365Users`, nunca `ComboBox`
  clásico con conector (§1.13).
- **Etiqueta de diagnóstico al lado del control** con `IfError(…, FirstError.Message)` para separar
  datos de presentación antes de tocar nada (§1.13).
- **Máquina de estados en la lista**, no en la ejecución del flujo.
- **Columna-marca** para disparar sin repartir permisos, limpiando la marca antes de leer.
- **Un evaluador único** con concurrencia 1 cuando varias ejecuciones compiten por cerrar algo.
- **Espejos de texto** de las columnas Persona (`…Email`, `…Nombre`) indexados, para filtros
  delegables.
- **JSON en una columna Note** para pasar una colección entre dos sesiones de personas distintas,
  en vez de escribir filas que luego habría que reconciliar.
- **Validar con `EVALUATE` / `compile_canvas` / ensayo en seco** antes de escribir nada.
- **Ensayo en seco** (`aplicar: false`) en todo script de provisión o migración. Es gratis.
- **Idempotencia** en todo script que vayas a repetir: detecta lo ya hecho y no lo rehace.

---

## 8 · Lo que sigue sin resolver

Honestidad sobre los límites, para no prometer lo que no hay:

- **Un revisor que nunca responde** deja el proceso colgado: la aprobación expira y la fila se queda
  encendida para siempre. Requiere capturar el `TimedOut` de la aprobación.
- **La cancelación no corta las aprobaciones vivas.**
- **Dos plantillas HTML duplicadas** por haber copiado un bloque de cierre en vez de moverlo. La
  segunda se olvidará; ya pasó una vez en este proyecto.
- **Los adjuntos no llegan solos a la biblioteca de destino** si no hay permiso de escritura en ese
  sitio.

---

## 9 · Síntomas y su causa real

| Síntoma | Mira primero |
|---|---|
| Una galería o un contador deja de mostrar filas al crecer la lista | fórmula no delegable truncando a 500/2000; §1.12 |
| `compile_canvas` dice FAILED solo con *Delegation warning* | sigue siendo FAILED: reescribir según la tabla de §1.12 |
| Galería en rojo: «The requested operation is invalid / The query is not valid» | un `cond \|\| Col = x` dentro del `Filter`; sacar la condición fuera (§1.12). No son las columnas |
| `connect` del MCP: "Coauthoring is not enabled for this app" | Studio → Configuración → Actualizaciones → New → Coauthoring (§1.19) |
| `compile_canvas`: "Unknown property 'Value' for Classic/DropDown" | proyectar `AddColumns(..., Value, Title)` en Items (§1.19) |
| `compile_canvas`: "Navigate cannot be used here" en OnVisible | capa de bloqueo visible, no Navigate (§1.19) |
| `compile_canvas`: "An entity with name X already exists" en otra pantalla | nombres de control únicos en toda la app (§1.19) |
| `sync_canvas`: "Access to the path ... is denied" | ruta de OneDrive; usar el scratchpad (§1.19) |
| `connect` del MCP devuelve HTTP 422 con Studio abierto | falta `environment_category: prod` en la llamada |
| «Select of a control that is within a container…» al tocar una fila | `Select(Parent)` en galería de colección enriquecida; botón transparente de fila (§1.16) |
| La fila de una galería no responde al clic | las etiquetas sin `OnSelect` no pasan el clic; botón de fila (§1.16) |
| «Name isn't valid» en decenas de controles que nadie tocó | una global tomó el tipo de un registro anidado de colección (§1.15.2) |
| Un campo de una colección «no existe» y otros de la misma fila sí | nombre lógico vs. de mostrar dentro de la colección (§1.15.1) |
| Una fila o un panel «no dice nada», no se sabe qué campo está vacío | faltan rótulos y marca de vacío (§1.14) |
| ComboBox de personas: escribes y la lista sale vacía o «en blanco» | flyout del `ComboBox` clásico con conector; sustituir por caja + galería (§1.13). Antes, etiqueta de diagnóstico |
| El adjunto no se guarda, sin error | `DataField` sin llaves · formulario en `FormMode.New` |
| Se ve `%QUALIFIED_DATACARD_FIELD_VALUE.ID%` | `DataField` mal; Studio no pudo resolverlo |
| Un cambio no aparece ni en incógnito | no compiló: `get_appchecker_errors`, propiedad inválida |
| «A new version is coming» y nunca llega | el paquete del reproductor **falla**; no es caché |
| «You're using an old version… Refresh» | sí compiló; recarga la pestaña |
| Una columna existente devuelve blanco | esquema cacheado: refresca el origen en Studio |
| Editas con coautoría y Studio no lo ve | la coautoría no escribe; usa `unpack`/`pack` |
| El export trae la versión anterior | la app estaba guardada sin publicar |
| El flujo dejó de dispararse tras importar | marca de agua: apágalo y enciéndelo |
| El flujo usa el valor por omisión de una variable | falta `metadata.schemaName` |
| Una fila vieja se comporta distinto | el default de SharePoint no rellenó las existentes |
| Un lookup queda vacío aunque el POST/Patch devolvió éxito | columna espejo llamada `<Lookup>Id`; renómbrala `<Lookup>_ID_Num` (§3.13) |
| Una vista filtrada «perdió» elementos | se modificó un Choice sin mandar la colección completa |
| El filtro no encuentra nada tras migrar | código y datos desincronizados: despliega ya |
| `0x80048306` al invocar un flujo | permiso de ejecución; pásalo a columna-marca |
| Todas las tarjetas de una página en blanco | un `visualType` inválido en **otro** visual |
| Un visual roto tras renombrar una medida | el informe referencia por nombre; arregla el JSON |
| Una antigüedad que no crece | `UTCNOW()` en tabla calculada; hazla medida |
| Una duración sale `12/30/1899 …` | restaste fechas; usa `DATEDIFF` |
| Tus cambios en el informe desaparecieron | Desktop guardó encima; edita con el archivo cerrado |
| La misma persona aparece de tres formas | tres fuentes distintas del nombre |
| Un flujo usa un valor de configuración viejo | la variable puede estar huérfana: `grep` su nombre |
| La solución sube de versión y la app no cambia | capa no administrada; compara `appversion` |
| Un flujo se activó solo al importar | los flujos nuevos llegan activados |
