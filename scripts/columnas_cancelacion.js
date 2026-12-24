// Crea la columna del motivo de cancelación en FIRMA_Solicitudes (2026-12-24, anular una solicitud).
//
//   Motivo_Cancelacion  «Motivo de cancelación» — lo escribe la app al pedir Accion = 'Cancelar'; F04 lo
//                       anota en la bitácora y en el correo al gerente. Obligatorio en la app (10 car.).
//
// Idempotente: si ya existe, no hace nada. Ejecutar en la consola del navegador (F12) con una pestaña
// abierta en el sitio correspondiente. DEV PRIMERO; a prod solo con el visto bueno de jlmunoz.
//
//   dev : https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos/dev
//   prod: https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos
//
// Tras ejecutarlo: Studio → Datos → FIRMA_Solicitudes → Refresh → Ctrl+S → publicar. Sin ese refresco la
// app lee blanco en una columna que sí existe (esquema cacheado del conector).
(async () => {
  const P = 'https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos/dev';   // ← cambiar para prod
  const N = { Accept: 'application/json;odata=nometadata' };
  const V = { Accept: 'application/json;odata=verbose', 'Content-Type': 'application/json;odata=verbose' };
  const LISTA = "/_api/web/lists/getbytitle('FIRMA_Solicitudes')";
  const campos = [
    '<Field Type="Note" DisplayName="Motivo de cancelación" Name="Motivo_Cancelacion" StaticName="Motivo_Cancelacion" NumLines="4" RichText="FALSE" />',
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
  // Comprobación: el nombre para mostrar es el que usa Power Fx y debe llevar su tilde.
  const puestos = (await (await fetch(P + LISTA + "/fields?$select=InternalName,Title&$filter=startswith(InternalName,'Motivo_')", { headers: N })).json()).value;
  for (const f of puestos) console.log(' ', f.InternalName, '->', JSON.stringify(f.Title));
  console.log('listo');
})();
