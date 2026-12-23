# MoviePilot-Plugins

个人 MoviePilot V3 插件库，可直接作为插件市场源添加。

## 插件列表

### 特效字幕监控 Plus（EffectSubtitleWatchPlus）

基于 [zkmydgth/MoviePilot-Plugins](https://github.com/zkmydgth/MoviePilot-Plugins) 的「特效字幕监控」增强而来，GPL v3 许可。

在原插件「定时浏览站点最新种子 → 发现带“特效”的资源 → 推送通知」的基础上，增加：

- **通知带详情链接**：每条新资源在通知里附带一个可点击的「站点详情」链接（`NotificationContent.links`）。
- **详情页表格**：把「最近命中」从纯文本改成表格（`VTable`），列含资源、规格、大小、做种、站点。
- **一键下载**：每行一个「下载」按钮，走 MoviePilot 下载链（`DownloadChain.download_single`）提交到你的下载器，进入下载管理。**只有主动点击才下载，绝不自动下载。**
- **保留原插件全部配置项**：关键词、匹配范围、监控站点、检查间隔、排除词、基线、单次推送上限、制作组正则、立即检查等均不变。

## 使用

1. 在 MoviePilot 插件市场里添加本仓库为插件源：
   `https://github.com/djxwolf/MoviePilot-Plugins`
2. 安装「特效字幕监控 Plus」。
3. 配置插件（与原插件一致），启用后即可在通知里点链接、在详情页一键下载。

## 许可

GPL v3，详见 [LICENSE](LICENSE)。
