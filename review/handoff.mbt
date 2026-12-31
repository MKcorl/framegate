///|
/// A hold requests human review. It does not change the underlying audit.
#derive(Eq)
pub(all) enum Handoff {
  Allow
  Review
  Reject
  Unassessed
}

///|
pub impl ToJson for Handoff with fn to_json(self) {
  match self {
    Allow => Json("allow")
    Review => Json("review")
    Reject => Json("reject")
    Unassessed => Json("unassessed")
  }
}

///|
/// Require the same exact low-scale measurement and ceiling as the base
/// decision. Callers must verify track, decode count and pixel identity.
pub fn SeamReview::handoff(
  self : SeamReview,
  passed : Bool,
  seam_delta : Double?,
  limit : Double,
) -> Handoff {
  guard limit > 0.0 &&
    limit == self.seam_max &&
    seam_delta is Some(delta) &&
    delta == self.at160.delta else {
    return Unassessed
  }
  if !passed {
    return Reject
  }
  match self.direction {
    BothWithin => Allow
    Above320Only => Review
    // An alleged pass at a disabled or failing low scale is inconsistent.
    Disabled | Above160Only | BothAbove => Unassessed
  }
}
