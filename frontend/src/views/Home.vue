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
      <div class="topline">
        <h2>定制行程</h2>
        <button class="archive" @click="openLibrary">
          我的行程 · {{ trips.length }}
        </button>
      </div>
      <div class="status">{{ status }}</div>
      <form @submit.prevent="submit">
        <fieldset :disabled="busy">
          <div class="pair">
            <label
              >目的地<input
                ref="cityInput"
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
          <div class="memory">
            <span>本机偏好 · 出行、住宿和兴趣</span>
            <button
              type="button"
              :disabled="saving"
              @click="saveProfile(false)"
            >
              {{ profile ? "更新" : "记住" }}
            </button>
            <button type="button" v-if="profile" @click="applyProfile">
              套用
            </button>
            <button
              type="button"
              v-if="profile"
              :disabled="saving"
              @click="saveProfile(true)"
            >
              忘记
            </button>
          </div>
          <small class="hint" role="status">{{ notice }}</small>
          <label
            >特别安排<textarea
              v-model="form.free_text_input"
              maxlength="1000"
              placeholder="例如 带父母出行，少走台阶，想吃北京烤鸭"
            ></textarea>
          </label>
          <div class="memory">
            <button
              type="button"
              aria-describedby="preview-hint"
              @click="checkGuides"
            >
              {{ checking ? "取消检索" : "预览本地攻略 ↗" }}
            </button>
            <span id="preview-hint" role="status">{{
              checking
                ? "正在检索本地攻略…"
                : form.city
                  ? "无需密钥 · 不消耗 Token"
                  : "先填写目的地，无需选择日期"
            }}</span>
          </div>
          <details class="cities" v-if="Object.keys(guideCities).length">
            <summary>
              攻略库 · {{ Object.keys(guideCities).length }} 城 ·
              {{ Object.values(guideCities).reduce((a, b) => a + b, 0) }} 条
            </summary>
            <div>
              <button
                type="button"
                v-for="(count, city) in guideCities"
                :key="city"
                :aria-pressed="form.city === city"
                @click="form.city = String(city)"
              >
                {{ city }} · {{ count }}
              </button>
            </div>
          </details>
          <small role="status" v-if="guideMessage" class="hint">{{
            guideMessage
          }}</small>
          <GuidePanel
            v-if="matches.length"
            preview
            :plan="{ city: form.city, days: [], guides: matches }"
          />
          <button class="go">
            {{ busy ? "正在规划…" : "生成行程" }}　{{
              days > 0 ? days + " 天" : ""
            }}　→
          </button>
          <small class="hint"
            >在线行程含特别安排，自动保存在本机，可在「我的行程」删除。</small
          >
        </fieldset>
      </form>
      <p role="alert" v-if="error">{{ error }}</p>
    </section>
  </main>
  <dialog ref="library" aria-label="我的行程" @click.self="library?.close()">
    <div class="shelf">
      <div class="topline">
        <h2>我的行程</h2>
        <button @click="library?.close()">关闭</button>
      </div>
      <div class="sub">保存在这台电脑上 · 按最近更新排序</div>
      <input
        v-if="trips.length"
        placeholder="搜索目的地"
        v-model.trim="search"
      />
      <div
        role="status"
        class="sub"
        v-if="libraryError || loading || !filtered.length"
      >
        {{
          libraryError ||
          (loading
            ? "正在读取…"
            : trips.length
              ? "没有匹配的目的地"
              : "还没有行程。生成在线行程，或从离线示例保存一份试试。")
        }}
      </div>
      <article v-for="t in filtered" :key="t.id">
        <button class="entry" :disabled="loading" @click="restore(t)">
          <strong
            >{{ t.city }}　{{ t.total == null ? "" : "¥" + t.total }} ↗</strong
          >
          <span>{{ t.start }} 至 {{ t.end }}</span>
          <span>更新于 {{ new Date(t.updated).toLocaleString("zh-CN") }}</span>
        </button>
        <button class="remove" :disabled="loading" @click="remove(t)">
          删除
        </button>
      </article>
    </div>
  </dialog>
