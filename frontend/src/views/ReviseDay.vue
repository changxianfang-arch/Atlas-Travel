<template>
  <section ref="panel" class="revise" data-html2canvas-ignore="true">
    <div class="top">
      <strong>调整一天的行程</strong
      ><button v-if="undo" @click="restore" :disabled="busy">
        撤销上次调整
      </button>
    </div>
    <p>
      {{
        offline
          ? "离线体验 · 选择预设方案，不调用模型"
          : "只调整所选日期的景点和餐食，保留住宿、交通费和其他天的安排。"
      }}
    </p>
    <div class="controls">
      <select
        aria-label="调整日期"
        v-model.number="index"
        :disabled="busy"
        @change="clear"
      >
        <option v-for="(d, i) in plan.days" :key="d.date" :value="i">
          第 {{ i + 1 }} 天 · {{ d.date.slice(5) }}
        </option>
      </select>
      <select
        v-if="offline"
        aria-label="离线预设"
        v-model="note"
        :disabled="busy"
        @change="resetPreview"
      >
        <option>室内参观</option>
        <option>轻松散步</option>
      </select>
      <input
        v-else
        aria-label="修改要求"
        v-model="note"
        @input="typed"
        @keydown.enter.prevent="submit"
        maxlength="400"
        :disabled="busy"
        placeholder="例如 第二天不想爬山，换成室内场馆"
      />
      <button
        class="primary"
        v-if="!busy"
        :disabled="!note.trim()"
        @click="submit"
      >
        预览调整</button
      ><button v-else @click="cancel">取消生成</button>
    </div>
    <div v-if="history.length" class="history">
      当天已采用的要求<span v-for="(h, i) in history" :key="i">{{ h }}</span>
    </div>
    <p role="status" v-if="busy">
      正在重新安排第 {{ index + 1 }} 天，原行程仍可查看…
    </p>
    <p role="alert" v-if="error">{{ error }}</p>
    <div v-if="proposal" class="preview">
      <div class="compare">
        <div v-for="(d, i) in [plan.days[index], proposal.day]" :key="i">
          <b>{{ i ? "调整后" : "原安排" }}</b>
          <p>{{ d.attractions.map((a) => a.name).join(" → ") }}</p>
          <p>餐食 · {{ d.meals.map((m) => m.name).join(" / ") }}</p>
          <p>{{ d.description }}</p>
        </div>
      </div>
      <strong
        >全程估算　¥{{ plan.budget?.total }} → ¥{{
          proposal.budget.total
        }}</strong
      >
      <span
        :class="{
          over: plan.budget_limit && proposal.budget.total > plan.budget_limit,
        }"
        >　{{
          delta > 0
            ? "增加 ¥" + delta
            : delta < 0
              ? "节省 ¥" + -delta
              : "费用不变"
        }}{{
          plan.budget_limit && proposal.budget.total > plan.budget_limit
            ? " · 已超预算"
            : ""
        }}</span
      >
      <GuidePanel
        v-if="proposal.guides?.length"
        :plan="{
          ...plan,
          guides: proposal.guides,
          day_guides: {},
          days: plan.days.map((day, i) => (i === index ? proposal!.day : day)),
        }"
      />
      <p>票价、坐标及开放时间请自行核对。原行程的总体建议未重新生成。</p>
      <button class="primary" @click="accept">采用方案</button>
      <button @click="resetPreview">保留原安排</button>
    </div>
  </section>
</template>
<script setup lang="ts">
import { ref, computed, onUnmounted } from "vue";
import type { TripPlan, DayPlan, Budget, Usage } from "@/types";
import GuidePanel from "./GuidePanel.vue";
const props = defineProps<{ plan: TripPlan }>();
const emit = defineEmits<{
  (e: "usage", data: Usage): void;
  (e: "change", plan: TripPlan): void;
}>();
const offline = props.plan.overall_suggestions.startsWith("离线示例");
const index = ref(0),
  note = ref(offline ? "室内参观" : ""),
  busy = ref(false),
  error = ref("");
