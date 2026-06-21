// POC step 1 of the Spine -> Godot pipeline.
//
// Drives the D:/claude editor headlessly (Playwright + Chromium), loads a
// native project payload, then calls the editor's own buildSpineJsonData()
// to produce a REAL Spine 4.x JSON export. This is the exact format the
// editor's "Export Spine" button writes, so the Godot importer (step 2)
// gets authentic data, not a hand-massaged fixture.
//
// Usage:
//   node tools/spine_export_headless.js \
//     --project D:/claude/runs/hscene_seethrough.json \
//     --out     D:/opencvTest/godot-character-demo/assets/spine/hscene.spine.json
//
// Exit 0 on success; 2 on setup error; 1 on export error.
"use strict";

const fs = require("fs");
const http = require("http");
const path = require("path");

const EDITOR_ROOT = "D:/claude";

function flagValue(name, fallback = null) {
  const i = process.argv.indexOf(name);
  return i >= 0 && i + 1 < process.argv.length ? process.argv[i + 1] : fallback;
}

const projectPath = flagValue("--project", path.join(EDITOR_ROOT, "runs/hscene_seethrough.json"));
const outPath = flagValue("--out", path.resolve(__dirname, "../assets/spine/export.spine.json"));

let playwright;
try { playwright = require(path.join(EDITOR_ROOT, "node_modules/playwright")); }
catch (e) { console.error("Playwright not found in D:/claude/node_modules:", e.message); process.exit(2); }

const MIME = {
  ".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
  ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
  ".gif": "image/gif", ".webp": "image/webp", ".wasm": "application/wasm",
  ".svg": "image/svg+xml", ".woff": "font/woff", ".woff2": "font/woff2",
};

function serveRequest(req, res) {
  const clean = req.url.split("?")[0].split("#")[0];
  const rel = clean === "/" ? "/index.html" : decodeURIComponent(clean);
  const abs = path.normalize(path.join(EDITOR_ROOT, rel));
  if (!abs.startsWith(path.normalize(EDITOR_ROOT))) { res.writeHead(403); res.end("forbidden"); return; }
  fs.stat(abs, (err, stat) => {
    if (err || !stat.isFile()) { res.writeHead(404); res.end("not found"); return; }
    res.writeHead(200, { "Content-Type": MIME[path.extname(abs).toLowerCase()] || "application/octet-stream", "Cache-Control": "no-store" });
    fs.createReadStream(abs).pipe(res);
  });
}

async function main() {
  const projectData = JSON.parse(fs.readFileSync(projectPath, "utf-8"));

  const server = http.createServer(serveRequest);
  const port = await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(server.address().port));
  });
  const baseUrl = `http://127.0.0.1:${port}/`;
  console.error("server:", baseUrl);

  const browser = await playwright.chromium.launch({ headless: true });
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") pageErrors.push("console: " + m.text()); });

  try {
    await page.goto(baseUrl, { waitUntil: "load", timeout: 30000 });
    await page.waitForFunction(
      () => { try { return typeof state === "object" && state && typeof applyProjectPayload === "function" && typeof buildSpineJsonData === "function"; } catch (_) { return false; } },
      null, { timeout: 10000 }
    );

    const result = await page.evaluate(async ({ proj, SYNTH_SWING }) => {
      try {
        const ok = await applyProjectPayload(proj);
        if (!ok) return { error: "applyProjectPayload returned falsy" };

        // POC: if the loaded project has no bone keyframes, synthesize a
        // simple skeletal swing so the export->import->play pipeline has real
        // motion to verify. Writes keys directly in the in-memory track shape
        // the exporter reads ({time, value}; rotate value = degrees).
        if (SYNTH_SWING) {
          const anim = state.anim.animations[0];
          const bones = state.mesh.rigBones || [];
          const findBone = (name) => bones.findIndex((b) => b && b.name === name);
          // Editor stores bone rotation in RADIANS internally; the exporter
          // converts to degrees. So amp here is in degrees, converted to rad.
          const swing = (boneName, ampDeg) => {
            const idx = findBone(boneName);
            if (idx < 0) return false;
            const a = ampDeg * Math.PI / 180;
            anim.tracks[`bone:${idx}:rotate`] = [
              { time: 0.0, value: 0 },
              { time: 0.5, value: a },
              { time: 1.0, value: 0 },
              { time: 1.5, value: -a },
              { time: 2.0, value: 0 },
            ];
            return true;
          };
          anim.duration = 2.0;
          // Swing both arms in opposite phase + a little forearm follow.
          swing("arm_l", 35); swing("forearm_l", 20);
          swing("arm_r", -35); swing("forearm_r", -20);
        }
        const built = buildSpineJsonData();
        const json = built && built.json ? built.json : built;
        return {
          json,
          summary: {
            bones: (json.bones || []).length,
            slots: (json.slots || []).length,
            skins: Array.isArray(json.skins) ? json.skins.length : Object.keys(json.skins || {}).length,
            animations: Object.keys(json.animations || {}),
          },
        };
      } catch (e) { return { error: String(e && e.stack || e) }; }
    }, { proj: projectData, SYNTH_SWING: process.argv.includes("--synth-swing") });

    if (result.error) {
      console.error("export failed:", result.error);
      if (pageErrors.length) console.error("page errors:\n" + pageErrors.join("\n"));
      await browser.close(); await new Promise((r) => server.close(r));
      process.exit(1);
    }

    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, JSON.stringify(result.json, null, 2));
    console.error("wrote", outPath);
    console.log(JSON.stringify(result.summary, null, 2));
  } finally {
    await browser.close();
    await new Promise((r) => server.close(r));
  }
}

main().catch((e) => { console.error(e); process.exit(2); });
