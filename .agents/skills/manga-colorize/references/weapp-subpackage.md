# 微信小程序分包铁律（官方文档实证）

成品进 weapp/ 看图器时的硬约束：

1. 「packageA 无法使用 packageB 的资源」是官方规则——**主包读分包图片真机必挂**（开发者工具不校验，所以工具里看着能用）。
2. `wx.loadSubpackage` **从来不是小程序公开 API**（是小游戏的），不存在"3.x 移除"一说。
3. `wx.preDownloadSubpackage` 仅支持 `packageType:"workers"`，普通分包无 API 可预下载。
4. 分包 JS 用相对路径 require 主包文件报 `can not find module`。
5. **唯一可靠模式 = 阅读页放进分包内**，navigateTo 分包页面自动触发下载（weapp-mark/官方 demo 同款）；图片绝对路径要带分包前缀 `/pkg00/orig/x.jpg`。
6. preloadRule 每处页面共享 2MB 硬限额，只够逐级预热相邻分包（现行实现是链式预热）。

## 基础库 3.17.6 自动化取证

用 wx-devtools-automation 的补丁版 miniprogram-automator：launch → evaluate 里 `getCurrentPages()` 实时栈顶调方法（别拿 page 对象引用跨编译周期用，会 "No context found"）；探测结果写 `getApp()` 全局变量再轮询（别在 evaluate 里放长 Promise/并发探测，会超时）；每次换调试端口。

## 上传

`ci/upload-miniprogram.js` **复用 outfit-scorer 的密钥**（AppID wxd40973d90aa34b31，robot 版本线与拍照教练小程序互不干扰）；`ci/preview.js` 出预览二维码。
