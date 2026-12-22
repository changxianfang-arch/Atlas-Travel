# Docker 本机部署

适用于具备 Docker Engine 和 Docker Compose v2 的 Linux 环境或 Windows Docker Desktop 的 Linux 容器模式。项目使用浏览器与后端同源服务。第一次构建需要下载基础镜像和 npm、PyPI 依赖。

## 不配置密钥体验

在仓库根目录运行。如 Windows 版已在运行，请先在其启动窗口按 Ctrl+C 释放 8130 端口。若希望完全离线体验，请确认当前终端没有导出在线服务密钥。

```bash
docker compose up -d --build --wait
docker compose ps
```

打开 [首页](http://127.0.0.1:8130/) 体验北京示例、攻略预览和本机保存。[健康检查](http://127.0.0.1:8130/health) 返回 healthy 表示应用可响应。它不验证第三方密钥。

## 使用在线规划

按照 [README](../README.md#如何开启在线规划) 配置 backend/.env。保留已有文件。在线请求会将相应输入发送到第三方，并可能产生费用。

```bash
docker compose --env-file backend/.env up -d --build --wait
```

Compose 仅传入模型、高德、照片服务的七个变量。不要分享展开环境变量后的 Compose 输出、容器检查信息或网络面板截图。地图 JS 配置会发送至浏览器。更新配置后重新执行启动命令，单纯重启不会重新注入配置。

## 存储与停止

- 镜像通过 Node 22 构建 Vue，Python 3.13 以普通用户运行 FastAPI。容器内监听 0.0.0.0，宿主机仅发布到 127.0.0.1。项目没有账号隔离，勿直接开放公网。
- 命名卷 atlas-data 挂载在 /atlas/backend/runtime，包含行程库和用量日志。它与 Windows 直接启动时的 backend/runtime 相互独立。切换启动方式后，原记录仍在原来的存储位置。
- 在相同项目目录执行 `docker compose down` 停止并保留命名卷。不要添加删除卷的选项。含私人数据的卷或数据库请勿上传至 GitHub。
- 构建使用 backend/requirements.txt 的兼容范围。requirements-win.lock 包含 Windows 专用包，仅供 Windows 原生安装。容器的间接依赖版本可能随时间变化。

## 验收与排障

若启动失败，先看 `docker compose ps` 和 `docker compose logs --tail 60 atlas`。端口冲突时只需停止另一个 Atlas 实例。若仅有在线调用失败，先检查是否带了 --env-file 参数，再检查服务权限和网络。更新前端或知识库后需重新构建镜像。

[CI](../.github/workflows/check.yml) 的 container 作业会构建镜像、运行离线测试、检查非 root 身份和配置文件隔离，写入带随机标识的北京样例，强制重建容器，复读后删除该样例。仓库不发布镜像。实际通过情况以对应提交的工作流为准。
