// Candidate engine adapter S2: @opencvjs/node (OpenCV.js WASM build for Node).
// Internal seam, not public API (spec 032, contracts/engine-adapter.md).
// loadOpenCV() compiles the WASM module once and resolves to the cv namespace.
const { createOpenCvJsEngine } = require('./opencv-js-common');
const { version } = require('@opencvjs/node/package.json');

module.exports = {
  id: `@opencvjs/node@${version}`,
  ...createOpenCvJsEngine(() => require('@opencvjs/node').loadOpenCV().then((cv) => ({ cv }))),
};
