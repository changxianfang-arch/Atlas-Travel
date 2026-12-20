<template>
  <div class="nearby" ref="box">
    <div class="caption">
      {{ anchor.name }}附近 ·
      {{ kind === "hotel" ? "酒店" : keyword || "餐馆" }}候选 · 高德地图
    </div>
    <div v-if="note">
      {{ note }} <button v-if="!loading" @click="lookup">重试</button>
    </div>
    <a
      v-for="row in rows"
      :key="row.location + row.name"
      :href="
        'https://uri.amap.com/marker?position=' +
        row.location +
        '&name=' +
        encodeURIComponent(row.name)
      "
      target="_blank"
      rel="noopener noreferrer"
    >
      <b>{{ row.name }} ↗</b>
      <span v-if="row.distance != null"> · 直线约 {{ row.distance }} 米</span>
      <span v-if="row.rating"> · {{ row.rating }} 分</span>
      <div>{{ row.address }}</div>
    </a>
    <small v-if="rows.length"
      >{{
        kind === "hotel" ? "房价与空房" : "菜品与营业时间"
      }}请到店铺页确认</small
    >
  </div>
</template>
<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from "vue";
import { browserPlaces } from "./mapSearch";
import type { Attraction } from "@/types";
const props = defineProps<{
  anchor: Attraction;
  kind: string;
  hint?: string;
}>();
type Place = {
  name: string;
  address: string;
  location: string;
  distance: number | null;
  rating: string | null;
};
const box = ref<HTMLElement>();
const rows = ref<Place[]>([]);
const note = ref("等待查询附近地点…");
const keyword = ref("");
const loading = ref(true);
let observer: IntersectionObserver,
  visible = false,
  controller: AbortController | undefined;
async function lookup() {
  controller?.abort();
  const current = (controller = new AbortController());
  rows.value = [];
  keyword.value = "";
  loading.value = true;
  note.value = "正在查询…";
  const { longitude, latitude } = props.anchor.location;
  const hint =
    props.hint?.match(
      /鲁菜|把子肉|川菜|粤菜|火锅|湘菜|烤鸭|本帮菜|海鲜|素食|面馆|烧烤|小吃/,
    )?.[0] || "";
  try {
    const res = await fetch(
      "/api/poi/nearby?" +
        new URLSearchParams({
          lng: String(longitude),
          lat: String(latitude),
          kind: props.kind,
          keyword: hint,
        }),
      { signal: current.signal },
    );
    if (!res.ok) throw Error();
    const data = await res.json();
    if (!current.signal.aborted && data.message?.includes("10009")) {
      const alternate = await browserPlaces(
        { longitude, latitude },
        props.kind,
        hint,
      );
      if (alternate.data.length)
        Object.assign(data, alternate, {
          message: "已用网页地图查店 · 后端高德 Key 平台不匹配（10009）",
        });
    }
    if (current.signal.aborted) return;
    rows.value = data.data;
    keyword.value = data.keyword;
    note.value = data.message;
  } catch {
    if (!current.signal.aborted)
      note.value = "附近地点查询失败，请检查服务是否已重启";
  } finally {
    if (!current.signal.aborted) loading.value = false;
  }
}
watch(
  () =>
    [
      props.anchor.location.longitude,
      props.anchor.location.latitude,
      props.kind,
      props.hint,
    ].join("|"),
  () => {
    if (visible) void lookup();
  },
);
onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        visible = true;
        observer.disconnect();
        void lookup();
      }
    },
    { rootMargin: "160px" },
  );
  observer.observe(box.value!);
});
onUnmounted(() => {
  observer?.disconnect();
  controller?.abort();
});
</script>
<style scoped>
.nearby {
  margin-top: 10px;
  font-size: 13px;
  line-height: 1.6;
  color: #52625d;
}
.caption {
  font-weight: 600;
  color: #31534b;
}
.nearby a {
  display: block;
  padding: 8px 12px;
  background: #f4f9f6;
  border-radius: 8px;
  margin: 6px 0;
  color: #425754;
  overflow-wrap: anywhere;
}
.nearby b,
.nearby button {
  color: #116758;
  font-size: 14px;
}
.nearby a:hover {
  background: #e5f2ed;
}
.nearby button {
  border: 0;
  text-decoration: underline;
  background: none;
  cursor: pointer;
}
</style>
