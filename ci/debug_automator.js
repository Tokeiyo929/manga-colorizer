"use strict";

// 用微信开发者工具自动化在本地模拟器里跑 weapp，取证「一直加载中」：
// 抓 console/exception + 页面 data + 手动调用 wx.loadSubpackage 的真实回调。

const AUTOMATOR = "D:/GitHub/wx-devtools-automation/node_modules/miniprogram-automator";
const CLI = "D:\\Tencent\\微信web开发者工具\\cli.bat";
const PROJECT = "D:\\GitHub\\manga-colorizer\\weapp";

function log(...a) {
  console.log(...a.map((x) => (typeof x === "string" ? x : JSON.stringify(x))));
}

async function main() {
  const automator = require(AUTOMATOR);
  log("[boot] launching devtools for", PROJECT);
  const miniProgram = await automator.launch({
    cliPath: CLI,
    projectPath: PROJECT,
    port: 9421,
    timeout: 90000,
  });
  log("[boot] attached");

  miniProgram.on("console", (msg) => log("[console]", msg.type, msg.args));
  miniProgram.on("exception", (err) => log("[exception]", err.message, err.stack));

  await new Promise((r) => setTimeout(r, 8000));

  try {
    const page = await miniProgram.currentPage();
    log("[page]", page.path);
    const data = await page.data();
    log("[data.pages.length]", data.pages && data.pages.length);
    log("[data.pkgState]", data.pkgState);
    log("[data.src]", data.src);
    log("[data.loading]", data.loading);
    log("[data.mode]", data.mode);
    if (data.pages && data.pages[0]) log("[data.pages[0]]", data.pages[0]);
  } catch (e) {
    log("[page-err]", e.message);
  }

  // 手动验证 loadSubpackage 是否回调
  const res = await miniProgram.evaluate(() => {
    return new Promise((resolve) => {
      let done = false;
      wx.loadSubpackage({
        name: "pkg00",
        success: () => { done = true; resolve("SUCCESS"); },
        fail: (e) => { done = true; resolve("FAIL " + JSON.stringify(e)); },
      });
      setTimeout(() => { if (!done) resolve("NO-CALLBACK-AFTER-6S"); }, 6000);
    });
  });
  log("[manual loadSubpackage]", res);

  // 检查分包文件在模拟器里是否可读
  const info = await miniProgram.evaluate(() => {
    return new Promise((resolve) => {
      wx.getImageInfo({
        src: "/pkg00/color/ch01_p001.jpg",
        success: (r) => resolve("IMG OK " + r.width + "x" + r.height),
        fail: (e) => resolve("IMG FAIL " + JSON.stringify(e)),
      });
    });
  });
  log("[manual getImageInfo]", info);

  await miniProgram.close();
  log("[done]");
}

main().catch((e) => {
  console.error("LAUNCH_ERR", e && (e.stack || e.message) || String(e));
  process.exit(1);
});
