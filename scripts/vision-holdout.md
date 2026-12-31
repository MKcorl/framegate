# Secondary synthetic holdout

These 24 original procedural scenes provide 618 frames (8,899,200 bytes).
Each buffer is contiguous gray8 luma, 160 × 90, row-major, top left first.
Samples are equally spaced. A loop advances directly from its last frame to
frame zero in one step. Some scenes contain repeated flashes. Use numerical
evaluation without autoplay.

## Reproduce

Use standard Node.js in this directory. The generator imports no detector,
assets or test fixtures. Its deterministic noise seed is `0x37be89ad`.
Import `cases()` from `./vision-holdout.mjs` for fresh buffers. Pass only
the buffers and frame geometry to the system under test. Compare predictions
with the locked labels after saving the outputs.

Running the generator directly prints the lock manifest. Each record binds
the ID, frame count, SHA-256 of all raw bytes in playback order and all
three annotations. Compare the exact UTF-8 manifest bytes including final LF.

```sh
node -e "require('node:assert/strict').deepEqual(require('node:child_process').execFileSync(process.execPath,['vision-holdout.mjs']),require('node:fs').readFileSync('vision-holdout.lock.json'))"
```

Frozen `vision-holdout.lock.json` SHA-256

```text
c53425c3db9e815908f1005aae3b5b4fd49f885b11c3c265dd11f66f454ffc89
```

## Operational labels

Labels describe the programmed scene before any detector runs.

- **flicker** means a short full-field exposure pulse or rapid alternating
  exposure. A pulse spanning the wrap counts once. Smooth cyclic light,
  a local light, sensor grain and a scene replacement alone are negatives.
  The slow one-way ramp with an abrupt reset has no clear pulse duration.
  Its flicker field is null. Exclude null only for the affected task.
- **seam** means the geometry or its velocity breaks at the wrap. Closed
  orbits have matching position and tangent before pixel rounding. A moving
  stripe must finish a whole number of periods. The reversing trajectory
  returns to its starting point with the opposite velocity. A cut between
  two fixed views leaves different views on each side of the wrap.
  Illumination changes and random grain have no structural label by themselves.
- **motion** means sustained displacement of a local object or texture in
  a stationary setting. A tiny disc still counts. A single edit, fixed
  blinking patch and independently redrawn noise have no such trajectory.

Count each scene once per eligible task. Preserve the IDs of misses and
false alarms. Several scenes share geometry or noise. Results cover these
controlled stimuli only. There are no human ratings, real camera footage,
codec effects, timestamps or customer acceptance records in this set.
Keep this set outside tuning and training.
