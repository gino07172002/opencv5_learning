"use strict";

const { spawnSync } = require("child_process");
const path = require("path");

const projectDir = path.resolve(__dirname, "..");
const result = spawnSync(
  "godot",
  ["--headless", "--path", projectDir, "--script", "res://tools/export_current_rig_to_spine.gd"],
  { cwd: projectDir, encoding: "utf8", shell: true }
);

if (result.stdout) process.stdout.write(result.stdout);
if (result.stderr) process.stderr.write(result.stderr);
process.exit(result.status === null ? 1 : result.status);