const proposal = ref<{
  day: DayPlan;
  budget: Budget;
  guides?: TripPlan["guides"];
}>();
const undo = ref<TripPlan>();
const history = computed(() => props.plan.changes?.[index.value] || []);
const delta = computed(
  () => (proposal.value?.budget.total || 0) - (props.plan.budget?.total || 0),
);
let active: AbortController | undefined;
function resetPreview() {
  proposal.value = undefined;
  error.value = "";
}
const panel = ref<HTMLElement>();
function suggest(i: number, text: string) {
  if (busy.value || proposal.value || note.value.trim()) return false;
  index.value = i;
  resetPreview();
  note.value = text;
  panel.value?.scrollIntoView({ behavior: "smooth", block: "center" });
  panel.value?.querySelector("input")?.focus({ preventScroll: true });
  return true;
}
defineExpose({ suggest });
function clear() {
  resetPreview();
  note.value = offline ? "室内参观" : "";
}
function typed() {
  resetPreview();
  const match = note.value.match(
    /第\s*([0-9一二三四五六七八九十两]+)\s*[天日]/,
  );
  if (!match) return;
  const n = match[1].replace("两", "二");
  const digits = "零一二三四五六七八九";
  const [a, b] = n.split("十");
  const day =
    Number(n) ||
    (n.includes("十")
      ? (a ? digits.indexOf(a) : 1) * 10 + (b ? digits.indexOf(b) : 0)
      : digits.indexOf(n));
  if (day >= 1 && day <= props.plan.days.length) index.value = day - 1;
}
function cancel() {
  active?.abort();
  active = undefined;
  busy.value = false;
}
onUnmounted(cancel);
async function submit() {
  if (busy.value || !note.value.trim()) return;
  resetPreview();
  busy.value = true;
  const controller = new AbortController();
  active = controller;
  try {
    const res = await fetch("/api/trip/revise", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        plan: { ...props.plan, usage: undefined, revisionUsage: undefined },
        index: index.value,
        instruction: note.value.trim(),
        previous: history.value,
        original: props.plan.originalPreferences || "",
      }),
    });
    const result = await res.json();
    if (active !== controller) return;
    if (!res.ok) {
      error.value =
        typeof result.detail === "string"
          ? result.detail
          : "请核对修改要求和日期";
      return;
    }
    if (
      result.day?.date !== props.plan.days[index.value].date ||
      !result.budget
    )
      throw Error();
    if (result.usage) emit("usage", result.usage);
    proposal.value = result;
  } catch {
    if (active === controller)
      error.value = "没有收到完整方案，原行程已保留。请检查服务后重试。";
  } finally {
    if (active === controller) {
      active = undefined;
      busy.value = false;
    }
  }
}
function accept() {
  if (!proposal.value) return;
  const next: TripPlan = JSON.parse(JSON.stringify(props.plan));
  next.days[index.value] = proposal.value.day;
  next.budget = proposal.value.budget;
  next.day_guides = {
    ...next.day_guides,
    [index.value]: proposal.value.guides || [],
  };
  next.changes = {
    ...next.changes,
    [index.value]: [...history.value, note.value.trim()].slice(-6),
  };
  undo.value = props.plan;
  emit("change", next);
  clear();
}
function restore() {
  if (undo.value) {
    emit("change", undo.value);
    undo.value = undefined;
    clear();
  }
}
</script>
<style scoped>
.revise {
  border: 1px solid #cee4d9;
  background: #fff;
  border-radius: 16px;
  padding: 20px;
  margin: 0 0 20px;
  color: #134f46;
  font-size: 14px;
}
.top,
.controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
strong {
  font-size: 17px;
}
p {
  margin: 8px 0 14px;
  color: #506d66;
  line-height: 1.65;
}
select,
input,
button {
  font: inherit;
  color: inherit;
  border: 1px solid #c8dcd4;
  background: white;
  padding: 10px 12px;
  border-radius: 9px;
  min-width: 0;
}
input,
.controls select + select {
  flex: 1;
}
button {
  cursor: pointer;
}
button:disabled {
  opacity: 0.6;
  cursor: default;
}
.primary {
  color: white;
  background: #146759;
  border-color: #146759;
}
.history {
  margin-top: 12px;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.history span {
  display: inline-block;
  padding: 4px 8px;
  background: #eef6f2;
  border-radius: 6px;
  margin: 4px;
  max-width: 100%;
}
.preview {
  border-top: 1px solid #dde8e3;
  padding-top: 16px;
  margin-top: 16px;
}
.compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-bottom: 14px;
}
.compare div {
  background: #f6f6f1;
  padding: 14px;
  border-radius: 12px;
  overflow-wrap: anywhere;
}
.compare div + div {
  background: #e9f6f0;
}
.compare p {
  margin: 4px 0;
}
.over,
p[role="alert"] {
  color: #b34c28;
}
@media (max-width: 760px) {
  .compare {
    grid-template-columns: 1fr;
  }
  .controls > * {
    width: 100%;
    flex: auto;
  }
}
</style>
