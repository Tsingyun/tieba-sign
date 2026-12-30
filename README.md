# 百度贴吧自动签到

基于 GitHub Actions 的百度贴吧自动签到工具，每天自动帮你完成所有关注贴吧的签到。

## 特性

- 🚀 使用移动端 API，每次签到经验 **+6**（PC 端仅 +2）
- 🔒 BDUSS 安全存储在 GitHub Secrets 中
- ⏰ 每天错峰运行三次（北京时间 07:17 / 10:43 / 22:41），已签到自动跳过，避开 Actions 整点排队
- 📊 详细的签到结果日志
- ⚡ 随机延迟 + 失败自动重试 + 失败提醒（可选 Bark / Telegram）

## 使用步骤

### 1. Fork 或创建仓库

点击 GitHub 右上角的 **Use this template** → **Create a new repository**，或直接将代码推送到你的新仓库。

### 2. 获取 BDUSS

1. 用浏览器打开 [百度贴吧](https://tieba.baidu.com/) 并登录
2. 按 `F12` 打开开发者工具
3. 切换到 **Application**（应用程序）标签
4. 左侧找到 **Cookies** → `tieba.baidu.com`
5. 找到 `BDUSS`，复制它的值

### 3. 配置 GitHub Secrets

1. 进入你的 GitHub 仓库
2. 点击 **Settings** → **Secrets and variables** → **Actions**
3. 点击 **New repository secret**
4. Name 填 `BDUSS`，Value 粘贴刚才复制的 BDUSS
5. 点击 **Add secret**

### 4. 启用 Actions

1. 进入仓库的 **Actions** 标签
2. 找到 "百度贴吧自动签到" workflow
3. 点击 **Enable workflow**（如果提示需要启用的话）

### 5. 测试运行

1. 在 Actions 页面，点击 **百度贴吧自动签到**
2. 点击右侧的 **Run workflow** → **Run workflow**
3. 等待执行完成，查看签到结果

## 自定义运行时间

编辑 `.github/workflows/sign.yml` 中的 `cron` 表达式：

```yaml
schedule:
  # UTC 时间，北京时间 = UTC + 8；建议用非整点 + 多个错峰时间，减少排队延迟和漏跑
  - cron: "17 23 * * *"   # 每天 07:17 北京时间
  - cron: "43 2 * * *"    # 每天 10:43 北京时间
  - cron: "41 14 * * *"   # 每天 22:41 北京时间（晚间兜底）
```

> 重复运行是安全的：已签到的贴吧会返回 `160002`，脚本会记为「已经签到」，不会重复签到。

## 可选：失败提醒

只要有任意贴吧签到失败，任务就会标红并在 Actions 页面显示汇总；如还想收到推送，可在 Settings → Secrets and variables → Actions 中按需添加：

| Secret | 说明 |
|---|---|
| `BARK_KEY` | Bark 推送 key（填 `https://api.day.app/` 后面的那段） |
| `TG_BOT_TOKEN` | Telegram Bot token |
| `TG_CHAT_ID` | 接收提醒的 chat ID |

未配置时静默跳过，全部成功时不推送，避免打扰。

## 项目结构

```
.
├── .github/workflows/sign.yml   # GitHub Actions 配置
├── sign.py                      # 签到脚本
├── requirements.txt             # Python 依赖
└── README.md                    # 本文件
```

## 常见问题

**Q: BDUSS 多久会过期？**
A: 通常一个月左右，过期后签到会全部失败，需要重新获取并更新 GitHub Secret。

**Q: 签到失败怎么办？**
A: 进入 Actions 页面查看运行日志。常见原因：BDUSS 过期、网络波动、贴吧被关闭。

**Q: 会有验证码吗？**
A: 使用移动端接口 + 随机延迟 (1~3秒)，一般不会触发验证码。

## License

MIT
