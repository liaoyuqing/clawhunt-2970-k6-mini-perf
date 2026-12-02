# k6 Load Test - Member Mini-Program (Home & Resource Hall)

性能压测工程：对会员小程序 5 类高频接口做 k6 压测，验证「活动当天集中打开峰值」
场景下的 P95 与错误率是否满足验收阈值，并提供阈值不达标时构建失败（非零退出）的门禁。

- 被测服务：仓库自带的 **FastAPI 接口桩**（固定虚构数据，无真实个人信息/企业信息）
- 压测工具：**k6 v2.4.0**
- 正式场景：**300 VU 持续 15 分钟**（activity-day peak）
- 验收阈值：**P95 < 800ms** 且 **错误率 < 0.5%**，任一不满足时 k6 退出码非 0

---

## 1. 覆盖的 5 类小程序接口

| # | 类别 | 方法 | 路径 | 说明 | k6 tag |
|---|------|------|------|------|--------|
| 1 | 首页聚合 | GET | /api/mini/home | banners / 快捷入口 / 统计 / 推荐聚合 | `api=home` |
| 2 | 资源大厅列表与筛选 | GET | /api/mini/resources | 支持 category / keyword / page / page_size | `api=resources` |
| 3 | 供需详情 | GET | /api/mini/demands/{id} | 单条供需详情 | `api=demand` |
| 4 | 活动瀑布流分页 | GET | /api/mini/activities | page / page_size，has_more + next_cursor | `api=activity` |
| 5 | 我的页面 | GET | /api/mini/profile | 会员信息 / 计数 / 菜单 | `api=profile` |

辅助端点：`GET /api/mini/resources/{id}` 资源详情、`GET /health` 健康检查。
所有接口要求在请求头携带会员 Bearer 令牌，缺失返回 401。

---

## 2. 环境依赖

- Python 3.11+（实测 3.11.9）
- FastAPI / Uvicorn / pytest（见 `requirements.txt`）
- k6 v2.4.0 可执行文件（Windows: `k6.exe`；也可用官方发布包）

安装 Python 依赖：

```
pip install -r requirements.txt
```

单元测试（验证接口桩 5 类接口均 200 且字段齐全）：

```
python -m pytest -q
```

预期：`7 passed`。

---

## 3. 运行步骤

### 3.1 启动接口桩（终端 A）

```
python -m uvicorn app.main:app --host <loopback-host> --port 8080
```

接口桩默认绑定本机回环地址与 8080 端口（属实现细节，可用环境变量 `MOCK_HOST` /
`MOCK_PORT` 调整）。响应延迟由 `MOCK_DELAY_MS`（毫秒，默认 12）控制，可按接口用
`MOCK_DELAY_HOME_MS` 等变量单独注入，用于阈值门禁演示。

### 3.2 运行 k6（终端 B）

正式场景（300 VU / 15 分钟）：

```
k6 run --summary-export results/summary.json k6/script.js
```

本地演示（快速走通全流程，非正式时长）：

```
k6 run --summary-export results/summary.json -e VUS=20 -e DURATION=30s k6/script.js
```

脚本通过环境变量注入目标与登录态：

| 变量 | 默认 | 说明 |
|------|------|------|
| `BASE_URL` | `http://<loopback>:8080` | 被测服务基地址 |
| `MEMBER_TOKEN` | `demo-member-token-0001` | 虚构会员登录态；对接真实环境时替换 |
| `VUS` | `300` | 虚拟用户数（正式场景） |
| `DURATION` | `15m` | 持续时长（正式场景） |

> **正式参数 vs 本地演示**：脚本默认即正式场景 **300 VU / 15 分钟**。
> 本文档所附的结果文件 `results/summary.json` 是**本地演示参数 `VUS=20 DURATION=30s`**
> 实跑产生的（用于在交付环境快速复现，非正式时长）。请勿宣称已跑满 15 分钟；
> 正式压测请在具备相应负载能力的压测机上用默认参数执行。

---

## 4. 结果文件与关键数字（本地演示 20 VU / 30s 实跑）

结果文件：[`results/summary.json`](results/summary.json)；控制台完整输出：[`results/console-output.txt`](results/console-output.txt)；
逐接口汇总（由 summary.json 解析）：[`results/per-api-metrics.json`](results/per-api-metrics.json)。

> 下表的逐接口数字由 `scripts/summarize.py` 直接从 `results/summary.json` 解析得到，可复跑核对：
> `python scripts/summarize.py results/summary.json --json results/per-api-metrics.json`。
> k6 的 `--summary-export` 会把带标签的指标记录为独立键（如 `http_req_duration{api:home}`），因此逐接口 P95 与错误率可从导出文件直接取得。

