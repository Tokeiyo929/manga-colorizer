"use strict";

// Generate a WeChat preview QR (scan with WeChat to open the current code instantly).
// Usage: node ci/preview.js [--private-key-path <path>] [--robot N]

const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

function parseArgs(argv) {
  const result = {};
  for (let i = 0; i < argv.length; i += 1) {
    const key = argv[i];
    if (!key.startsWith("--")) throw new Error(`Unknown argument: ${key}`);
    const value = argv[i + 1];
    result[key.slice(2)] = value && !value.startsWith("--") ? value : "";
    i += 1;
  }
  return result;
}

function defaultKeyPath() {
  if (process.env.MC_PRIVATE_KEY) return process.env.MC_PRIVATE_KEY;
  const sibling = path.resolve(__dirname, "..", "..", "outfit-scorer", "ci", "profiles", "private.wxd40973d90aa34b31.key");
  if (fs.existsSync(sibling)) return sibling;
  return "";
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const projectPath = path.resolve(__dirname, "..", "weapp");
  const config = JSON.parse(fs.readFileSync(path.join(projectPath, "project.config.json"), "utf8"));
  const privateKeyPath = path.resolve(args["private-key-path"] || defaultKeyPath());
  if (!privateKeyPath || !fs.existsSync(privateKeyPath)) throw new Error("private key not found");

  let ci;
  try { ci = require("miniprogram-ci"); }
  catch (_) {
    const { createRequire } = require("module");
    const globalRoot = execSync("npm root -g", { encoding: "utf8" }).trim();
    ci = createRequire(path.join(globalRoot, "noop.js"))("miniprogram-ci");
  }

  const robot = Number(args.robot || "30");
  const dest = path.resolve(__dirname, "..", "output", `preview-robot${robot}.png`);

  const project = new ci.Project({
    appid: config.appid,
    type: "miniProgram",
    projectPath,
    privateKeyPath,
    ignores: ["node_modules/**/*"],
  });

  const result = await ci.preview({
    project,
    desc: "manga-colorizer preview " + gitCommitSafe(),
    robot,
    qrcodeFormat: "image",
    qrcodeOutputDest: dest,
    pagePath: "pages/viewer/viewer",
    setting: { es6: true, es7: true, minify: true, autoPrefixWXSS: true },
  });
  console.log(`PREVIEW_SUCCESS qrcode=${dest}`);
  console.log(`PREVIEW_RESULT ${JSON.stringify(result || {})}`);
}

function gitCommitSafe() {
  try { return execSync("git rev-parse --short HEAD", { encoding: "utf8" }).trim(); }
  catch (_) { return "nogit"; }
}

main().catch((error) => {
  console.error(error && error.stack ? error.stack : String(error));
  process.exit(1);
});
