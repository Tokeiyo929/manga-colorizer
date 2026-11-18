const data = require("../../data.js");

Page({
  data: {
    pages: [],
    idx: 0,
    mode: "color", // color | orig
    src: "",
    loading: false,
    error: "",
    label: "",
  },

  onLoad() {
    const pages = data.pages;
    if (!pages.length) {
      wx.showModal({ title: "无内容", content: "先在本地运行 tools/package_weapp.py 打包页面", showCancel: false });
      return;
    }
    this.setData({ pages });
    this.show(0);
  },

  show(idx) {
    const item = this.data.pages[idx];
    if (!item) return;
    const src = item[this.data.mode];
    this.setData({ loading: true, error: "", idx, label: idx + 1 + " / " + this.data.pages.length });
    // 基础库 3.x 支持直接跨分包读图（自动触发分包下载）；
    // wx.loadSubpackage 在 3.17 已移除，preDownloadSubpackage 参数不受支持，故不再显式预下载。
    wx.getImageInfo({
      src: "/" + src,
      success: () => this.setData({ src, loading: false }),
      fail: (e) =>
        this.setData({
          loading: false,
          error: "图片读取失败（点此重试）: " + ((e && e.errMsg) || "?"),
        }),
    });
  },

  retry() {
    this.show(this.data.idx);
  },

  switchMode() {
    this.setData({ mode: this.data.mode === "color" ? "orig" : "color", error: "" });
    this.show(this.data.idx);
  },

  onTouchEnd(e) {
    if (e.changedTouches && e.changedTouches[0]) this._lastTapX = e.changedTouches[0].clientX;
  },

  tapImage() {
    const width = wx.getSystemInfoSync().windowWidth;
    if ((this._lastTapX || 0) < width / 3) this.prev();
    else this.next();
  },

  next() {
    if (this.data.idx + 1 < this.data.pages.length) this.show(this.data.idx + 1);
  },

  prev() {
    if (this.data.idx > 0) this.show(this.data.idx - 1);
  },
});