本次实跑（`VUS=20 DURATION=30s`，接口桩默认 12ms 延迟）：

| API | 请求数 | P95 (ms) | 错误率 |
|-----|-------:|---------:|-------:|
| home | 9505 | 17.63 | 0.00% |
| resources | 9505 | 17.84 | 0.00% |
| demand | 9505 | 17.60 | 0.00% |
| activity | 9505 | 17.80 | 0.00% |
| profile | 9505 | 17.69 | 0.00% |

- 总体 P95：**17.72 ms**（阈值 P95 < 800 ms，通过）
- 总体错误率：**0.000%**（阈值 < 0.5%，通过）
- 业务检查：**142575 / 142575 通过（100%）**
- 迭代数：9505，总请求数：47525
- 运行退出码：**0**（全部阈值满足）

---

## 5. 阈值门禁自证（不达标时非零退出）

k6 的阈值（`options.thresholds`）既是验收标准，也是 CI 门禁：任一阈值不满足时
k6 进程以非零退出码结束（本例 `99`），从而阻断流水线。

自证方法（详见 [`docs/checks/`](docs/checks/)）：

1. 启动接口桩时注入慢响应：`MOCK_DELAY_HOME_MS=1200`（首页 1.2s）
2. 运行短压测：`k6 run -e VUS=5 -e DURATION=15s k6/script.js`
3. 观察阈值：

   | 阈值 | 结果 | 实测 |
   |------|------|------|
   | http_req_duration p(95)<800 | 未通过 | p(95)=1.2s |
   | http_req_duration{api:home} p(95)<800 | 未通过 | p(95)=1.22s |
   | http_req_failed rate<0.005 | 通过 | 0.00% |

4. **进程退出码 = 99（非零）**，即构建被门禁拦截。

证据：[`docs/checks/gate-fail-console.txt`](docs/checks/gate-fail-console.txt)（控制台，
含 `✗` 标记与 `K6_EXIT=99`）、[`docs/checks/gate-fail-summary.json`](docs/checks/gate-fail-summary.json)
（机器摘要）、[`docs/checks/gate-fail-note.txt`](docs/checks/gate-fail-note.txt)（说明）。

恢复正式阈值后重新实跑即退出码 0（见第 4 节 `results/`）。

---

## 6. 阈值定义（`k6/script.js` 的 `options.thresholds`）

整体门禁：

```json
{
  "http_req_duration": ["p(95)<800"],
  "http_req_failed": ["rate<0.005"]
}
```

并按 `api` tag 逐接口设置 `http_req_duration{api:*}` 与 `http_req_failed{api:*}` 同阈值，
另有业务检查成功率 `api_checks_rate > 0.995`。每个接口用 `group()` 包裹并打 `api` tag，
因此结果文件里可按接口逐项查看 P95 与错误率。

---

## 7. 工程结构

```
.
├─ app/                  FastAPI 接口桩（5 类接口 + 固定虚构响应）
│  └─ main.py
├─ k6/
│  └─ script.js          压测脚本（options.thresholds / 5 个 api tag / 登录态 / BASE_URL）
├─ results/              一次真实运行的结果（summary.json + per-api-metrics.json + 控制台输出）
├─ scripts/summarize.py  从 summary.json 解析逐接口 P95/错误率并输出表格/JSON
├─ docs/checks/          阈值门禁自证（不达标非零退出的控制台+摘要）
├─ tests/                pytest：5 类接口 200 且字段齐全
├─ requirements.txt
└─ README.md
```

---

## 8. 对接点（接入真实 S3-MINI 小程序接口）

本工程依赖 S3-MINI（会员小程序）可用接口，当前用接口桩先行，真实对接只需：

1. 将 `BASE_URL` 指向真实网关基地址（如 `-e BASE_URL=https://<gateway-host>`）。
2. 将 `MEMBER_TOKEN` 换成真实测试会员的登录态 token（推荐由登录接口换取后注入，
   或由 CI 密钥注入；**不要把真实 token 提交进仓库**）。
3. 真实接口若字段或分页参数与本桩不同，按实际契约调整 `k6/script.js` 中对应的
   `check()` 断言与查询参数即可；`api` tag 与阈值结构无需改动。
4. 真实接口的限流/鉴权若不同，相应调整请求头（`HEADERS`）。

接口桩与真实服务遵循同一响应包络（`{code,message,data}`），便于平滑切换。

---

## 9. 说明

- 所有数据均为虚构（会员、企业、资源、活动），不含任何真实个人信息或企业信息。
- 金额字段以「分」为整数单位（`price_cents` / `budget_cents`）。
