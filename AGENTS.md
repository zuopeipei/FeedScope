# FeedScope 个人维护

- 本项目是 `howardli/FeedScope` 的个人 fork，`origin` 为 `zuopeipei/FeedScope`，`upstream` 为原仓库。`personal` 分支基于 `v0.4.0`，已迁入知乎选中答主置顶和跟随终端主题功能。
- 使用 `uv sync --locked` 准备项目环境，使用 `uv run --locked feedscope` 启动。功能修改在本仓库的 `src/feedscope/` 完成，旧安装目录的补丁流程已退出日常维护。
- 本机 `~/.local/bin/feedscope` 指向项目的 `.venv/bin/feedscope`。源码改动在下次启动时生效。
- 开发约定和离线检查命令见 `CONTRIBUTING.md`，保持现有用户配置、登录态与存档路径兼容。
