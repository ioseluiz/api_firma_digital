// Crea en PROD las columnas Firmas_JSON / Fechas_JSON de FIRMA_Solicitud_Documentos (2026-12-17, varias firmas por
// documento). Idempotente: si ya existen, no hace nada. Ejecutar en la consola del navegador (F12) con una pestaña
// abierta en https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos (sesión de jlmunoz o cpitti).
(async () => {
  const P = 'https://pancanal.sharepoint.com/sites/Ingenieria/ini/ini-ca/FirmaMemos';
  const N = { Accept: 'application/json;odata=nometadata' };
  const V = { Accept: 'application/json;odata=verbose', 'Content-Type': 'application/json;odata=verbose' };
  const LISTA = "/_api/web/lists/getbytitle('FIRMA_Solicitud_Documentos')";
  const campos = [
    '<Field Type="Note" DisplayName="Firmas (JSON)" Name="Firmas_JSON" StaticName="Firmas_JSON" NumLines="6" RichText="FALSE" />',
    '<Field Type="Note" DisplayName="Fechas (JSON)" Name="Fechas_JSON" StaticName="Fechas_JSON" NumLines="6" RichText="FALSE" />',
  ];
  const dg = (await (await fetch(P + '/_api/contextinfo', { method: 'POST', headers: N })).json()).FormDigestValue;
  const existentes = (await (await fetch(P + LISTA + "/fields?$select=InternalName&$filter=startswith(InternalName,'Firmas') or startswith(InternalName,'Fechas')", { headers: N })).json()).value.map(f => f.InternalName);
  for (const xml of campos) {
    const nombre = xml.match(/ Name="([^"]+)"/)[1];   // con espacio: que no case DisplayName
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
  console.log('listo');
})();
