# Additional controls after reviewing the first candidate

The [first candidate](https://github.com/MKcorl/framegate/tree/1ce27be84f7411e56f3e2fd3333c00bfe6646fb9)
only checked changes from frame zero. A stationary pattern held between
two identical endpoints can pass that check. Frame counts alone also
cannot distinguish a short variable-rate pulse from sustained motion.
The [original protocol](CONFIRMATION-PROTOCOL.md) stays intact.

Before evaluating these challenges on the new implementation, add a
veto to the **newly restored** passes only. Keep the existing motion
floor, seam ceilings and required triple. Within a qualifying triple:

- At least one of its two internal steps must exceed the existing
  temporal activity cutoff (strictly greater than 0.1% of the maximum
  possible gray difference) at **both** finer scales on the same step.
- The first and last timestamps of the triple must span at least one
  nominal frame interval at the requested rate. The PTS list in decoded
  frame order must be complete and strictly increasing. Never infer
  timing from average FPS. A lost measurement must retain the refusal.

Take the earliest qualifying window and its first common active step.
Reject a stationary middle pattern and a compressed variable-rate pulse.
Preserve the corresponding moving and normal-timing controls. Repeat
the original controls and all existing engineering regressions. A lost
technical positive or any new false pass against either reference blocks
adoption. These are regression checks after seeing the earlier results,
not a new blind holdout or evidence of perceptual quality. Noise, flashes
and repeated changes can still mimic motion. Use immutable input files.
