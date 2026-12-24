// Clona las listas de INI Firma del sitio de producción al subsitio de desarrollo (…/FirmaMemos/dev).
// Se ejecuta en la consola del navegador (o con javascript_tool) con una pestaña abierta en el sitio padre:
// el token de `az` no sirve para la REST de SharePoint. Idempotente: crea lo que falta y no toca lo que existe.
//   const ENSAYO = true;   // solo imprime lo que haría
// Columnas: copia el SchemaXml de cada columna creada por nosotros (CanBeDeleted) con createfieldasxml + Options 8
// (conserva el nombre interno; §3.10/§3.11 del skill); `Title` se renombra como en el origen. Las columnas nuevas
// de la fecha estampada (Fase 2) se añaden al final como «extra» para que este script sea la provisión documentada.
(async () => {
  const PADRE = 'https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos';
  const HIJO = PADRE + '/dev';
  const ENSAYO = (typeof window.ENSAYO === 'boolean') ? window.ENSAYO : true;
  const LISTAS = ['FIRMA_Solicitudes', 'FIRMA_Solicitud_Documentos', 'FIRMA_Roles', 'FIRMA_Bitacora', 'FIRMA_Parametros', 'FIRMA_Documentos'];
  const EXTRA = { // columnas que aún no existen en prod (se crean en prod al migrar)
    FIRMA_Solicitudes: [
      // 2026-12-24: anular una solicitud antes de la firma. La app lo escribe junto a Accion='Cancelar'
      // y F04 lo anota en la bitácora y en el correo al gerente. Ver scripts/columnas_cancelacion.js.
      '<Field Type="Note" DisplayName="Motivo de cancelación" Name="Motivo_Cancelacion" StaticName="Motivo_Cancelacion" NumLines="4" RichText="FALSE" />',
    ],
    FIRMA_Solicitud_Documentos: [
      '<Field Type="Text" DisplayName="Fecha estampada" Name="Fecha_Texto" StaticName="Fecha_Texto" MaxLength="20" />',
      '<Field Type="DateTime" DisplayName="Fecha estampada (valor)" Name="Fecha_Valor" StaticName="Fecha_Valor" Format="DateOnly" />',
      '<Field Type="Number" DisplayName="Página de la fecha" Name="Fecha_Pagina" StaticName="Fecha_Pagina" Decimals="0" />',
      '<Field Type="Number" DisplayName="Fecha X (% desde la izquierda)" Name="Fecha_X_pct" StaticName="Fecha_X_pct" />',
      '<Field Type="Number" DisplayName="Fecha Y (% desde arriba)" Name="Fecha_Y_pct" StaticName="Fecha_Y_pct" />',
      '<Field Type="Text" DisplayName="Lienzo de la fecha" Name="Fecha_Lienzo" StaticName="Fecha_Lienzo" MaxLength="20" />',
      '<Field Type="Number" DisplayName="Tamaño de la fecha (pt)" Name="Fecha_Tamano_pt" StaticName="Fecha_Tamano_pt" Decimals="0" />',
      // 2026-12-16: varias firmas y fechas por documento (una por página). JSON con la forma exacta del API 0.7.0
      // (firmas[] / textos[]); las columnas escalares de arriba conservan la primera marca por compatibilidad.
      '<Field Type="Note" DisplayName="Firmas (JSON)" Name="Firmas_JSON" StaticName="Firmas_JSON" NumLines="6" RichText="FALSE" />',
      '<Field Type="Note" DisplayName="Fechas (JSON)" Name="Fechas_JSON" StaticName="Fechas_JSON" NumLines="6" RichText="FALSE" />',
      // 2026-12-23 (API 0.8.0): nombre escrito y marcas ✓/X ubicadas por clic. Textos_JSON lleva fecha + nombre +
      // marcas ya con la forma del API; Fechas_JSON se conserva como respaldo. Ver scripts/columnas_nombre_marcas.js.
      '<Field Type="Note" DisplayName="Textos (JSON)" Name="Textos_JSON" StaticName="Textos_JSON" NumLines="6" RichText="FALSE" />',
      '<Field Type="Text" DisplayName="Nombre estampado" Name="Nombre_Texto" StaticName="Nombre_Texto" MaxLength="120" />',
      '<Field Type="Number" DisplayName="Tamaño del nombre (pt)" Name="Nombre_Tamano_pt" StaticName="Nombre_Tamano_pt" Decimals="0" />',
      '<Field Type="Number" DisplayName="Tamaño de la marca (pt)" Name="Marca_Tamano_pt" StaticName="Marca_Tamano_pt" Decimals="0" />',
      '<Field Type="Boolean" DisplayName="Sin firma" Name="Sin_Firma" StaticName="Sin_Firma"><Default>0</Default></Field>',
    ],
  };
  const N = { Accept: 'application/json;odata=nometadata' };
  const V = { Accept: 'application/json;odata=verbose', 'Content-Type': 'application/json;odata=verbose' };
  const getj = async (u) => { const r = await fetch(u, { headers: N }); if (!r.ok) throw new Error(r.status + ' ' + u); return r.json(); };
  const existe = async (u) => (await fetch(u, { headers: N })).status === 200;
  const digest = (await fetch(HIJO + '/_api/contextinfo', { method: 'POST', headers: N }).then(r => r.json())).FormDigestValue;
  const post = async (u, body, merge) => {
    if (ENSAYO) return 'ensayo';
    const h = { ...V, 'X-RequestDigest': digest };
    if (merge) { h['IF-MATCH'] = '*'; h['X-HTTP-Method'] = 'MERGE'; }
    const r = await fetch(u, { method: 'POST', headers: h, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(r.status + ' ' + u + ' ' + (await r.text()).slice(0, 200));
    return r.status;
  };
  const limpiar = (xml) => xml.replace(/\s(ID|SourceID|Version|ColName|RowOrdinal|WebId|List)="[^"]*"/g, '');
  const out = [];
  for (const L of LISTAS) {
    const src = await getj(PADRE + "/_api/web/lists/getbytitle('" + L + "')?$select=Id,BaseTemplate,EnableAttachments,EnableVersioning,Description");
    const campos = (await getj(PADRE + "/_api/web/lists/getbytitle('" + L + "')/fields?$select=InternalName,Title,Required,SchemaXml,CanBeDeleted&$filter=Hidden eq false")).value;
    const propios = campos.filter(f => f.CanBeDeleted);
    const titulo = campos.find(f => f.InternalName === 'Title');
    const urlL = HIJO + "/_api/web/lists/getbytitle('" + L + "')";
    let creada = false;
    if (!(await existe(urlL))) {
      await post(HIJO + '/_api/web/lists', { __metadata: { type: 'SP.List' }, Title: L, BaseTemplate: src.BaseTemplate, Description: src.Description || '', ContentTypesEnabled: false });
      creada = true;
      if (!ENSAYO) await post(urlL, { __metadata: { type: 'SP.List' }, EnableAttachments: src.EnableAttachments, EnableVersioning: src.EnableVersioning }, true);
    }
    const existentes = ENSAYO && creada ? [] : (await getj(urlL + '/fields?$select=InternalName').catch(() => ({ value: [] }))).value.map(f => f.InternalName);
    let nuevas = 0;
    const faltan = propios.filter(f => !existentes.includes(f.InternalName));
    for (const f of faltan) {
      await post(urlL + '/fields/createfieldasxml', { parameters: { __metadata: { type: 'SP.XmlSchemaFieldCreationInformation' }, SchemaXml: limpiar(f.SchemaXml), Options: 8 } });
      nuevas++;
    }
    for (const xml of (EXTRA[L] || [])) {
      const nombre = xml.match(/ Name="([^"]+)"/)[1];
      if (existentes.includes(nombre)) continue;
      await post(urlL + '/fields/createfieldasxml', { parameters: { __metadata: { type: 'SP.XmlSchemaFieldCreationInformation' }, SchemaXml: xml, Options: 8 } });
      nuevas++;
    }
    if (titulo && (creada || !ENSAYO)) await post(urlL + "/fields/getbyinternalnameortitle('Title')", { __metadata: { type: 'SP.Field' }, Title: titulo.Title, Required: titulo.Required }, true);
    // Vista por defecto con todas las columnas, para que los datos se vean desde el navegador.
    if (!ENSAYO) {
      const vista = (await getj(urlL + '/defaultview?$select=Title')).Title;
      const enVista = (await getj(urlL + "/views/getbytitle('" + vista + "')/viewfields")).Items;
      for (const f of [...propios.map(f => f.InternalName), ...(EXTRA[L] || []).map(x => x.match(/ Name="([^"]+)"/)[1])]) {
        if (!enVista.includes(f)) await post(urlL + "/views/getbytitle('" + vista + "')/viewfields/addviewfield('" + f + "')", {});
      }
    }
    const id = ENSAYO && creada ? '(nueva)' : (await getj(urlL + '?$select=Id')).Id;
    out.push(L + ': ' + (creada ? 'creada' : 'existía') + ' · ' + faltan.length + '+' + ((EXTRA[L] || []).length) + ' columnas · id ' + id);
  }
  window.RESULTADO = out.join('\n');
  console.log(window.RESULTADO);
})();
