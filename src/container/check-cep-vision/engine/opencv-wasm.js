// Baseline engine adapter: opencv-wasm (OpenCV 4.3 compiled to WebAssembly).
// Internal seam, not public API (spec 032, contracts/engine-adapter.md).
const { cv } = require('opencv-wasm');
const { version } = require('opencv-wasm/package.json');

/**
 * Convert an RGBA image into a grayscale OpenCV matrix. The caller deletes it.
 */
function toGrayMat(image) {
  const rgba = cv.matFromImageData({
    data: new Uint8ClampedArray(image.data.buffer, image.data.byteOffset, image.data.byteLength),
    width: image.width,
    height: image.height,
  });
  const gray = new cv.Mat();
  try {
    cv.cvtColor(rgba, gray, cv.COLOR_RGBA2GRAY, 0);
  } finally {
    rgba.delete();
  }
  return gray;
}

/**
 * RGBA → gray, then normalized cross-correlation (TM_CCOEFF_NORMED).
 *
 * The returned map's data is a view on the WASM heap; it stays valid until
 * dispose() deletes the result matrix (no OpenCV allocation may happen in
 * between).
 */
function matchTemplateGray(source, template) {
  const sourceGray = toGrayMat(source);
  let templateGray = null;
  const result = new cv.Mat();
  try {
    templateGray = toGrayMat(template);
    cv.matchTemplate(sourceGray, templateGray, result, cv.TM_CCOEFF_NORMED);
  } catch (error) {
    result.delete();
    throw error;
  } finally {
    sourceGray.delete();
    if (templateGray) {
      templateGray.delete();
    }
  }
  return {
    rows: result.rows,
    cols: result.cols,
    data: result.data32F,
    dispose() {
      result.delete();
    },
  };
}

module.exports = {
  id: `opencv-wasm@${version}`,
  ready: () => Promise.resolve(),
  matchTemplateGray,
};
