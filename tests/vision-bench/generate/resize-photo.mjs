// One-time photo preparation for the corpus (spec 032, research.md R8): decode a
// downloaded Commons file in Chromium, resize it to at most MAX px on the long
// side and encode it as JPEG quality 0.90. If the result exceeds the per-photo
// budget (1.5 MB) the long side shrinks in 256 px steps.
//
// Runs inside the check_cep image (no host image tool):
//   node resize-photo.mjs IN_FILE OUT_FILE [MAX]
// Prints one JSON line: { width, height, origWidth, origHeight, bytes, longSide }.
import fs from 'node:fs';
import { chromium } from 'playwright';

const BUDGET_BYTES = 1.5 * 1024 * 1024;

async function main([input, output, max = '2560']) {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const b64 = fs.readFileSync(input).toString('base64');
    let longSide = Number(max);
    for (;;) {
      const result = await page.evaluate(async ({ data, limit }) => {
        const blob = await (await fetch(`data:application/octet-stream;base64,${data}`)).blob();
        const original = await createImageBitmap(blob);
        const ratio = Math.min(1, limit / Math.max(original.width, original.height));
        const width = Math.round(original.width * ratio);
        const height = Math.round(original.height * ratio);
        const resized = await createImageBitmap(original, { resizeWidth: width, resizeHeight: height, resizeQuality: 'high' });
        const canvas = new OffscreenCanvas(width, height);
        canvas.getContext('2d').drawImage(resized, 0, 0);
        const out = await canvas.convertToBlob({ type: 'image/jpeg', quality: 0.9 });
        const bytes = new Uint8Array(await out.arrayBuffer());
        let binary = '';
        for (let i = 0; i < bytes.length; i += 0x8000) {
          binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        }
        return { jpeg: btoa(binary), width, height, origWidth: original.width, origHeight: original.height };
      }, { data: b64, limit: longSide });
      const jpeg = Buffer.from(result.jpeg, 'base64');
      if (jpeg.length <= BUDGET_BYTES || longSide <= 1024) {
        fs.writeFileSync(output, jpeg);
        console.log(JSON.stringify({ width: result.width, height: result.height, origWidth: result.origWidth,
          origHeight: result.origHeight, bytes: jpeg.length, longSide }));
        return 0;
      }
      longSide -= 256;
    }
  } finally {
    await browser.close();
  }
}

process.exitCode = await main(process.argv.slice(2));
