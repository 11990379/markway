# 书途同归 · 先收着 快速收藏插件

工具栏点图标（或按 Ctrl+Shift+S）把当前页收藏到 https://your-domain.example.com/，默认存入「先收着」。
右键菜单可「收藏此页 / 收藏链接」。新建标签页直接打开管理网页（搜索框自动聚焦）。首次使用在弹窗里输入管理网页登录密码一次，之后 30 天免登录。

## 安装（每个浏览器装一次）

先解压 zip，得到 `xianshouzhe-extension` 文件夹，放到一个不会删的位置（如文档目录）。

### 百分浏览器 / Chrome / Edge
1. 地址栏打开扩展管理页：百分 `chrome://extensions`（或菜单→扩展中心），Chrome `chrome://extensions`，Edge `edge://extensions`
2. 打开右上角「开发者模式」
3. 点「加载已解压的扩展程序」，选择解压出的 `xianshouzhe-extension` 文件夹
4. 在工具栏把「书途同归 · 先收着」图标固定出来（点拼图图标→固定）

### 夸克浏览器（电脑版）
1. 打开插件中心/扩展管理，开启开发者模式（或「加载本地扩展」）
2. 选择 `xianshouzhe-extension` 文件夹加载
3. 固定图标到工具栏

## 使用
- 点图标：弹窗确认标题/文件夹/备注后保存（会提示是否已收藏、同域名建议文件夹）
- Ctrl+Shift+S：不弹窗，直接存入「先收着」，图标打勾提示（快捷键可在扩展管理页→键盘快捷键里改）
- 右键页面或链接：「收藏此页 / 收藏链接到先收着 · 书途同归」
- 临时电脑不用装插件，打开管理网页手动收藏即可

## 说明
- 权限最小化：activeTab、contextMenus、storage，仅访问 your-domain.example.com
- 登录凭据为服务器签发的 30 天令牌，存在浏览器本地；改管理网页密码或「退出所有设备」后需重新登录
- 源码在本目录，manifest.json / popup.html / popup.js / background.js / icons/
