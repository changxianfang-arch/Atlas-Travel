# 途序 Atlas 架构

浏览器与后端同源。Windows 启动器和 Docker 使用同一个 [FastAPI 入口](../backend/local_app.py)，静态资源来自 Vue 的构建目录。

```mermaid
flowchart TD
  UI[Vue 表单和结果页] --> API[FastAPI 路由]
  API -->|新建行程| W[工作流协调器]
  API -->|只改一天| R[局部修改与范围校验]
  API -->|保存和恢复| M[(SQLite)]
  W --> T[高德 MCP]
  T -->|按日期补缺| F[Open-Meteo]
  W --> K[本地攻略检索]
  R --> K
  T --> S[景点专家]
  T --> H[住宿专家]
  F --> A[可用天气分析]
  K --> S
  S --> P[行程规划模型]
  H --> P
  A --> P
  K --> P
  P --> V[日期核验和预算复算]
  R --> V
  V -->|完整规划首次校验失败| P
  V -->|通过| O[结果或修改预览]
  O --> UI
```

图中箭头表示数据依赖。已有高德天气完整时直接进入天气分析，天气全缺时跳过分析。在线单日修改会单独调用编辑模型。用量由模型客户端采集，写入 backend/runtime/usage.jsonl。

## 一次在线规划

1. [路由](../backend/app/api/routes/trip.py) 核对日期和配置，通过 NDJSON 返回事件。无密钥示例使用独立的 /api/demo，不伪装成在线生成结果。
2. [工作流](../backend/app/agents/workflow.py) 启动高德 MCP 子进程，调度景点、天气、住宿查询。[天气服务](../backend/app/services/forecast.py) 将预报与行程日期对齐。缺失日期允许保留空白。
3. [本地检索](../backend/app/services/guides.py) 在同城内合并关键词和 LSA 向量候选。传入规划提示词的是资料摘要，浏览器显示的链接直接来自资料库。详情见[检索评测](retrieval.md)。
4. 三类专家按可用证据并发工作。单个专家失败时保留原始候选，规划者汇总生成。服务端独立核对每日日期、景点、餐食、住宿与费用，完整规划初次校验失败后允许重写一次。流中断重试与结构校验重试是两个独立机制。
5. 前端收到结果后将在线行程写入本机库。图片、地图和周边店铺在浏览器展示阶段加载，未计入规划模型耗时。

## 只改第二天午餐

```mermaid
sequenceDiagram
  participant U as 用户
  participant F as 结果页
  participant B as FastAPI
  participant L as 编辑模型
  participant D as SQLite
  U->>F: 只改第二天午餐为素面
  F->>B: 原行程、日期索引和要求
  B->>B: 校验目标，检索同城餐食资料
  B->>L: 指定一餐、偏好、历史和可用预算
  L-->>B: 菜品、说明、费用
  B->>B: 复制锁定字段，验证并复算全程
  B-->>F: 修改预览与本次用量
  alt 用户采用
    F->>B: 保存新行程和打开时的版本号
    B->>D: 按 ID 和版本更新
    D-->>B: 更新行数
    B-->>F: 新版本号或 409 冲突
  else 用户放弃
    F->>F: 保留原安排和已发生的用量
  end
```

[修改服务](../backend/app/agents/revise.py) 处理目标范围及预算。[行程库](../backend/app/api/routes/memory.py) 通过条件更新避免过期页面覆盖新记录。单日修改不重新查询全部景点；新建议的开放状态、位置和饮食限制仍需核实。
