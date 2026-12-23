// Crea las columnas de «nombre escrito» y «marcas ✓/X» en FIRMA_Solicitud_Documentos (2026-12-23, API 0.8.0).
//
//   Textos_JSON       lista completa de textos y marcas del documento, ya con la forma del API
//                     (texto, pagina, x_pct, y_pct, lienzo, tamano_pt, simbolo, tipo). Sustituye a Fechas_JSON,
//                     que se conserva como respaldo: la app la sigue escribiendo solo con las fechas.
//   Nombre_Texto      el texto que se estampa (por documento), para la bitácora y para reabrir la solicitud
//   Nombre_Tamano_pt  tamaño del nombre en puntos (deslizante de la app, 6-48)
//   Marca_Tamano_pt   tamaño de las marcas en puntos (deslizante de la app, 6-48)
//
// Idempotente: si ya existen, no hace nada. Ejecutar en la consola del navegador (F12) con una pestaña abierta
// en el sitio correspondiente. DEV PRIMERO; a prod solo con el visto bueno de jlmunoz.
//
//   dev : https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos/dev
//   prod: https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos
//
// Tras ejecutarlo: Studio → Datos → FIRMA_Solicitud_Documentos → Refresh → Ctrl+S → publicar. Sin ese refresco
// la app lee blanco en una columna que sí existe (esquema cacheado del conector).
(async () => {
  const P = 'https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos/dev';   // ← cambiar para prod
  const N = { Accept: 'application/json;odata=nometadata' };
  const V = { Accept: 'application/json;odata=verbose', 'Content-Type': 'application/json;odata=verbose' };
  const LISTA = "/_api/web/lists/getbytitle('FIRMA_Solicitud_Documentos')";
  const campos = [
    '<Field Type="Note" DisplayName="Textos (JSON)" Name="Textos_JSON" StaticName="Textos_JSON" NumLines="6" RichText="FALSE" />',
    '<Field Type="Text" DisplayName="Nombre estampado" Name="Nombre_Texto" StaticName="Nombre_Texto" MaxLength="120" />',
    '<Field Type="Number" DisplayName="Tamaño del nombre (pt)" Name="Nombre_Tamano_pt" StaticName="Nombre_Tamano_pt" Decimals="0" />',
    '<Field Type="Number" DisplayName="Tamaño de la marca (pt)" Name="Marca_Tamano_pt" StaticName="Marca_Tamano_pt" Decimals="0" />',
    // Sí = el API no estampa la imagen de firma ni el sello en este documento, solo los textos y las marcas.
    '<Field Type="Boolean" DisplayName="Sin firma" Name="Sin_Firma" StaticName="Sin_Firma"><Default>0</Default></Field>',
  ];
  console.log('sitio:', P);
  const dg = (await (await fetch(P + '/_api/contextinfo', { method: 'POST', headers: N })).json()).FormDigestValue;
  const existentes = (await (await fetch(P + LISTA + '/fields?$select=InternalName&$top=500', { headers: N })).json()).value.map(f => f.InternalName);
  for (const xml of campos) {
    const nombre = xml.match(/ Name="([^"]+)"/)[1];   // con espacio delante: que no case DisplayName
    if (existentes.includes(nombre)) { console.log('ya existe:', nombre); continue; }
    const r = await fetch(P + LISTA + '/fields/createfieldasxml', {
      method: 'POST', headers: { ...V, 'X-RequestDigest': dg },
      body: JSON.stringify({ parameters: { __metadata: { type: 'SP.XmlSchemaFieldCreationInformation' }, SchemaXml: xml, Options: 8 } }),
    });
    const j = await r.json();
    console.log(r.status, j.d ? j.d.InternalName + ':' + j.d.TypeAsString : JSON.stringify(j).slice(0, 200));
    const v = await fetch(P + LISTA + "/defaultview/viewfields/addviewfield('" + nombre + "')", { method: 'POST', headers: { ...V, 'X-RequestDigest': dg } });
    console.log('vista', nombre, v.status);
  }
  // Comprobación: los nombres para mostrar son los que usa Power Fx y deben llevar su tilde.
  const puestos = (await (await fetch(P + LISTA + "/fields?$select=InternalName,Title&$filter=startswith(InternalName,'Textos_') or startswith(InternalName,'Nombre_') or startswith(InternalName,'Marca_') or startswith(InternalName,'Sin_')", { headers: N })).json()).value;
  for (const f of puestos) console.log(' ', f.InternalName, '->', JSON.stringify(f.Title));
  console.log('listo');
})();
