"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { inferFacingFromPose } = require("./source_facing_inference");

function parseArgs(argv) {
  const result = {
    image: "",
    output: "assets/source_orientation.detected.json",
    claudeRoot: "D:\\claude",
    minimumConfidence: 0.7,
  };
  for (let index = 0; index < argv.length; index += 1) {
    const key = argv[index];
    const value = argv[index + 1];
    if (key === "--image") result.image = value;
    else if (key === "--output") result.output = value;
    else if (key === "--claude-root") result.claudeRoot = value;
    else if (key === "--minimum-confidence") result.minimumConfidence = Number(value);
    else continue;
    index += 1;
  }
  if (!result.image) throw new Error("--image is required");
  return result;
}

function contentType(filePath) {
  const extension = path.extname(filePath).toLowerCase();
  return {
    ".js": "text/javascript",
    ".wasm": "application/wasm",
    ".data": "application/octet-stream",
    ".binarypb": "application/octet-stream",
    ".tflite": "application/octet-stream",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
  }[extension] || "application/octet-stream";
}

function serveFile(response, filePath) {
  if (!fs.existsSync(filePath) || !fs.statSync(filePath).isFile()) {
    response.writeHead(404);
    response.end("not found");
    return;
  }
  response.writeHead(200, {
    "Content-Type": contentType(filePath),
    "Cache-Control": "no-store",
  });
  fs.createReadStream(filePath).pipe(response);
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  const imagePath = path.resolve(options.image);
  const outputPath = path.resolve(options.output);
  const claudeRoot = path.resolve(options.claudeRoot);
  const playwrightPath = path.join(claudeRoot, "node_modules", "playwright");
  if (!fs.existsSync(imagePath)) throw new Error(`source image not found: ${imagePath}`);
  if (!fs.existsSync(playwrightPath)) throw new Error(`Playwright not found: ${playwrightPath}`);
  const { chromium } = require(playwrightPath);

  const server = http.createServer((request, response) => {
    const requestPath = decodeURIComponent((request.url || "/").split("?")[0]);
    if (requestPath === "/") {
      response.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      response.end(`<!doctype html>
<html><body>
<script src="/vendor/pose-runtime/tfjs-core.js"></script>
<script src="/vendor/pose-runtime/tfjs-converter.js"></script>
<script src="/vendor/pose-runtime/tfjs-backend-webgl.js"></script>
<script src="/vendor/mediapipe/pose/pose.js"></script>
<script src="/vendor/pose-runtime/pose-detection.js"></script>
</body></html>`);
      return;
    }
    if (requestPath === "/source") {
      serveFile(response, imagePath);
      return;
    }
    if (requestPath.startsWith("/vendor/")) {
      const relative = requestPath.slice(1).replaceAll("/", path.sep);
      const resolved = path.resolve(claudeRoot, relative);
      const vendorRoot = path.resolve(claudeRoot, "vendor") + path.sep;
      if (!resolved.startsWith(vendorRoot)) {
        response.writeHead(403);
        response.end("forbidden");
        return;
      }
      serveFile(response, resolved);
      return;
    }
    response.writeHead(404);
    response.end("not found");
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  const origin = `http://127.0.0.1:${address.port}`;
  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      args: ["--use-gl=swiftshader", "--enable-webgl"],
    });
    const page = await browser.newPage();
    await page.goto(origin, { waitUntil: "load" });
    const detection = await page.evaluate(async ({ origin, minimumConfidence }) => {
      if (!window.poseDetection || !window.Pose) {
        throw new Error("local BlazePose runtime failed to load");
      }
      const detector = await window.poseDetection.createDetector(
        window.poseDetection.SupportedModels.BlazePose,
        {
          runtime: "mediapipe",
          enableSmoothing: false,
          modelType: "heavy",
          solutionPath: `${origin}/vendor/mediapipe/pose`,
        }
      );
      const image = new Image();
      image.src = `${origin}/source`;
      await image.decode();
      const poses = await detector.estimatePoses(image, {
        maxPoses: 1,
        flipHorizontal: false,
      });
      if (typeof detector.dispose === "function") detector.dispose();
      return {
        pose: Array.isArray(poses) && poses.length > 0 ? poses[0] : null,
        imageSize: [image.naturalWidth, image.naturalHeight],
        minimumConfidence,
      };
    }, { origin, minimumConfidence: options.minimumConfidence });

    const inference = inferFacingFromPose(detection.pose, options.minimumConfidence);
    const sourceHash = crypto.createHash("sha256").update(fs.readFileSync(imagePath)).digest("hex");
    const projectRoot = path.resolve(__dirname, "..");
    const relativeImage = path.relative(projectRoot, imagePath).replaceAll(path.sep, "/");
    const report = {
      schema_version: 1,
      source_image: relativeImage.startsWith("..") ? imagePath : `res://${relativeImage}`,
      source_sha256: sourceHash,
      facing: inference.facing,
      runtime_facing: inference.facing,
      normalization_applied: false,
      confidence: inference.confidence,
      minimum_confidence: options.minimumConfidence,
      method: "visual_pose_landmarks",
      evidence: {
        ...inference.evidence,
        image_size: detection.imageSize,
        detector: "BlazePose Heavy via local MediaPipe",
      },
    };
    fs.mkdirSync(path.dirname(outputPath), { recursive: true });
    fs.writeFileSync(outputPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
    process.stdout.write(`${JSON.stringify(report)}\n`);
    process.exitCode = report.facing === "unknown" ? 2 : 0;
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

main().catch((error) => {
  console.error(error && error.stack ? error.stack : error);
  process.exitCode = 1;
});
