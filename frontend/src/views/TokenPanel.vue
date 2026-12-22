<template>
  <details class="meter">
    <summary>
      <span>模型用量</span
      ><strong>{{ show(total) }} Token{{ missing ? "（不完整）" : "" }}</strong
      ><small>{{ calls.length }} 次调用 · {{ seconds(duration) }} 秒</small>
    </summary>
    <p v-if="missing">
      有 {{ missing }} 次调用未返回用量，合计仅包含已知数据。
    </p>
    <div class="stats">
      <span
        >输入 <b>{{ show(sum("input")) }}</b></span
      ><span
        >输出 <b>{{ show(sum("output")) }}</b></span
      ><span
        >单日预览 <b>{{ changes.length }} 次</b></span
      >
    </div>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>环节</th>
            <th>输入</th>
            <th>输出</th>
            <th>合计</th>
            <th>耗时</th>
          </tr>
        </thead>
        <tbody v-for="(u, i) in records" :key="u.request_id">
          <tr class="group">
            <th>
              {{
                u.operation === "plan"
                  ? "首次规划"
                  : "单日预览 " + (base ? i : i + 1)
              }}
            </th>
            <td>{{ show(u.input) }}</td>
            <td>{{ show(u.output) }}</td>
            <td>{{ show(u.total) }}</td>
            <td>{{ seconds(u.ms) }}s</td>
          </tr>
          <tr v-for="(c, j) in u.calls" :key="j">
            <td>{{ labels[c.role] || c.role }}{{ c.ok ? "" : " · 失败" }}</td>
            <td>{{ show(c.input) }}</td>
            <td>{{ show(c.output) }}</td>
            <td>{{ show(c.total) }}</td>
            <td>{{ seconds(c.ms) }}s</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p>
      含已收到的预览，即使未采用或已撤销。耗时按请求累加，并行步骤会重叠。仅统计模型服务返回的用量，—
      表示未知。
    </p>
  </details>
</template>
<script setup lang="ts">
import { computed } from "vue";
import type { Usage } from "@/types";
const props = defineProps<{ base?: Usage | null; changes: Usage[] }>();
const records = computed(() =>
  props.base ? [props.base, ...props.changes] : props.changes,
);
const calls = computed(() => records.value.flatMap((r) => r.calls));
const duration = computed(() => records.value.reduce((a, r) => a + r.ms, 0));
const missing = computed(() =>
  records.value.reduce((a, r) => a + r.missing, 0),
);
function sum(key: "input" | "output" | "total") {
  const known = calls.value.filter((c) => c[key] != null);
  return known.length ? known.reduce((acc, c) => acc + (c[key] ?? 0), 0) : null;
}
const total = computed(() => sum("total"));
const show = (n: number | null) =>
  n == null ? "—" : n.toLocaleString("zh-CN");
const seconds = (ms: number) => (ms / 1000).toFixed(1);
const labels: Record<string, string> = {
  spots: "景点",
  hotels: "住宿",
  weather: "天气",
  plan: "整合行程",
  revise: "单日调整",
};
</script>
<style scoped>
.meter {
  margin: 0 0 18px;
  padding: 15px 20px;
  background: white;
  border: 1px solid #cfe4dc;
  border-radius: 14px;
  color: #124f46;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
summary {
  cursor: pointer;
  line-height: 1.9;
}
summary span {
  font-weight: bold;
  margin-right: 16px;
}
small {
  float: right;
  color: #54736a;
  font-size: 13px;
}
.stats {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  padding: 14px 0;
}
.stats b {
  margin-left: 5px;
}
.scroll {
  overflow: auto;
  max-height: 320px;
}
table {
  width: 100%;
  border-collapse: collapse;
  white-space: nowrap;
  text-align: right;
}
td,
th {
  padding: 8px 10px;
  border-bottom: 1px solid #edf2f0;
}
td:first-child,
th:first-child {
  text-align: left;
}
.group {
  background: #eaf6f1;
  font-weight: bold;
}
p {
  font-size: 12px;
  line-height: 1.7;
  color: #526c66;
  margin-bottom: 0;
}
@media (max-width: 650px) {
  small {
    display: block;
    float: none;
  }
  td,
  th {
    padding: 6px;
    font-size: 12px;
  }
  .meter {
    padding: 12px;
  }
}
</style>
