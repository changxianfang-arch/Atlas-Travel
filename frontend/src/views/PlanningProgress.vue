<template>
  <div
    role="main"
    class="ticket"
    tabindex="-1"
    ref="ticket"
    aria-label="行程规划进度"
  >
    <div class="cover">
      <TravelScene moving />
      <div class="title">
        <small>ATLAS　 /　行程规划中</small>
        <h1>
          {{ city }}<span> · {{ days }} 天</span>
        </h1>
        <div>
          {{ start.split("-").join(".") }}　—　{{
            end.slice(5).replace("-", ".")
          }}
        </div>
      </div>
    </div>
    <div class="body">
      <div class="heading">
        <strong role="status">{{ headline }}</strong>
        <time aria-label="已等待时间"
          ><svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
          >
            <circle cx="12" cy="12" r="9" />
            <path d="M12 6v6l4 2" /></svg
          >{{ clock }}</time
        >
      </div>
      <ol>
        <li
          v-for="(item, i) in steps"
          :key="item.name"
          :class="{ done: i < stage, current: i === stage }"
        >
          <span class="number"
            ><svg
              v-if="i < stage"
              viewBox="0 0 20 20"
              width="20"
              height="20"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
            >
              <path d="m5 10 3 3 7-7" /></svg
            ><template v-else>0{{ i + 1 }}</template></span
          >
          <div class="copy">
            <b>{{ item.name }}</b>
            <div v-if="i <= stage">{{ item.detail }}</div>
          </div>
          <span class="tag" v-if="i === stage"><i /><i /><i />进行中</span>
          <span v-else class="state">{{
            i < stage ? "已完成" : "待开始"
          }}</span>
        </li>
      </ol>
      <div class="foot">
        {{ weatherHint || "行程生成后会自动打开，请保持当前页面开启。" }}
      </div>
    </div>
  </div>
</template>
<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from "vue";
import type { Trace } from "@/types";
import TravelScene from "./TravelScene.vue";
const props = defineProps<{
  events: Trace[];
  city: string;
  days: number;
  start: string;
  end: string;
}>();
const ticket = ref<HTMLElement>();
const elapsed = ref(0);
const began = Date.now();
let timer: number;
onMounted(() => {
  ticket.value?.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  timer = window.setInterval(
    () => (elapsed.value = Math.floor((Date.now() - began) / 1000)),
    1000,
  );
});
onUnmounted(() => clearInterval(timer));
const clock = computed(() =>
  [Math.floor(elapsed.value / 60), elapsed.value % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":"),
);
const stage = computed(() =>
  props.events.reduce(
    (n, e) =>
      e.stage === "verify"
        ? e.state === "running"
          ? 3
          : 4
        : e.stage === "plan"
          ? 2
          : ["weather", "spots", "hotels"].includes(e.stage)
            ? 1
            : n,
    0,
  ),
);
const headline = computed(
  () =>
    [
      "正在查找目的地信息",
      "正在筛选适合你的去处",
      "正在安排每天的路线",
      "正在核对行程",
      "行程已就绪",
    ][stage.value],
);
const weatherHint = computed(() => {
  const m = props.events
    .find((e) => e.stage === "weather" && e.detail.includes("预报覆盖"))
    ?.detail.match(/(\d+)\/(\d+)/);
  if (!m || m[1] === m[2]) return "";
  return Number(m[1])
    ? "仅部分日期有天气预报，出发前请再确认。"
    : "暂时没有出行日期的天气预报，行程会照常规划。";
});
const steps = computed(() => {
  const counts = props.events
    .filter((e) => e.stage === "mcp" && e.state === "ok")
    .map((e) => e.detail.match(/^(景点|住宿).*?([0-9]+) 条/))
    .filter(Boolean)
    .map((m) => m![1] + "候选 " + m![2] + " 处");
  const plan = props.events.filter((e) => e.stage === "plan");
  const last = plan[plan.length - 1];
  const writing = last?.detail.match(/正在编排第 (\d+) 天/);
  return [
    {
      name: "搜集目的地信息",
      detail:
        counts.join("　·　") ||
        (stage.value
          ? "已检查景点、住宿与天气数据"
          : "查找景点、住宿和天气预报"),
    },
    {
      name: "匹配旅行偏好",
      detail: props.events.some(
        (e) => ["spots", "hotels"].includes(e.stage) && e.state === "partial",
      )
        ? "部分资料有限，将参考现有信息安排"
        : "根据偏好筛选景点和住宿",
    },
    {
      name: "编排行程",
      detail:
        last?.state === "partial"
          ? "连接暂时中断，正在保留已有进度并重试"
          : last?.detail.includes("重新生成")
            ? "正在调整行程，补全缺失信息"
            : writing
              ? "正在编排第 " + writing[1] + " 天的路线与餐食"
              : "安排景点顺序、当地美食与每天的交通",
    },
    {
      name: "核对日期与费用",
      detail:
        props.events.find((e) => e.stage === "verify" && e.state === "ok")
          ?.detail || "检查行程天数，汇总旅行预算",
    },
  ];
});
</script>
<style scoped>
.ticket {
  max-width: 760px;
  margin: clamp(16px, 5vh, 58px) auto 0;
  background: white;
  border-radius: 24px;
  overflow: hidden;
  box-shadow: 0 15px 45px #153f3510;
  outline: none;
  border: 1px solid #dce6df;
}
.cover {
  position: relative;
  height: 208px;
  color: #144e45;
}
.title {
  position: absolute;
  top: 34px;
  left: 6%;
  width: 38%;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}
