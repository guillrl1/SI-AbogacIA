// Genera Informe_AbogacIA.pdf a partir de informe.html: node docs/informe/generar_pdf.js docs/informe/informe.html docs/informe/Informe_AbogacIA.pdf
const { chromium } = require('playwright');
const path = require('path'); const url = require('url');
(async () => {
  const src = url.pathToFileURL(path.resolve(process.argv[2])).href;
  const foot = '<div style="width:100%;font-family:serif;font-size:8.5pt;color:#6b665e;padding:0 2.3cm;display:flex;justify-content:space-between"><span>AbogacIA · Informe del proyecto</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>';
  const b = await chromium.launch(); const pg = await b.newPage();
  await pg.goto(src, { waitUntil: 'networkidle' });
  await pg.evaluate(() => document.fonts.ready);
  await pg.pdf({ path: process.argv[3], format: 'A4', printBackground: true, displayHeaderFooter: true,
    headerTemplate: '<span></span>', footerTemplate: foot, preferCSSPageSize: true });
  await b.close();
})();