</template>
<script setup lang="ts">
import PlanningProgress from "./PlanningProgress.vue";
import {
  computed,
  reactive,
  ref,
  watch,
  defineAsyncComponent,
  onUnmounted,
} from "vue";
import { useRouter } from "vue-router";
import type { TripFormData, Trace, TripPlan, Guide } from "@/types";
const GuidePanel = defineAsyncComponent(() => import("./GuidePanel.vue"));
import { generateTripPlan } from "@/services/api";
import {
  memory,
  selectTrip,
  type Profile,
  type Entry,
} from "@/services/memory";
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
const guideCities = ref<Record<string, number>>({});
fetch("/api/status")
  .then((r) => r.json())
  .then((s) => {
    guideCities.value = s.guideCities || {};
    status.value = s.missing.length
      ? "在线规划待配置 · " + s.missing.join("、")
      : "在线配置齐全 · 提交后将调用高德及模型服务";
  })
  .catch(() => (status.value = "本地服务连接失败"));
const library = ref<HTMLDialogElement>(),
  trips = ref<Entry[]>([]),
  profile = ref<Profile | null>(null);
const loading = ref(false),
  saving = ref(false),
  notice = ref(""),
  search = ref(""),
  libraryError = ref("");
const filtered = computed(() =>
  trips.value.filter((t) => t.city.includes(search.value)),
);
const matches = ref<Guide[]>([]),
  checking = ref(false),
  guideMessage = ref("");
