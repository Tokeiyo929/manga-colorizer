const data = require("../../data.js");

Page({
  data: {
    pages: [],
    idx: 0,
    mode: "color", // color | orig
    src: "",
    pkgState: {}, // pkg -> loaded | loading
    loading: false,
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

  pkgOf(item) {
    return item.pkg;
  },

  ensurePkg(pkg) {
    return new Promise((resolve) => {
      if (!pkg || this.data.pkgState[pkg] === "loaded") return resolve(true);
      if (this.data.pkgState[pkg] === "loading") {
        // 简单轮询等待（分包量小，下载很快）
        const timer = setInterval(() => {
          if (this.data.pkgState[pkg] !== "loading") {
            clearInterval(timer);
            resolve(this.data.pkgState[pkg] === "loaded");
          }
        }, 200);
        return;
      }
      this.setData({ ["pkgState." + pkg]: "loading" });
      wx.loadSubpackage({
        name: pkg,
        success: () => this.setData({ ["pkgState." + pkg]: "loaded" }, resolve(true)),
        fail: () => {
          wx.showToast({ title: "分包下载失败", icon: "none" });
          this.setData({ ["pkgState." + pkg]: "failed" }, resolve(false));
        },
      });
    });
  },

  show(idx) {
    const item = this.data.pages[idx];
    if (!item) return;
    this.setData({ loading: true, idx, label: idx + 1 + " / " + this.data.pages.length });
    this.ensurePkg(item.pkg).then((ok) => {
      if (!ok) { this.setData({ loading: false }); return; }
      const src = item[this.data.mode];
      // 预加载一帧再切换，避免闪白
      wx.getImageInfo({
        src: "/" + src,
        success: () => this.setData({ src, loading: false }),
        fail: () => this.setData({ src, loading: false }),
      });
    });
  },

  switchMode() {
    const mode = this.data.mode === "color" ? "orig" : "color";
    this.setData({ mode });
    this.show(this.data.idx);
  },

  tapImage(e) {
    const w = e.currentTarget.dataset.w || 375;
    const x = e.detail.x;
    // 用窗口宽度三分区：左 1/3 上一页，右 2/3 下一页
    if (x < wx.getSystemInfoSync().windowWidth / 3) this.prev();
    else this.next();
  },

  next() {
    if (this.data.idx + 1 < this.data.pages.length) this.show(this.data.idx + 1);
  },

  prev() {
    if (this.data.idx > 0) this.show(this.data.idx - 1);
  },
});
