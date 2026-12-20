<template>
  <PlanningProgress
    v-if="busy"
    :city="form.city"
    :days="days"
    :start="form.start_date"
    :end="form.end_date"
    :events="events"
  />
  <main v-else>
    <section class="intro">
      <small>ATLAS　 /　 TRIP PLANNER</small>
      <h1>下一站，<br />想去哪里<span>？</span></h1>
      <p>
        把想去的地方和预算告诉我们。<br />从第一站到最后一晚，按天安排行程。
      </p>
      <svg viewBox="0 0 360 136" aria-hidden="true">
        <g fill="none" stroke="#629b88" stroke-width="1">
          <path
            v-for="n in 9"
            :key="n"
            :transform="'translate(0 ' + n * 6 + ')'"
            d="M-20 62 Q60 -18 120 38 T245 27 T380 28"
          />
        </g>
        <path
          fill="none"
          stroke="#ffcf83"
          stroke-width="2"
          stroke-dasharray="5 5"
          d="M18 95 Q68 -20 158 76 T330 27"
        />
        <g fill="#ffcf83">
          <circle cx="18" cy="95" r="6" />
          <circle cx="158" cy="76" r="5" />
          <circle cx="330" cy="27" r="7" />
        </g>
      </svg>
      <button class="demo" :disabled="busy" @click="demo">
        <small>无需密钥　 /　 离线示例</small>
        <strong>北京 · 中轴线与湖畔　 ↗</strong>
        <span>2 天 1 晚　 ·　 4 处景点　 ·　 ¥682</span>
      </button>
    </section>
    <section class="panel">
      <h2>定制行程</h2>
      <div class="status">{{ status }}</div>
      <form @submit.prevent="submit">
        <fieldset :disabled="busy">
          <div class="pair">
            <label
              >目的地<input
                required
                maxlength="60"
                v-model.trim="form.city"
                placeholder="例如 北京"
            /></label>
            <label
              >总预算（元）<input
                type="number"
                min="1"
                v-model.number="limit"
                placeholder="可不填"
            /></label>
            <label
              >出发日期<input required type="date" v-model="form.start_date"
            /></label>
            <label
              >返程日期<input
                required
                type="date"
                :min="form.start_date"
                v-model="form.end_date"
            /></label>
            <label
              >出行方式<select v-model="form.transportation">
                <option
                  v-for="x in ['公共交通', '自驾', '步行', '混合']"
                  :key="x"
                >
                  {{ x }}
                </option>
              </select></label
            >
            <label
              >住宿<select v-model="form.accommodation">
                <option
                  v-for="x in ['经济型酒店', '舒适型酒店', '豪华酒店']"
                  :key="x"
                >
                  {{ x }}
                </option>
              </select></label
            >
          </div>
          <label>旅行偏好 · 可多选</label>
          <div class="chips">
            <label v-for="x in interests" :key="x"
              ><input type="checkbox" :value="x" v-model="form.preferences" />{{
                x
              }}</label
            >
          </div>
          <label
            >特别安排<textarea
              v-model="form.free_text_input"
              maxlength="1000"
              placeholder="例如 带父母出行，少走台阶，想吃北京烤鸭"
            ></textarea>
          </label>
          <button class="go">
            {{ busy ? "正在规划…" : "生成行程" }}　{{
              days > 0 ? days + " 天" : ""
            }}　→
          </button>
        </fieldset>
      </form>
      <p role="alert" v-if="error">{{ error }}</p>
    </section>
  </main>
