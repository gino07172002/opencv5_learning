"use strict";

const KP = Object.freeze({
  nose: 0,
  leftShoulder: 11,
  rightShoulder: 12,
  leftHip: 23,
  rightHip: 24,
});

function point(pose, index, minimumScore = 0.35) {
  const value = pose && Array.isArray(pose.keypoints) ? pose.keypoints[index] : null;
  if (!value || !Number.isFinite(value.x) || !Number.isFinite(value.y)) return null;
  const score = Number.isFinite(value.score) ? value.score : 1;
  if (score < minimumScore) return null;
  return { x: value.x, y: value.y, score };
}

function midpoint(a, b) {
  return {
    x: (a.x + b.x) * 0.5,
    y: (a.y + b.y) * 0.5,
    score: Math.min(a.score, b.score),
  };
}

function distance(a, b) {
  return Math.hypot(b.x - a.x, b.y - a.y);
}

function clamp(value, minimum, maximum) {
  return Math.max(minimum, Math.min(maximum, value));
}

function inferFacingFromPose(pose, minimumConfidence = 0.7) {
  const nose = point(pose, KP.nose);
  const leftShoulder = point(pose, KP.leftShoulder);
  const rightShoulder = point(pose, KP.rightShoulder);
  const leftHip = point(pose, KP.leftHip);
  const rightHip = point(pose, KP.rightHip);
  if (!nose || !leftShoulder || !rightShoulder || !leftHip || !rightHip) {
    return {
      facing: "unknown",
      confidence: 0,
      minimumConfidence,
      evidence: { reason: "required BlazePose landmarks are missing or weak" },
    };
  }

  const shoulderMid = midpoint(leftShoulder, rightShoulder);
  const hipMid = midpoint(leftHip, rightHip);
  const torsoLength = Math.max(1, distance(shoulderMid, hipMid));
  const bodyScale = Math.max(
    distance(leftShoulder, rightShoulder),
    distance(leftHip, rightHip),
    torsoLength * 0.35,
    1
  );
  const horizontalOffset = nose.x - shoulderMid.x;
  const normalizedOffset = horizontalOffset / bodyScale;
  const directionalStrength = clamp((Math.abs(normalizedOffset) - 0.08) / 0.12, 0, 1);
  const landmarkConfidence = Math.min(
    nose.score,
    shoulderMid.score,
    hipMid.score
  );
  const confidence = Number((directionalStrength * landmarkConfidence).toFixed(4));
  const facing = confidence >= minimumConfidence
    ? (horizontalOffset < 0 ? "screen_left" : "screen_right")
    : "unknown";

  return {
    facing,
    confidence,
    minimumConfidence,
    evidence: {
      nose_x: Number(nose.x.toFixed(3)),
      shoulder_mid_x: Number(shoulderMid.x.toFixed(3)),
      hip_mid_x: Number(hipMid.x.toFixed(3)),
      nose_relative_to_shoulder_mid: Number(normalizedOffset.toFixed(4)),
      landmark_confidence: Number(landmarkConfidence.toFixed(4)),
      reason: facing === "unknown"
        ? "profile direction is ambiguous or below confidence threshold"
        : "nose profile direction relative to shoulder and torso center",
    },
  };
}

module.exports = { inferFacingFromPose };
