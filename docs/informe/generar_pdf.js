// Genera el PDF del informe a partir de informe.html (Playwright de Node):
//   node docs/informe/generar_pdf.js docs/informe/informe.html docs/informe/Informe_AbogacIA.pdf
// Hace dos pasadas: en la primera busca con pdftotext (poppler-utils) en qué página cae cada título y en la segunda
// escribe esos números en el índice. Sin pdftotext, el índice sale sin números de página.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs'); const os = require('os'); const path = require('path'); const url = require('url');

const normalizar = s => s.normalize('NFKC').replace(/\s+/g, '');

function paginasDeTitulos(pdf, claves) {
  const total = parseInt(/Pages:\s+(\d+)/.exec(execFileSync('pdfinfo', [pdf]).toString())[1], 10);
  const lineas = [];
  for (let i = 1; i <= total; i++) {
    lineas.push(execFileSync('pdftotext', ['-f', `${i}`, '-l', `${i}`, '-enc', 'UTF-8', pdf, '-']).toString()
      .split('\n').map(normalizar));
  }
  // Los títulos van en orden: se busca cada uno a partir de la página del anterior, saltando la del índice.
  let desde = lineas.findIndex(ls => ls.includes(normalizar('Índice'))) + 1;
  return claves.map(c => {
    const k = normalizar(c);
    for (let i = desde; i < total; i++) if (lineas[i].includes(k)) { desde = i; return i + 1; }
    console.warn(`Título no encontrado en el PDF: ${c}`); return null;
  });
}

(async () => {
  const src = url.pathToFileURL(path.resolve(process.argv[2])).href;
  const salida = process.argv[3];
  const pie = '<div style="width:100%;font-family:serif;font-size:8.5pt;color:#57048b;padding:0 2.3cm;display:flex;justify-content:space-between"><span class="title"></span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>';
  const opciones = { format: 'A4', printBackground: true, displayHeaderFooter: true, headerTemplate: '<span></span>',
                     footerTemplate: pie, preferCSSPageSize: true };
  const b = await chromium.launch(); const pg = await b.newPage();
  await pg.goto(src, { waitUntil: 'networkidle' });
  await pg.evaluate(() => document.fonts.ready);
  const conIndice = await pg.evaluate(() => typeof window.clavesIndice === 'function');
  if (!conIndice) { await pg.pdf({ ...opciones, path: salida }); await b.close(); return; }
  await pg.evaluate(() => window.ponerPaginas(window.clavesIndice().map(() => '00')));  // reserva el ancho
  const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'informe-')), 'borrador.pdf');
  await pg.pdf({ ...opciones, path: tmp });
  try {
    const paginas = paginasDeTitulos(tmp, await pg.evaluate(() => window.clavesIndice()));
    await pg.evaluate(p => window.ponerPaginas(p), paginas);
  } catch (e) {
    console.warn(`Índice sin números de página (¿falta pdftotext?): ${e.message}`);
    await pg.evaluate(() => window.ponerPaginas([]));
  }
  await pg.pdf({ ...opciones, path: salida });
  await b.close();
})();
