"use strict";

// 模拟器导航取证 v3：所有页面操作走 evaluate + getCurrentPages() 实时栈顶。

const AUTOMATOR = "D:/GitHub/wx-devtools-automation/node_modules/miniprogram-automator";
const CLI = "D:/Tencent/微信web开发者工具/cli.bat";
const PROJECT = "D:/GitHub/manga-colorizer/weapp";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function snap(mp, tag) {
  const info = await mp.evaluate(() => {
    const stack = getCurrentPages();
    const p = stack[stack.length - 1];
    const d = p ? p.data : {};
    return { path: p ? p.route : "(none)", src: d.src || "-", err: d.error || "-", label: d.label || "-" };
  });
  console.log(`[${tag}] ${JSON.stringify(info)}`);
  return info;
}

async function main() {
  const automator = require(AUTOMATOR);
  const mp = await automator.launch({ cliPath: CLI, projectPath: PROJECT, port: 9434, timeout: 90000 });
  await sleep(8000);

  await snap(mp, "boot");

  await mp.evaluate(() => {
    const stack = getCurrentPages();
    stack[stack.length - 1].start();
  });
  await sleep(3000);
  await snap(mp, "start");

  for (let i = 0; i < 12; i++) {
    await mp.evaluate(() => {
      const stack = getCurrentPages();
      stack[stack.length - 1].next();
    });
    await sleep(1200);
    const s = await snap(mp, "next" + (i + 1));
    if (s.err !== "-") break;
  }

  await mp.disconnect();
  console.log("[done]");
}

main().catch((e) => {
  console.error("ERR", e && (e.message || e));
  process.exit(1);
});