small {
  letter-spacing: 2px;
  font-size: 11px;
  font-weight: bold;
}
h1 {
  font-size: 36px;
  line-height: 1.25;
  margin: 12px 0 9px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
h1 span {
  font-size: 21px;
  font-weight: 500;
}
.body {
  padding: 25px 5% 22px;
}
.heading,
li,
time,
.tag {
  display: flex;
  align-items: center;
}
.heading {
  justify-content: space-between;
  gap: 8px;
  margin: 0 4px 16px;
  font-size: 21px;
}
time {
  font: 500 14px monospace;
  color: #41675d;
  gap: 6px;
}
ol {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  position: relative;
  gap: 16px;
  padding: 15px 18px;
  min-height: 64px;
  border-radius: 14px;
  color: #74827e;
}
li:not(:last-child)::after {
  content: "";
  position: absolute;
  left: 35px;
  top: calc(50% + 21px);
  height: calc(50% - 14px);
  border-left: 1px dashed #b1c8bd;
}
.number {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  font: 600 13px monospace;
  background: #f1f4f2;
  flex: none;
}
.copy {
  flex: 1;
  font-size: 15px;
}
.copy div {
  font-size: 13px;
  line-height: 1.55;
  color: #53736b;
  margin-top: 4px;
}
.done,
.current {
  color: #114f46;
}
.done .number {
  background: #dff3e9;
  color: #176654;
}
.current {
  background: #eff8f4;
  box-shadow: inset 0 0 0 1px #cde8da;
}
.current .number {
  background: #146759;
  color: white;
}
.tag,
.state {
  font-size: 12px;
  white-space: nowrap;
}
.tag {
  color: #126558;
  gap: 3px;
  font-weight: 600;
}
i {
  width: 3px;
  height: 12px;
  border-radius: 2px;
  background: #158573;
}
i:first-child,
i:last-child {
  height: 7px;
}
i:last-child {
  margin-right: 5px;
}
@media (prefers-reduced-motion: no-preference) {
  i {
    animation: pulse 1s infinite alternate;
  }
  i:nth-child(2) {
    animation-delay: -0.6s;
  }
  i:last-child {
    animation-delay: -0.3s;
  }
}
@keyframes pulse {
  from {
    transform: scaleY(0.4);
  }
  to {
    transform: scaleY(1.35);
  }
}
.foot {
  border-top: 1px dashed #ccdcd5;
  margin-top: 10px;
  padding: 16px 4px 0;
  font-size: 13px;
  color: #58716a;
  line-height: 1.6;
}
@media (max-width: 800px) {
  .ticket {
    margin: 16px 12px 0;
  }
  .cover {
    height: clamp(144px, 27vw, 200px);
  }
  .cover svg {
    object-fit: cover;
  }
  .cover::after {
    content: "";
    position: absolute;
    inset: 0;
    background: linear-gradient(
      110deg,
      #e6f3ee 4%,
      #e6f3eebf 32%,
      transparent 56%
    );
    pointer-events: none;
  }
  .title {
    z-index: 1;
    top: 19px;
    width: 53%;
    font-size: 12px;
  }
  h1 {
    font-size: 27px;
    margin: 6px 0;
  }
  h1 span {
    font-size: 17px;
  }
  .heading {
    font-size: 17px;
  }
  li {
    gap: 10px;
    padding: 13px 10px;
  }
  li:not(:last-child)::after {
    left: 27px;
  }
  .body {
    padding: 20px 12px;
  }
  .copy div {
    font-size: 12px;
  }
  .tag i {
    display: none;
  }
}
</style>