const query = computed(() =>
  JSON.stringify({
    city: form.city,
    preferences: form.preferences,
    note: form.free_text_input,
  }),
);
const cityInput = ref<HTMLInputElement>();
let activeLookup: AbortController | undefined;
function cancelLookup() {
  activeLookup?.abort();
  activeLookup = undefined;
  checking.value = false;
}
onUnmounted(cancelLookup);
watch(query, () => {
  cancelLookup();
  matches.value = [];
  guideMessage.value = "";
});
async function checkGuides() {
  if (checking.value) {
    cancelLookup();
    guideMessage.value = "已取消，可重新预览。";
    return;
  }
  if (!form.city.trim()) {
    cityInput.value?.focus();
    cityInput.value?.reportValidity();
    return;
  }
  const controller = new AbortController();
  activeLookup = controller;
  const timeout = window.setTimeout(() => controller.abort(), 6000);
  checking.value = true;
  guideMessage.value = "";
  matches.value = [];
  try {
    const res = await fetch("/api/trip/guides", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: query.value,
      signal: controller.signal,
    });
    if (res.status === 404 && activeLookup === controller) {
      guideMessage.value =
        "当前服务没有攻略接口，请重启 start.cmd 后重新预览。";
      return;
    }
    if (!res.ok) throw Error();
    const rows = await res.json();
    if (activeLookup !== controller) return;
    if (!Array.isArray(rows)) throw Error();
    matches.value = rows;
    if (!rows.length)
      guideMessage.value =
        "暂无匹配。可以换个关键词或展开攻略库选择城市，仍可正常规划。";
  } catch {
    if (activeLookup === controller)
      guideMessage.value = controller.signal.aborted
        ? "检索超时，请点击「预览本地攻略」重试。"
        : "暂时无法预览，请检查本机服务后重试。";
  } finally {
    window.clearTimeout(timeout);
    if (activeLookup === controller) {
      activeLookup = undefined;
      checking.value = false;
    }
  }
}
function applyProfile() {
  if (profile.value) {
    Object.assign(form, {
      ...profile.value,
      preferences: [...profile.value.preferences],
    });
    notice.value = "已套用常用偏好";
  }
}
let sequence = 0;
async function load(initial = false) {
  const current = ++sequence;
  const before = JSON.stringify(form);
  loading.value = true;
  libraryError.value = "";
  try {
    const data = await memory<{ trips: Entry[]; profile: Profile | null }>();
    if (current !== sequence) return;
    trips.value = data.trips;
    if (!saving.value) profile.value = data.profile;
    if (
      initial &&
      !saved.city &&
      !busy.value &&
      before === JSON.stringify(form)
    )
      applyProfile();
  } catch {
    libraryError.value = "读取失败，请检查本机服务并重新打开";
  } finally {
    if (current === sequence) loading.value = false;
  }
}
void load(true);
function openLibrary() {
  search.value = "";
  library.value?.showModal();
  void load();
}
async function saveProfile(clear: boolean) {
  saving.value = true;
  try {
    const { transportation, accommodation, preferences } = form;
    profile.value = clear
      ? await memory<null>("/profile", "DELETE")
      : await memory<Profile>("/profile", "PUT", {
          transportation,
          accommodation,
          preferences,
        });
    notice.value = clear
      ? "已忘记偏好，当前表单保留"
      : "已记住，新会话将自动套用";
  } catch {
    notice.value = "偏好保存失败，请重试";
  } finally {
    saving.value = false;
  }
}
async function restore(t: Entry) {
  loading.value = true;
  try {
    const data = await memory<{ plan: TripPlan; version: number }>(
      "/trips/" + t.id,
    );
    selectTrip(data.plan, t.id, data.version);
    library.value?.close();
    router.push("/result");
  } catch {
    libraryError.value = "无法打开，请刷新列表后重试";
  } finally {
    loading.value = false;
  }
}
async function remove(t: Entry) {
  if (!confirm("永久删除 " + t.city + " " + t.start + " 的本机行程？")) return;
  loading.value = true;
  try {
    await memory("/trips/" + t.id + "?version=" + t.version, "DELETE");
    if (
      JSON.parse(sessionStorage.getItem("atlasRecord") || "null")?.id === t.id
    ) {
      sessionStorage.removeItem("atlasRecord");
      sessionStorage.removeItem("tripPlan");
    }
    trips.value = trips.value.filter((row) => row.id !== t.id);
    libraryError.value = "";
  } catch {
    libraryError.value = "删除失败，记录可能已有更新，请重新打开列表";
  } finally {
    loading.value = false;
  }
}
function show(data: TripPlan) {
  selectTrip(data);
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
    res.data.originalPreferences = [
      ...request.preferences,
      request.free_text_input,
    ]
      .filter(Boolean)
      .join(" · ")
      .slice(0, 1200);
    show(res.data);
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<style scoped>
.cities {
  font-size: 13px;
  color: #215e52;
  margin: 6px 0;
}
.cities summary {
  cursor: pointer;
  width: fit-content;
}
.cities div {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 10px 0;
}
.cities button {
  border: 1px solid #c4d8d0;
  border-radius: 16px;
  background: white;
  color: #20594a;
  padding: 5px 10px;
}
.cities button[aria-pressed="true"] {
  color: white;
  background: #146759;
}
.topline,
.memory,
article {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.topline h2 {
  margin: 0;
}
.memory {
  justify-content: flex-start;
  font-size: 12px;
  color: #506860;
}
.memory span {
  margin-right: auto;
}
.memory button,
.topline button,
article button {
  background: transparent;
  color: #116554;
  border: none;
  padding: 5px 0;
  font-weight: 600;
  cursor: pointer;
}
.topline .archive {
  border-radius: 30px;
  padding: 8px 14px;
  background: #e3f2e9;
}
.hint,
.sub,
.entry span {
  color: #577169;
  letter-spacing: 0;
  font-size: 12px;
  line-height: 1.6;
}
.hint:empty {
  display: none;
}
dialog {
  border: none;
  border-radius: 20px;
  color: #164d42;
  width: min(490px, 92vw);
  padding: 0;
  max-height: 80vh;
}
dialog::backdrop {
  background: #0e302a80;
}
.shelf {
  padding: 24px;
}
.shelf input {
  margin: 14px 0;
  width: 100%;
  box-sizing: border-box;
}
.sub {
  margin: 8px 0;
}
article {
  border-top: 1px solid #deeae6;
  padding: 12px 0;
}
.entry {
  display: grid;
  gap: 4px;
  text-align: left;
  flex: 1;
  overflow-wrap: anywhere;
}
.entry:hover strong {
  text-decoration: underline;
}
.entry strong {
  font-size: 17px;
}
.remove {
  color: #a24230;
}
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
  cursor: not-allowed;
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
