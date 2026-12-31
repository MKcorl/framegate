# Confirming motion with finer measurements

Frozen before running the new rule. The three disagreements in the 61-source
development set were already known. This is a correction study, not a blind
accuracy estimate. The 640-wide reference is measured separately from the
product. Neither a high resolution nor a human-readable label implies human
ground truth. Do not send private footage or individual private predictions.

1. Keep v1/v2 replay, the ordinary verdict and the endpoint-only guard intact.
   Evaluate a separate strict full-video mode. Carry the original audit in
   the output. Leave existing endpoint holds in review.
2. Only an otherwise valid single-track refusal caused solely by insufficient
   motion or its second peak can be reconsidered. Preserve the original
   motion floor and inclusive seam ceiling. Require both 160 and 320 seams
   to pass first. Check a complete independent traversal at 320 and 640
   (height 9/16 of width, area-scaled 8-bit grayscale). Require the same
   frame count, matching original 320 endpoints, both seams passing and at
   least three consecutive post-first frames simultaneously at or above
   the floor relative to frame zero at both finer scales. No isolated flash,
   disjoint peaks, missing data or partial decoder output may rescue a refusal.
   Extra checks apply only to the candidate refusals, not prior allows.
3. Re-evaluate the full 61 with the frozen engineering contracts and 320
   labels. Compare every new admission to both the 320 reference and a
   separately measured 640 reference. No additional incorrect automatic pass
   on either reference or controlled negatives is acceptable. Report the
   denominator, abstentions, corrections and unresolved cases separately.
   If the gate fails, retain the stricter prior result. No tuning by file,
   device or ID. Report two controls: relaxing the motion floor alone and
   checking the fine-scale peak without the consecutive-frame guard.
4. Isolate runtime comparison from rule changes. Compare the same per-frame
   integer SAD relative to the first frame, top two including ties, last SAD,
   longest qualifying run and earliest start, fixed 2.5% floor, same 320x180
   bytes. Use all D29 public recordings, excluding decode from timed kernels.
   Compare all supported MoonBit targets, Node and optimized C, including
   a dedicated SSE2 control where available. Validate all five outputs before
   retaining times. Report slowdowns and end-to-end costs separately.
   Keep historical evidence for the earlier rejected vector implementation.
