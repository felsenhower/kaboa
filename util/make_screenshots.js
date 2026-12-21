const { chromium } = require('playwright');

(async () => {
  const input = process.argv[2] || 'example.html';
  const output = process.argv[3] || 'example.png';

  const browser = await chromium.launch();
  const page = await browser.newPage({
    viewport: { width: 1200, height: 800 }
  });

  await page.goto(`file://${require('path').resolve(input)}`);

  await page.screenshot({
    path: output,
    fullPage: true
  });

  await browser.close();
})();
