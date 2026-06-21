"use strict";

const assert = require("node:assert/strict");
const { inferFacingFromPose } = require("./source_facing_inference");

function pose(noseX, score = 0.95) {
  const keypoints = Array.from({ length: 33 }, () => ({ x: 0, y: 0, score: 0 }));
  keypoints[0] = { x: noseX, y: 90, score };
  keypoints[11] = { x: 110, y: 210, score };
  keypoints[12] = { x: 190, y: 210, score };
  keypoints[23] = { x: 120, y: 430, score };
  keypoints[24] = { x: 180, y: 430, score };
  return { keypoints };
}

const left = inferFacingFromPose(pose(95));
assert.equal(left.facing, "screen_left");
assert.ok(left.confidence >= 0.7);

const right = inferFacingFromPose(pose(205));
assert.equal(right.facing, "screen_right");
assert.ok(right.confidence >= 0.7);

const ambiguous = inferFacingFromPose(pose(151));
assert.equal(ambiguous.facing, "unknown");
assert.ok(ambiguous.confidence < 0.7);

const weak = inferFacingFromPose(pose(95, 0.2));
assert.equal(weak.facing, "unknown");

console.log("PASS source facing inference");
