<template>
  <section id="weather" class="forecast">
    <header>
      <div>
        <h2>{{ plan.city }} · 天气预报</h2>
        <small
          >按目的地城市查询 · 已覆盖
          {{ rows.filter((r) => r.w && !r.stale).length }} /
          {{ rows.length }} 天</small
        >
      </div>
      <button
        v-if="!offline"
        :disabled="busy || editing"
        @click="refresh"
        data-html2canvas-ignore="true"
      >
        {{ busy ? "查询中…" : "↻ 刷新天气" }}
      </button>
    </header>
    <div class="meta" role="status">
      {{
        offline
          ? "离线示例不查询天气"
          : error || meta?.issues.join(" · ") || "仅更新天气，不重新生成行程"
      }}
      <span v-if="meta?.checked_at">
        · 上次查询
        {{ meta.checked_at.slice(5, 16).replace("T", " ") }}（北京时间）</span
      >
    </div>
    <div class="grid">
      <article
        class="weather-card"
        v-for="(row, i) in rows"
        :key="row.date"
        :class="{ wet: row.w && rain(row.w), empty: !row.w }"
      >
        <div class="line">
          <b>第 {{ i + 1 }} 天 · {{ row.date.slice(5) }}</b>
          <small v-if="row.w"
            ><a
              v-if="row.w.source === 'open-meteo'"
              href="https://open-meteo.com/"
              rel="noopener"
              target="_blank"
              >Open-Meteo ↗</a
            ><span v-else>高德天气</span></small
          >
        </div>
        <template v-if="row.w">
          <div class="condition">
            <span aria-hidden="true">{{ icon(row.w) }}</span
            >{{ row.w.condition || row.w.day_weather }}
          </div>
          <div v-if="row.w.source === 'open-meteo'">
            <div class="line">
              <span>最高 {{ row.w.high }}°C</span
              ><span>最低 {{ row.w.low }}°C</span>
            </div>
            <small>全天预报 · 取当日最显著天气</small>
          </div>
          <div v-else>
            <div class="line">
              <span>白天 {{ row.w.day_temp }}°C</span
              ><span
                >夜间 {{ row.w.night_weather }} {{ row.w.night_temp }}°C</span
              >
            </div>
            <small v-if="row.w.wind_direction"
              >{{ row.w.wind_direction }}风 {{ row.w.wind_power }} 级</small
            >
          </div>
          <div v-if="row.stale" class="notice">上次预报 · 本次未能更新</div>
          <div v-else-if="row.change" class="notice">{{ row.change }}</div>
          <button
            v-if="
              !row.stale && !editing && !offline && (row.change || rain(row.w))
            "
            class="adjust"
            @click="$emit('adjust', i, suggestion(row.w))"
            data-html2canvas-ignore="true"
          >
            调整第 {{ i + 1 }} 天 →
          </button>
        </template>
        <template v-else
          ><div class="condition">{{ busy ? "查询中…" : "暂无预报" }}</div>
          <small>{{
            offline
              ? "未联网"
              : meta?.outside.includes(row.date)
                ? "不在未来 16 天预报范围内"
                : "暂未取得这一天的数据"
          }}</small></template
        >
      </article>
    </div>
    <div v-if="rows.some((r) => r.w?.source === 'open-meteo')" class="credit">
      补充预报由
      <a href="https://open-meteo.com/" target="_blank" rel="noopener"
        >Open-Meteo</a
      >
      提供 ·
      <a
        href="https://creativecommons.org/licenses/by/4.0/"
        target="_blank"
        rel="noopener"
        >CC BY 4.0</a
      >
      · 天气代码已转为中文，气温取整。
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from "vue";
import type { TripPlan, WeatherInfo, WeatherMeta } from "@/types";
const props = defineProps<{ plan: TripPlan; editing: boolean }>();
const emit = defineEmits<{
  (e: "adjust", index: number, note: string): void;
  (e: "update", weather: WeatherInfo[], meta: WeatherMeta): void;
}>();
const busy = ref(false),
  error = ref("");