</template>
<script setup lang="ts">
import PlanningProgress from "./PlanningProgress.vue";
import { computed, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import type { TripFormData, Trace, TripPlan } from "@/types";
import { generateTripPlan } from "@/services/api";
const router = useRouter();
const interests = ["历史文化", "自然风光", "美食", "购物", "艺术", "休闲"];
const busy = ref(false),
  error = ref(""),
  status = ref("正在读取本地配置…");
const events = ref<Trace[]>([]);
const saved = JSON.parse(sessionStorage.getItem("lastRequest") || "{}");
const limit = ref<number | string>(saved.budget_limit ?? "");
const form = reactive<TripFormData>({
  city: "",
  start_date: "",
  end_date: "",
  travel_days: 1,
  accommodation: "经济型酒店",
  transportation: "公共交通",
  preferences: [],
  free_text_input: "",
  ...saved,
});
const days = computed(
  () =>
    1 + (Date.parse(form.end_date) - Date.parse(form.start_date)) / 86400000,
);
fetch("/api/status")
  .then((r) => r.json())
  .then((s) => {
    status.value = s.missing.length
      ? "在线规划待配置 · " + s.missing.join("、")
      : "在线配置齐全 · 提交后将调用高德及模型服务";
  })
  .catch(() => (status.value = "本地服务连接失败"));
function show(data: TripPlan) {
  sessionStorage.setItem("tripPlan", JSON.stringify(data));
  router.push("/result");
}
async function demo() {
  try {
    const r = await fetch("/api/demo");
    if (!r.ok) throw Error();
    show(await r.json());
  } catch {
    error.value = "示例加载失败，请检查本地服务";
  }
}
async function submit() {
  if (busy.value) return;
  if (!form.city || !(days.value >= 1 && days.value <= 30)) {
    error.value = "请填写城市，选择 1 至 30 天的行程";
    return;
  }
  error.value = "";
  events.value = [];
  busy.value = true;
  try {
    const request = {
      ...form,
      travel_days: days.value,
      budget_limit: limit.value ? Number(limit.value) : null,
    };
    sessionStorage.setItem("lastRequest", JSON.stringify(request));
    const res = await generateTripPlan(request, (e) => events.value.push(e));
    if (!res.data) throw Error(res.message);
    show(res.data);
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<style scoped>
main {
  max-width: 1120px;
  margin: 4vh auto 0;
  display: grid;
  grid-template-columns: 40% 60%;
  padding: 0 22px;
}
section {
  padding: clamp(22px, 3.1vw, 48px);
}
.intro {
  background: #124f46;
  color: #fff;
  border-radius: 24px 0 0 24px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
small {
  letter-spacing: 2px;
  font-size: 11px;
  color: #c7e2d9;
}
h1 {
  font-size: clamp(42px, 4vw, 60px);
  line-height: 1.22;
  margin: 32px 0 0;
  letter-spacing: 1px;
}
h1 span {
  color: #ffcf83;
}
p {
  font-size: 15px;
  line-height: 2;
  color: #d4ece4;
}
.demo {
  background: #ffffff0b;
  border: 1px solid #ffffff52;
  border-radius: 14px;
  padding: 21px;
  color: white;
  text-align: left;
  display: grid;
  gap: 10px;
}
.demo strong {
  font-size: 18px;
}
.demo span {
  font-size: 12px;
  color: #ffe1ad;
}
.demo:hover {
  background: #ffffff1c;
}
.panel {
  background: white;
  border-radius: 0 24px 24px 0;
}
h2 {
  margin: 0 0 5px;
  font-size: 25px;
}
.status {
  color: #57736b;
  font-size: 13px;
  margin-bottom: 24px;
  overflow-wrap: anywhere;
}
fieldset {
  border: none;
  margin: 0;
  padding: 0;
  min-width: 0;
}
.pair {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 20px;
}
label {
  font-size: 14px;
  font-weight: 600;
  min-width: 0;
}
input,
textarea,
select {
  display: block;
  width: 100%;
  padding: 11px;
  background: #fafbf9;
  border: 1px solid #cfdbd6;
  border-radius: 8px;
  margin-top: 7px;
  height: 44px;
  color: #22483e;
  font: inherit;
  font-weight: 400;
  outline-color: #188373;
}
textarea {
  height: 72px;
  resize: vertical;
}
.chips {
  display: flex;
  gap: 7px;
  flex-wrap: wrap;
  margin: 9px 0 20px;
}
.chips label {
  border: 1px solid #ceddd7;
  border-radius: 22px;
  padding: 7px 12px;
  cursor: pointer;
  font-weight: 400;
}
.chips input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}
.chips label:has(:checked) {
  background: #def3eb;
  border-color: #146759;
}
.chips label:focus-within {
  outline: 2px solid #146759;
}
button {
  cursor: pointer;
}
button:disabled {
  opacity: 0.6;
  cursor: wait;
}
.go {
  margin-top: 22px;
  background: #146759;
  color: #fff;
  font-size: 16px;
  border: 0;
  width: 100%;
  height: 50px;
  border-radius: 10px;
}
.go:hover {
  background: #0e4b42;
}
[role="alert"] {
  color: #a63b22;
}
@media (max-width: 760px) {
  main {
    display: block;
    margin-top: 14px;
    padding: 0 12px;
  }
  .intro {
    border-radius: 16px 16px 0 0;
  }
  .panel {
    border-radius: 0 0 16px 16px;
  }
  h1,
  svg,
  p:not([role]) {
    display: none;
  }
  .demo {
    margin-top: 12px;
    padding: 14px;
  }
  .pair {
    gap: 12px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  input,
  select {
    padding: 6px;
    font-size: 13px;
  }
}
</style>
