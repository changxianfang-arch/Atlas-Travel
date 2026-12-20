# 途序 Atlas · 可核验的多智能体旅行规划

输入城市、日期、偏好与预算，查看逐日行程、费用和数据来源状态。高德没有覆盖的日期不显示预报。模型少写一天时，服务会拒收并请求一次重新生成。

**Python 3.13 · FastAPI · HelloAgents · MCP · Vue 3 · TypeScript**

![途序首页](docs/home.png)

## 先试一次，无需密钥

Windows 环境需安装 Python 3.13（含 py 启动器）和 Node.js 22 或 24（含 npm）。在仓库根目录打开 CMD，首次安装需要联网。

```cmd
setup.cmd
start.cmd
```

打开 [本机首页](http://127.0.0.1:8130/)，点击左侧「北京 · 中轴线与湖畔」。编辑行程，删除故宫，确认总额从 682 元变为 622 元。点击取消编辑后应恢复 682 元。示例使用固定地点、价格和相对日期，不调用模型、地图与照片服务。保持启动窗口开启，按 Ctrl+C 停止。

![离线示例与费用](docs/result.png)

## 如何开启在线规划

复制 `backend/.env.example` 为 `backend/.env`，填好后重新启动。保留已有配置时无须复制。在线请求可能产生第三方费用。

| 变量 | 作用 |
| --- | --- |
| LLM_BASE_URL、LLM_MODEL_ID、LLM_API_KEY | 支持 OpenAI Chat Completions 及流式输出的模型服务，填写对应服务的兼容地址和模型名 |
| AMAP_API_KEY | 高德 Web 服务 Key，用于服务端 MCP 查询 |
| AMAP_WEB_JS_KEY、AMAP_JS_CODE | 可选，高德 Web 端 JS API 配置，会提供给本机浏览器。留空时显示文字路线 |
| UNSPLASH_ACCESS_KEY | 可选，高德未返回匹配照片时按景点检索图片。名称与图片描述不匹配时显示标注为旅行插画的替代图 |

服务默认监听 127.0.0.1。请勿提交 .env、个人日志、浏览器网络面板截图或密钥。本版本针对单用户本机演示。公开部署前需单独处理鉴权、配额、浏览器地图密钥代理和第三方许可。在线模式会将城市、出行信息及备注发送到模型服务，检索服务也会接收对应的查询词。

## 规划过程

![四阶段行程进度](docs/planning.png)

等待页按后端事件更新。模型开始返回每日行程后，页面显示正在编排的天数。整合时若连接中断，服务保留专家结果并重试一次。试用时可以输入「青岛，4 天，预算 2000 元，想逛本地人常去的街区和市场」，检查每天的餐食、住宿天数和总额。

## 从输入到行程

```mermaid
flowchart TD
  A[旅行表单] --> B[日期与配置检查]
  B --> C[高德 MCP 检索]
  C --> D[景点专家]
  C --> E[天气专家]
  C --> F[住宿专家]
  D --> G[行程规划 Agent]
  E --> G
  F --> G
  G --> H[结构校验与费用复算]
  H -->|首次不合法| G
  H -->|通过| I[编辑、路线与导出]
```

| 第十三章基础功能 | 本仓库的改造 | 如何验证 |
| --- | --- | --- |
| 专家顺序执行、提示词引导工具调用 | 协调器显式调用高德 MCP，检索后最多三个专家并发分析，规划者汇总 | 查看执行记录或运行线程屏障测试 |
| 定时器模拟进度 | POST 流逐行发送阶段、条数、累计毫秒与降级原因 | 查看浏览器中的 /api/trip/stream 响应 |
| 模型给出天气和总价 | 按出行日期过滤预报，按门票、三餐、住宿、交通估算复算，并展示超支额 | 篡改模拟总额，确认复算仍为 682 元 |
| 按给定顺序连线 | 编辑模式支持固定首站的日内访问顺序优化 | 3 至 8 个景点可点击优化，保存或撤销 |
| 使用首张搜索图片 | 校验图片说明、按 ID 去重、显示摄影者链接并限制同时检索量 | 故宫不能匹配仅含天坛描述的候选 |

**取舍。** 查询工具由工作流固定调用，模型负责分析和组合。景点与住宿只使用候选作为参考，生成地址与坐标仍需复核。费用来自估算，预算是软约束。顺序优化枚举最多 7! 种固定起点的开放路径，按球面距离比较，不考虑交通拥堵、地形或营业时间。长行程可能超过模型输出上限。工具无数据时会跳过对应分析，详情见结果页的规划过程。模型回复连续两次未通过检查时返回错误，不自动套用示例。

## 复现与测试

在构建前端后运行以下命令。Windows 安装脚本已包含这两项。

```cmd
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -X utf8 backend\check_local.py
```

- [编排和校验](backend/app/agents/workflow.py) · [角色与模型约束](backend/app/agents/trip_planner_agent.py) · [流式输出与路径排序](backend/app/api/routes/trip.py)
- [前端请求](frontend/src/services/api.ts) · [行程编辑与地图](frontend/src/views/Result.vue) · [回归测试](backend/check_local.py)
- [验证记录](docs/validation.md) · [Windows CI](.github/workflows/check.yml) · [本地接口文档](http://127.0.0.1:8130/docs)

修改前端后在 frontend 文件夹执行 `npm run build` 并刷新网页。仅改后端时重启服务即可。后端 API 包括 GET /api/demo、POST /api/trip/plan、POST /api/trip/stream 和 POST /api/trip/order。流式接口每行一个 JSON，包含 event、result 或 error 之一。时间字段 ms 表示从本次规划开始的累计耗时。

## 来源与许可

源自 Datawhale [Hello-Agents 第十三章智能旅行助手](https://github.com/datawhalechina/hello-agents/tree/8e7cfaac1449512e12d85d8bf10271bfa39a8b9e/code/chapter13/helloagents-trip-planner)，原作者为 Datawhale 与项目贡献者。本仓库保留教学项目的角色设计、模型和界面等基础代码，并修改了检索与编排、提示词、验证、前端、测试和启动流程。按照上游 [CC BY-NC-SA 4.0](LICENSE.txt) 署名、非商业性使用、相同方式共享。第三方库和服务分别遵循各自的许可与条款。

## 附近店铺与实景图

在线结果页用景点坐标调用高德 Web 服务，早餐靠近首站，午餐靠近中间站（偶数取靠前一站），晚餐与酒店靠近末站。滚动到相应区域时，每项最多展示两家候选，点击名称在高德查看。餐馆优先匹配部分菜系关键词，没有匹配时退到附近分类检索。距离为直线估计，店铺与菜品、饮食限制、营业状态及住宿预算需要单独核对。候选不改变行程预算。相同周边检索结果在进程内缓存十分钟，最多 128 项。高德可能按请求计入配额。离线示例不发起这些请求。
