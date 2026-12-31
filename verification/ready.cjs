// Pause after Node initializes the file descriptors and before its main
// module starts. This preload never reads stdin or changes the verifier.
const fs = require('node:fs');
fs.writeSync(1, 'ready\n');
const signal = Buffer.alloc(1);
if (fs.readSync(Number(process.env.START_FD), signal, 0, 1) !== 1) {
  throw new Error('missing start signal');
}
