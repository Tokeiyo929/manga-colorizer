const manifest = require("./data.js");
// manifest: { total, start, pkgMap: [{pkg, count}], pages: [{name, orig, color}] }
// 由 tools/package_weapp.py 生成，分包自包含，不 require 主包文件。

function pkgOfGlobal(m, g) {
  let acc = 0;
  for (const p of m.pkgMap) {
    if (g < acc + p.count) return p.pkg;
    acc += p.count;
  }
  return null;
}

Page({
  data: {
    idx: 0, // 全局页序
    mode: "color",
    src: "",
    loading: false,
    error: "",
    label: "",
  },

  onLoad(options) {
    const last = manifest.total - 1;
    const idx = Math.min(Math.max(Number(options.idx || 0), 0), last);
    if (!getApp().mode) getApp().mode = "color";
    this.setData({ idx, mode: getApp().mode });
    this.show(idx);
  },

  show(idx) {
    const owner = pkgOfGlobal(manifest, idx);
    if (!owner) return;
    if (owner !== "__PKG__") {
      // 跨分包：跳到目标分包内的阅读页（导航自动触发该分包下载）
      getApp().mode = this.data.mode;
      wx.redirectTo({ url: "/" + owner + "/viewer?idx=" + idx });
      return;
    }
    const local = manifest.pages[idx - manifest.start];
    const src = "__PKG__/" + local[this.data.mode]; // 绝对路径必须带分包前缀
    this.setData({ loading: true, error: "", idx, label: idx + 1 + " / " + manifest.total });
    // 本分包资源：页面能打开=分包已下载，同包图片必可读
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
    const mode = this.data.mode === "color" ? "orig" : "color";
    getApp().mode = mode;
    this.setData({ mode, error: "" });
    this.show(this.data.idx);
  },

  onTouchEnd(e) {
    if (e.changedTouches && e.changedTouches[0]) this._x = e.changedTouches[0].clientX;
  },

  tapImage() {
    const w = wx.getSystemInfoSync().windowWidth;
    if ((this._x || 0) < w / 3) this.prev();
    else this.next();
  },

  next() {
    if (this.data.idx + 1 < manifest.total) this.show(this.data.idx + 1);
  },

  prev() {
    if (this.data.idx > 0) this.show(this.data.idx - 1);
  },
});