const offline = props.plan.overall_suggestions.startsWith("离线示例");
const meta = computed(() => props.plan.weather_meta);
const rows = computed(() =>
  props.plan.days.map((d) => ({
    date: d.date,
    w: props.plan.weather_info.find((w) => w.date === d.date),
    stale: meta.value?.stale?.includes(d.date),
    change: meta.value?.changes?.[d.date],
  })),
);
function summary(w: WeatherInfo) {
  return w.condition || [w.day_weather, w.night_weather].join(" ");
}
function rain(w: WeatherInfo) {
  return /雨|雪|雷|冰雹/.test(summary(w));
}
function icon(w: WeatherInfo) {
  const t = w.condition || w.day_weather;
  return /雪/.test(t)
    ? "🌨️"
    : /雷/.test(t)
      ? "⛈️"
      : /雨/.test(t)
        ? "🌧️"
        : /雾/.test(t)
          ? "🌫️"
          : /晴/.test(t)
            ? "☀️"
            : "☁️";
}
function compare(old: WeatherInfo, w: WeatherInfo) {
  if (rain(w) !== rain(old))
    return rain(w)
      ? "预报新增雨雪或雷暴，建议考虑室内活动"
      : "新预报已无雨雪或雷暴，可重新考虑户外安排";
  if (
    /大雨|暴雨|雷|大雪|冻雨|冰雹/.test(summary(w)) &&
    !/大雨|暴雨|雷|大雪|冻雨|冰雹/.test(summary(old))
  )
    return "降水或雷暴风险增加，建议检查户外安排";
  if ((old.source || "amap") === w.source) {
    const a = old.high ?? old.day_temp,
      b = w.high ?? w.day_temp;
    if (a != null && b != null && Math.abs(b - a) >= 5)
      return (
        (w.source === "amap" ? "白天气温" : "最高气温") +
        "预报" +
        (b > a ? "上调" : "下调") +
        Math.abs(b - a) +
        "°C"
      );
  }
  return "";
}
function suggestion(w: WeatherInfo) {
  return rain(w)
    ? "根据最新天气预报，尽量换成室内景点，减少露天步行，三餐不变。"
    : "根据更新后的天气安排合适的景点，保留原来的三餐。";
}
let controller: AbortController | undefined;
async function refresh() {
  if (busy.value || offline || props.editing) return;
  busy.value = true;
  error.value = "";
  controller = new AbortController();
  const timeout = window.setTimeout(() => controller?.abort(), 35000);
  try {
    const res = await fetch("/api/trip/weather", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        city: props.plan.city,
        start_date: props.plan.start_date,
        travel_days: props.plan.days.length,
      }),
      signal: controller.signal,
    });
    if (!res.ok) throw Error();
    const { weather_info, ...info } = await res.json();
    if (!Array.isArray(weather_info) || !Array.isArray(info.outside))
      throw Error();
    const merged: WeatherInfo[] = [];
    info.changes = {};
    info.stale = [];
    for (const row of rows.value) {
      const w = weather_info.find((v: WeatherInfo) => v.date === row.date);
      if (w) {
        merged.push(w);
        if (row.w) info.changes[row.date] = compare(row.w, w);
      } else if (row.w && !info.outside.includes(row.date)) {
        merged.push(row.w);
        info.stale.push(row.date);
      }
    }
    emit("update", merged, info);
  } catch {
    error.value = "天气更新失败，未覆盖原数据。请检查服务后重试。";
  } finally {
    clearTimeout(timeout);
    busy.value = false;
  }
}
onMounted(() => {
  if (
    !meta.value &&
    !offline &&
    props.plan.weather_info.length < props.plan.days.length
  )
    void refresh();
});
onUnmounted(() => controller?.abort());
</script>
<style scoped>
.forecast {
  margin-top: 20px;
  background: white;
  border-radius: 16px;
  overflow: hidden;
  color: #164c44;
  border: 1px solid #d3e3da;
  scroll-margin-top: 16px;
}
header,
.line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
}
header {
  padding: 20px 22px 8px;
}
h2 {
  font-size: 19px;
  margin: 0 0 5px;
}
small,
.meta,
.credit {
  color: #506d68;
  font-size: 12px;
}
.meta,
.credit {
  padding: 0 22px 14px;
  line-height: 1.7;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(235px, 100%), 1fr));
  gap: 12px;
  padding: 0 20px 20px;
}
article {
  background: #eff7ed;
  border: 1px solid #d9eada;
  border-radius: 14px;
  padding: 16px;
  line-height: 1.75;
  font-size: 14px;
}
.wet {
  background: #edf6fa;
  border-color: #d4e7ee;
  color: #225771;
}
.empty {
  background: #f7f7f4;
  border: 1px dashed #cbd6d2;
}
.condition {
  font-size: 21px;
  font-weight: 600;
  margin: 12px 0;
}
.condition span {
  margin-right: 10px;
}
button {
  color: white;
  background: #146759;
  border-radius: 9px;
  padding: 9px 13px;
  border: 0;
  cursor: pointer;
  font: inherit;
}
button:disabled {
  opacity: 0.6;
  cursor: default;
}
.adjust {
  background: none;
  padding: 7px 0 0;
  color: #146759;
  font-weight: 600;
}
.notice {
  color: #8d451c;
  font-size: 13px;
  margin-top: 8px;
}
a {
  color: #146759;
  text-decoration: underline;
}
</style>
