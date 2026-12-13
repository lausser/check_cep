// Benchmark timing hook (spec 032, contracts/engine-adapter.md "Timing hook").
// Internal and undocumented for test authors: locateByImage records the
// screenshot capture time and its total time per call; the benchmark harness
// reads them with take().
const MAX_ENTRIES = 256;

let captureMs = [];
let totalMs = [];

function record(capture, total) {
  captureMs.push(capture);
  totalMs.push(total);
  if (captureMs.length > MAX_ENTRIES) {
    captureMs.shift();
    totalMs.shift();
  }
}

/** Return the recorded durations since the last take() and clear them. */
function take() {
  const taken = { captureMs, totalMs };
  captureMs = [];
  totalMs = [];
  return taken;
}

module.exports = { record, take };
