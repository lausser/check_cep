// Shared matcher for OpenCV.js builds whose module becomes usable only after
// the WASM runtime has started (spec 032 candidate adapters). Internal seam,
// not public API (contracts/engine-adapter.md).

/**
 * Build the adapter functions around an OpenCV.js instance that is resolved
 * asynchronously by `loadCv()`.
 *
 * @param {() => Promise<{cv: object}>} loadCv resolves to `{ cv }` once the
 *   runtime is ready. The namespace is wrapped because an Emscripten Module
 *   can be a thenable, which a Promise would try to adopt.
 * @returns {{ ready(): Promise<void>, matchTemplateGray(source, template): object }}
 */
function createOpenCvJsEngine(loadCv) {
  let cv = null;
  let readyPromise = null;

  function ready() {
    if (!readyPromise) {
      readyPromise = Promise.resolve()
        .then(loadCv)
        .then(({ cv: instance }) => {
          if (!instance || typeof instance.matchTemplate !== 'function' || instance.TM_CCOEFF_NORMED === undefined) {
            throw new Error('OpenCV.js build has no matchTemplate/TM_CCOEFF_NORMED');
          }
          cv = instance;
        });
    }
    return readyPromise;
  }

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
   * RGBA → gray, then TM_CCOEFF_NORMED. The map's data is a view on the WASM
   * heap and stays valid until dispose().
   */
  function matchTemplateGray(source, template) {
    if (!cv) {
      throw new Error('vision engine used before ready() resolved');
    }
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

  return { ready, matchTemplateGray };
}

module.exports = { createOpenCvJsEngine };
