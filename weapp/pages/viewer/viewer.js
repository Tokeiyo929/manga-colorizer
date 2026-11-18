const data = require("../../data.js");

// 启动页：点「开始阅读」跳进第一个分包的阅读页
// （分包页面导航会自动下载分包，这是最可靠的分包资源加载方式）
Page({
  data: { total: 0 },

  onLoad() {
    this.setData({ total: data.pages.length });
  },

  start() {
    const first = data.pages[0];
    if (!first) {
      wx.showModal({ title: "无内容", content: "先在本地运行 tools/package_weapp.py 打包页面", showCancel: false });
      return;
    }
    if (!getApp().mode) getApp().mode = "color";
    wx.navigateTo({ url: "/" + first.pkg + "/viewer?idx=0" });
  },
});
