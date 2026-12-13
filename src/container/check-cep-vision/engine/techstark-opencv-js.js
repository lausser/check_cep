// Candidate engine adapter S1: @techstark/opencv-js (OpenCV.js WASM build).
// Internal seam, not public API (spec 032, contracts/engine-adapter.md).
// The module is either a Promise of the cv namespace or a Module object whose
// runtime starts asynchronously; both cases follow the package README.
const { createOpenCvJsEngine } = require('./opencv-js-common');
const { version } = require('@techstark/opencv-js/package.json');

function loadCv() {
  const cvModule = require('@techstark/opencv-js');
  if (cvModule instanceof Promise) {
    return cvModule.then((cv) => ({ cv }));
  }
  if (cvModule.Mat) {
    return Promise.resolve({ cv: cvModule });
  }
  return new Promise((resolve) => {
    cvModule.onRuntimeInitialized = () => resolve({ cv: cvModule });
  });
}

module.exports = {
  id: `@techstark/opencv-js@${version}`,
  ...createOpenCvJsEngine(loadCv),
};
