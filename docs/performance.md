# 本地 HTTP 性能记录

2026-12-22，Windows，Python 3.13.12。每个接口串行预热 10 次，再取 100 次，每个请求读取完整响应体。一次实测如下，单位为毫秒。

| 请求 | 输入 | P50 | P95 |
| --- | --- | ---: | ---: |
| GET /api/demo | 北京两日行程 | 1.644 | 2.086 |
| POST /api/trip/guides | 青岛，有什么好吃的 | 1.504 | 1.981 |
| GET /api/memory/trips/{id} | 读取已保存的示例 | 3.460 | 4.038 |
| PUT /api/memory/trips/{id} | 同一行程按版本连续更新 | 7.157 | 7.873 |

## 复现

在已安装依赖并构建前端的 Windows 项目根目录运行以下命令，无需打开网页。

```cmd
.venv\Scripts\python.exe -X utf8 backend\benchmark_http.py --samples 100
```

[脚本](../backend/benchmark_http.py) 在本机随机端口启动 Uvicorn，用临时 SQLite 数据库隔离正式行程。它复用同一个 HTTP 连接，按接口分组测量，检查状态码和关键字段，保存本次结果到 reports/http.json。排序后取向上取整的第 50% 和 95% 位，预热数据不参与计算。

测试覆盖回环网络、HTTP 处理、服务端序列化和响应读取。它不含客户端 JSON 解码、进程和索引冷启动、浏览器渲染、第三方地图查询及模型推理。单连接实测不能推算多用户吞吐量。不同机器的磁盘、后台负载和缓存均会影响结果。

[模型与用量评测](evaluation.md) 单独报告生成耗时和 Token。[检索评测](retrieval.md) 记录了资料库规模、命中与误推荐。三种测试分别回答接口是否快、生成成本多高、资料是否相关。
