<template>
  <div class="result-container">
    <!-- 页面头部 -->
    <div class="page-header">
      <AButton class="back-button" size="large" @click="goBack">
        ← 返回首页
      </AButton>
      <ASpace size="middle" wrap>
        <template v-if="tripPlan && !editMode">
          <span
            role="status"
            :style="{
              color:
                archiveState === 'failed' || archiveState === 'conflict'
                  ? '#994113'
                  : '#176455',
            }"
            >{{ archiveText[archiveState] }}</span
          >
          <AButton
            v-if="!['saved', 'pending'].includes(archiveState)"
            @click="persist(tripPlan, true)"
            >{{
              archiveState === "conflict" ? "另存一份" : "保存到本机"
            }}</AButton
          >
        </template>
        <AButton v-if="!editMode" @click="toggleEditMode" type="default">
          ✏️ 编辑行程
        </AButton>
        <AButton v-else @click="saveChanges" type="primary">
          💾 保存修改
        </AButton>
        <AButton v-if="editMode" @click="cancelEdit" type="default">
          ❌ 取消编辑
        </AButton>

        <!-- 导出按钮 -->
        <ADropdown v-if="!editMode">
          <template #overlay>
            <AMenu>
              <AMenuItem key="image" @click="exportAsImage">
                📷 导出为图片
              </AMenuItem>
              <AMenuItem key="pdf" @click="exportAsPDF">
                📄 导出为PDF
              </AMenuItem>
            </AMenu>
          </template>
          <AButton type="default"> 📥 导出行程 <DownOutlined /> </AButton>
        </ADropdown>
      </ASpace>
    </div>

    <div v-if="tripPlan" class="content-wrapper">
      <!-- 侧边导航 -->
      <div class="side-nav">
        <AAffix :offset-top="80">
          <AMenu
            mode="inline"
            :selected-keys="[activeSection]"
            @click="scrollToSection"
          >
            <AMenuItem key="overview">
              <span>📋 行程概览</span>
            </AMenuItem>
            <AMenuItem key="budget" v-if="tripPlan.budget">
              <span>💰 预算明细</span>
            </AMenuItem>
            <AMenuItem key="map">
              <span>📍 景点地图</span>
            </AMenuItem>
            <ASubMenu key="days" title="📅 每日行程">
              <AMenuItem
                v-for="(day, index) in tripPlan.days"
                :key="`day-${index}`"
              >
                第{{ day.day_index + 1 }}天
              </AMenuItem>
            </ASubMenu>
            <AMenuItem key="weather">
              <span>🌤️ 天气信息</span>
            </AMenuItem>
          </AMenu>
        </AAffix>
      </div>

      <!-- 主内容区 -->
      <div class="main-content">
        <div class="report">
          <b
            >{{ tripPlan.city }}　/　{{ tripPlan.days.length }} 天
            {{ tripPlan.days.length - 1 }} 晚</b
          >
          <span
            v-if="tripPlan.budget_limit && tripPlan.budget"
            :class="{ over: tripPlan.budget.total > tripPlan.budget_limit }"
          >
            预算 ¥{{ tripPlan.budget_limit }} ·
            {{
              tripPlan.budget.total > tripPlan.budget_limit ? "超出" : "剩余"
            }}
            ¥{{ Math.abs(tripPlan.budget_limit - tripPlan.budget.total) }}</span
          >
          <p>
            {{
              tripPlan.overall_suggestions.startsWith("离线示例")
                ? "离线样例 · 未调用外部服务"
                : "行程和价格为估算，请核对开放时间、坐标与实时房价"
            }}
            · 地图连线仅示意游览顺序
          </p>
          <details v-if="tripPlan.trace?.length">
            <summary>
              查看规划过程　{{
                (tripPlan.trace[tripPlan.trace.length - 1].ms / 1000).toFixed(1)
              }}
              秒 ·
              {{ tripPlan.trace.filter((t) => t.state === "partial").length }}
              条数据提示
            </summary>
            <div
              v-for="(t, i) in tripPlan.trace"
              :key="i"
              :class="{ over: t.state === 'partial' }"
            >
              {{ (t.ms / 1000).toFixed(1) }}s　{{ t.label }} · {{ t.detail }}
            </div>
          </details>
        </div>
        <TokenPanel
          v-if="tripPlan.usage || tripPlan.revisionUsage?.length"
          :base="tripPlan.usage"
          :changes="tripPlan.revisionUsage || []"
        />
        <GuidePanel :plan="tripPlan" />
        <ReviseDay
          ref="revisionPanel"
          @usage="recordUsage"
          v-if="!editMode && tripPlan.budget"
          :plan="tripPlan"
          @change="applyRevision"
        />
        <!-- 顶部信息区:左侧概览+预算,右侧地图 -->
        <div class="top-info-section">
          <!-- 左侧:行程概览和预算明细 -->
          <div class="left-info">
            <!-- 行程概览 -->
            <ACard
              id="overview"
              :title="`${tripPlan.city}旅行计划`"
              :bordered="false"
              class="overview-card"
            >
              <div class="overview-content">
                <div class="info-item">
                  <span class="info-label">📅 日期:</span>
                  <span class="info-value"
                    >{{ tripPlan.start_date }} 至 {{ tripPlan.end_date }}</span
                  >
                </div>
                <div class="info-item">
                  <span class="info-label">💡 建议:</span>
                  <span class="info-value">{{
                    tripPlan.overall_suggestions
                  }}</span>
                </div>
              </div>
            </ACard>

            <!-- 预算明细 -->
            <ACard
              id="budget"
              v-if="tripPlan.budget"
              title="💰 预算明细"
              :bordered="false"
              class="budget-card"
            >
              <div class="budget-grid">
                <div class="budget-item">
                  <div class="budget-label">景点门票</div>
                  <div class="budget-value">
                    ¥{{ tripPlan.budget.total_attractions }}
                  </div>
                </div>
                <div class="budget-item">
                  <div class="budget-label">酒店住宿</div>
                  <div class="budget-value">
                    ¥{{ tripPlan.budget.total_hotels }}
                  </div>
                </div>
                <div class="budget-item">
                  <div class="budget-label">餐饮费用</div>
                  <div class="budget-value">
                    ¥{{ tripPlan.budget.total_meals }}
                  </div>
                </div>
                <div class="budget-item">
                  <div class="budget-label">交通费用</div>
                  <div class="budget-value">
                    ¥{{ tripPlan.budget.total_transportation }}
                  </div>
                </div>
              </div>
              <div class="budget-total">
                <span class="total-label">预估总费用</span>
                <span class="total-value">¥{{ tripPlan.budget.total }}</span>
              </div>
            </ACard>
          </div>

          <!-- 右侧:地图 -->
          <div class="right-map">
            <ACard
              id="map"
              title="📍 景点地图"
              :bordered="false"
              class="map-card"
            >
              <div id="amap-container" style="width: 100%; height: 100%"></div>
            </ACard>
          </div>
        </div>

        <!-- 每日行程:可折叠 -->
        <ACard title="📅 每日行程" :bordered="false" class="days-card">
          <ACollapse v-model:activeKey="activeDays">
            <ACollapsePanel
              v-for="(day, index) in tripPlan.days"
              :key="index"
              :id="`day-${index}`"
            >
              <template #header>
                <div class="day-header">
                  <span class="day-title">第{{ day.day_index + 1 }}天</span>
                  <span class="day-date">{{ day.date }}</span>
                </div>
              </template>

              <!-- 行程基本信息 -->
              <div class="day-info">
                <div class="info-row">
                  <span class="label">📝 行程描述:</span>
                  <span class="value">{{ day.description }}</span>
                </div>
                <div class="info-row">
                  <span class="label">🚗 交通方式:</span>
                  <span class="value">{{ day.transportation }}</span>
                </div>
                <div class="info-row">
                  <span class="label">🏨 住宿:</span>
                  <span class="value">{{ day.accommodation }}</span>
                </div>
              </div>

              <div
                v-if="
                  editMode &&
                  day.attractions.length >= 3 &&
                  day.attractions.length <= 8
                "
              >
                <AButton @click="shorten(day.day_index)"
                  >缩短直线距离 · 固定第一站</AButton
                >
                <p>只优化游览顺序，出发前请另行核实路况、预约与开放时间。</p>
              </div>
              <!-- 景点安排 -->
              <ADivider orientation="left">🎯 景点安排</ADivider>
              <AList
                :data-source="day.attractions"
                :grid="{
                  gutter: 16,
                  xs: 1,
                  sm: 1,
                  md: 2,
                  lg: 2,
                  xl: 2,
                  xxl: 2,
                }"
              >
                <template #renderItem="{ item, index }">
                  <AListItem>
                    <ACard
                      :title="item.name"
                      size="small"
                      class="attraction-card"
                    >
                      <!-- 编辑模式下的操作按钮 -->
                      <template #extra v-if="editMode">
                        <ASpace>
                          <AButton
                            size="small"
                            @click="moveAttraction(day.day_index, index, 'up')"
                            :disabled="index === 0"
                          >
                            ↑
                          </AButton>
                          <AButton
                            size="small"
                            @click="
                              moveAttraction(day.day_index, index, 'down')
                            "
                            :disabled="index === day.attractions.length - 1"
                          >
                            ↓
                          </AButton>
                          <AButton
                            size="small"
                            danger
                            @click="deleteAttraction(day.day_index, index)"
                          >
                            🗑️
                          </AButton>
                        </ASpace>
                      </template>

                      <!-- 景点图片 -->
                      <div class="attraction-image-wrapper">
                        <img
                          v-if="attractionPhotos[item.name]"
                          :src="attractionPhotos[item.name].url"
                          :alt="item.name"
                          class="attraction-image"
                          @error="handleImageError(item.name)"
                        />
                        <div v-else class="illustration" aria-label="旅行插画">
                          <TravelScene
                            preserveAspectRatio="xMaxYMid slice"
                          /><span>旅行插画</span>
                        </div>
                        <div class="attraction-badge">
                          <span class="badge-number">{{ index + 1 }}</span>
                        </div>
                        <div v-if="item.ticket_price" class="price-tag">
                          ¥{{ item.ticket_price }}
                        </div>
                      </div>

                      <small v-if="attractionPhotos[item.name]?.source"
                        >图片来自高德地图</small
                      >
                      <small v-else-if="attractionPhotos[item.name]"
                        >摄影
                        <a
                          :href="attractionPhotos[item.name].profile"
                          target="_blank"
                          rel="noopener"
                          >{{ attractionPhotos[item.name].author }}</a
                        >
                        /
                        <a
                          href="https://unsplash.com/?utm_source=atlas_trip&amp;utm_medium=referral"
                          target="_blank"
                          rel="noopener"
                          >Unsplash</a
                        >
                      </small>
                      <small
                        v-else-if="
                          photoNotes[item.name] &&
                          photoNotes[item.name].includes('高德')
                        "
                        >{{ photoNotes[item.name] }}</small
                      >
                      <!-- 编辑模式下可编辑的字段 -->
                      <div v-if="editMode">
                        <p><strong>地址:</strong></p>
                        <AInput
                          v-model:value="item.address"
                          size="small"
                          style="margin-bottom: 8px"
                        />

                        <p><strong>游览时长(分钟):</strong></p>
                        <AInputNumber
                          v-model:value="item.visit_duration"
                          :min="10"
                          :max="480"
                          size="small"
                          style="width: 100%; margin-bottom: 8px"
                        />

                        <p><strong>描述:</strong></p>
                        <ATextarea
                          v-model:value="item.description"
                          :rows="2"
                          size="small"
                          style="margin-bottom: 8px"
                        />
                      </div>

                      <!-- 查看模式 -->
                      <div v-else>
                        <p><strong>地址:</strong> {{ item.address }}</p>
                        <p>
                          <strong>游览时长:</strong>
                          {{ item.visit_duration }}分钟
                        </p>
                        <p><strong>描述:</strong> {{ item.description }}</p>
                        <p v-if="item.rating">
                          <strong>评分:</strong> {{ item.rating }}⭐
                        </p>
                      </div>
                    </ACard>
                  </AListItem>
                </template>
              </AList>

              <!-- 酒店推荐 -->
              <ADivider v-if="day.hotel" orientation="left"
                >🏨 住宿推荐</ADivider
              >
              <ACard v-if="day.hotel" size="small" class="hotel-card">
                <template #title>
                  <span class="hotel-title">{{ day.hotel.name }}</span>
                </template>
                <ADescriptions :column="2" size="small">
                  <ADescriptionsItem label="地址">{{
                    day.hotel.address
                  }}</ADescriptionsItem>
                  <ADescriptionsItem label="类型">{{
                    day.hotel.type
                  }}</ADescriptionsItem>
                  <ADescriptionsItem label="价格范围">{{
                    day.hotel.price_range
                  }}</ADescriptionsItem>
                  <ADescriptionsItem v-if="day.hotel.rating" label="评分"
                    >{{ day.hotel.rating
                    }}{{
                      day.hotel.rating ? "⭐" : "待核实"
                    }}</ADescriptionsItem
                  >
                  <ADescriptionsItem
                    v-if="day.hotel.distance"
                    label="距离"
                    :span="2"
                    >{{ day.hotel.distance }}</ADescriptionsItem
                  >
                </ADescriptions>
              </ACard>

              <Nearby
                v-if="
                  day.hotel &&
                  day.attractions.length &&
                  !tripPlan.overall_suggestions.startsWith('离线示例')
                "
                :anchor="day.attractions[day.attractions.length - 1]"
                kind="hotel"
              />
              <!-- 餐饮安排 -->
              <ADivider orientation="left">🍽️ 餐饮安排</ADivider>
              <ADescriptions :column="1" bordered size="small">
                <ADescriptionsItem
                  v-for="meal in day.meals"
                  :key="meal.type"
                  :label="getMealLabel(meal.type)"
                >
                  餐食建议 · {{ meal.name }}
                  <span v-if="meal.description">
                    -
                    {{
                      meal.description.replace("（待核实具体店铺）", "")
                    }}</span
                  >
                  <Nearby
                    v-if="
                      day.attractions.length &&
                      !tripPlan.overall_suggestions.startsWith('离线示例')
                    "
                    :kind="meal.type"
                    :hint="meal.name + ' ' + (meal.description || '')"
                    :anchor="
                      day.attractions[
                        meal.type === 'breakfast'
                          ? 0
                          : meal.type === 'dinner'
                            ? day.attractions.length - 1
                            : Math.floor((day.attractions.length - 1) / 2)
                      ]
                    "
                  />
                </ADescriptionsItem>
              </ADescriptions>
            </ACollapsePanel>
          </ACollapse>
        </ACard>

        <TripWeather
          :plan="tripPlan"
          :editing="editMode"
          @update="updateWeather"
          @adjust="adjustWeather"
        />
      </div>
    </div>

    <AEmpty v-else description="没有找到旅行计划数据">
      <template #image>
        <div style="font-size: 80px">🗺️</div>
      </template>
      <template #description>
        <span style="color: #999">暂无旅行计划数据,请先创建行程</span>
      </template>
      <AButton type="primary" @click="goBack">返回首页创建行程</AButton>
    </AEmpty>

    <!-- 回到顶部按钮 -->
    <ABackTop :visibility-height="300">
      <div class="back-top-button">↑</div>
    </ABackTop>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick, onUnmounted } from "vue";
import { useRouter } from "vue-router";
import { message } from "ant-design-vue";
import { DownOutlined } from "@ant-design/icons-vue";
import {
  Affix as AAffix,
  BackTop as ABackTop,
  Button as AButton,
  Card as ACard,
  Collapse as ACollapse,
  CollapsePanel as ACollapsePanel,
  Descriptions as ADescriptions,
  DescriptionsItem as ADescriptionsItem,
  Divider as ADivider,
  Dropdown as ADropdown,
  Empty as AEmpty,
  Input as AInput,
  InputNumber as AInputNumber,
  List as AList,
  ListItem as AListItem,
  Menu as AMenu,
  MenuItem as AMenuItem,
  Space as ASpace,
  SubMenu as ASubMenu,
  Textarea as ATextarea,
} from "ant-design-vue";

import { browserPhoto, setMapSearch } from "./mapSearch";
import { defineAsyncComponent } from "vue";
import TravelScene from "./TravelScene.vue";
import Nearby from "./Nearby.vue";
const GuidePanel = defineAsyncComponent(() => import("./GuidePanel.vue"));
import type { TripPlan } from "@/types";
import { useArchive } from "@/services/memory";
const { state: archiveState, persist } = useArchive();
const archiveText = {
  new: "离线示例",
  saved: "✓ 已保存到本机",
  pending: "正在保存…",
  failed: "未写入本机，请重试",
  conflict: "原行程已更新或删除",
};

const TripWeather = defineAsyncComponent(() => import("./TripWeather.vue"));
const revisionPanel = ref<{ suggest: (i: number, note: string) => boolean }>();
function adjustWeather(i: number, note: string) {
  if (!revisionPanel.value?.suggest(i, note))
    message.info("请先处理当前的修改要求，再调整天气安排");
}
function updateWeather(
  weather: import("@/types").WeatherInfo[],
  meta: import("@/types").WeatherMeta,
) {
  if (!tripPlan.value) return;
  for (const p of [tripPlan.value, originalPlan.value]) {
    if (p) {
      p.weather_info = weather;
      p.weather_meta = meta;
    }
  }
  persist(
    editMode.value && originalPlan.value ? originalPlan.value : tripPlan.value,
  );
}
const TokenPanel = defineAsyncComponent(() => import("./TokenPanel.vue"));
const ReviseDay = defineAsyncComponent(() => import("./ReviseDay.vue"));
const router = useRouter();
const tripPlan = ref<TripPlan | null>(null);
const editMode = ref(false);
const originalPlan = ref<TripPlan | null>(null);
const photoNotes = ref<Record<string, string>>(Object.create(null));
type Photo = {
  source?: string;
  url: string;
  id: string;
  profile: string;
  author: string;
};
const attractionPhotos = ref<Record<string, Photo>>(Object.create(null));
const activeSection = ref("overview");
const activeDays = ref<number[]>([0]); // 默认展开第一天
let map: any = null;

onUnmounted(() => map?.destroy());
onMounted(async () => {
  const data = sessionStorage.getItem("tripPlan");
  if (data) {
    tripPlan.value = JSON.parse(data);
    if (tripPlan.value && archiveState.value === "new") persist(tripPlan.value);
    activeDays.value = tripPlan.value?.days.map((d) => d.day_index) ?? [0];
    // 加载景点图片

    // 等待DOM渲染完成后初始化地图
    await nextTick();
    initMap();
  } else {
    router.replace("/");
  }
});

function recordUsage(data: import("@/types").Usage) {
  if (!tripPlan.value) return;
  const entries = (tripPlan.value.revisionUsage ??= []);
  if (!entries.some((e) => e.request_id === data.request_id))
    entries.push(data);
  persist(tripPlan.value);
}
function applyRevision(next: TripPlan) {
  if (tripPlan.value) {
    next.weather_meta = tripPlan.value.weather_meta;
    next.weather_info = tripPlan.value.weather_info;
  }
  if (tripPlan.value?.revisionUsage)
    next.revisionUsage = tripPlan.value.revisionUsage;
  persist(next);
  tripPlan.value = next;
  map?.destroy();
  map = null;
  nextTick(() => initMap());
  message.success("行程与预算已更新");
}

const goBack = () => {
  router.push("/");
};

// 滚动到指定区域
const scrollToSection = (info: { key: string | number }) => {
  const key = String(info.key);
  activeSection.value = key;
  const element = document.getElementById(key);
  if (element) {
    element.scrollIntoView({ behavior: "smooth", block: "start" });
  }
};

// 切换编辑模式
const toggleEditMode = () => {
  editMode.value = true;
  // 保存原始数据用于取消编辑
  originalPlan.value = JSON.parse(JSON.stringify(tripPlan.value));
  message.info("进入编辑模式");
};

// 保存修改
const saveChanges = () => {
  editMode.value = false;
  // 更新sessionStorage
  if (tripPlan.value) {
    persist(tripPlan.value);
  }
  message.success("修改已应用");

  // 重新初始化地图以反映更改
  if (map) {
    map.destroy();
  }
  nextTick(() => {
    initMap();
  });
};

// 取消编辑
const cancelEdit = () => {
  if (originalPlan.value) {
    tripPlan.value = JSON.parse(JSON.stringify(originalPlan.value));
  }
  editMode.value = false;
  message.info("已取消编辑");
};

// 删除景点
const deleteAttraction = (dayIndex: number, attrIndex: number) => {
  if (!tripPlan.value) return;

  const day = tripPlan.value.days[dayIndex];
  if (day.attractions.length <= 1) {
    message.warning("每天至少需要保留一个景点");
    return;
  }

  const [removed] = day.attractions.splice(attrIndex, 1);
  const budget = tripPlan.value.budget;
  if (budget) {
    const fee = removed.ticket_price ?? 0;
    budget.total_attractions -= fee;
    budget.total -= fee;
  }
  message.success("景点已删除");
};

// 移动景点顺序
const moveAttraction = (
  dayIndex: number,
  attrIndex: number,
  direction: "up" | "down",
) => {
  if (!tripPlan.value) return;

  const day = tripPlan.value.days[dayIndex];
  const attractions = day.attractions;

  if (direction === "up" && attrIndex > 0) {
    [attractions[attrIndex], attractions[attrIndex - 1]] = [
      attractions[attrIndex - 1],
      attractions[attrIndex],
    ];
  } else if (direction === "down" && attrIndex < attractions.length - 1) {
    [attractions[attrIndex], attractions[attrIndex + 1]] = [
      attractions[attrIndex + 1],
      attractions[attrIndex],
    ];
  }
};

async function shorten(index: number) {
  const day = tripPlan.value?.days[index];
  if (!day) return;
  const snapshot = [...day.attractions];
  try {
    const r = await fetch("/api/trip/order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(snapshot.map((a) => a.location)),
    });
    if (!r.ok) throw Error();
    const { order, saved_km } = await r.json();
    if (
      !editMode.value ||
      tripPlan.value?.days[index] !== day ||
      day.attractions.length !== snapshot.length ||
      day.attractions.some((a, i) => a !== snapshot[i])
    )
      return;
    if (saved_km <= 0) {
      message.info("现有顺序已是最短或等长");
      return;
    }
    day.attractions = order.map((i: number) => snapshot[i]);
    message.success("直线距离减少约 " + saved_km + " 公里，保存后更新地图");
  } catch {
    message.warning("暂时无法计算，已保留原顺序");
  }
}

const getMealLabel = (type: string): string => {
  const labels: Record<string, string> = {
    breakfast: "早餐",
    lunch: "午餐",
    dinner: "晚餐",
    snack: "小吃",
  };
  return labels[type] || type;
};

// 加载所有景点图片
const fetchingPhotos = new Set<string>();
const loadAttractionPhotos = async () => {
  if (!tripPlan.value) return;

  const city = tripPlan.value.city;
  const names = [
    ...new Set(
      tripPlan.value.days.flatMap((d) => d.attractions.map((a) => a.name)),
    ),
  ];
  const spots = tripPlan.value.days.flatMap((d) => d.attractions);
  const ids = new Set(Object.values(attractionPhotos.value).map((p) => p.id));
  async function worker() {
    while (names.length) {
      const name = names.shift()!;
      if (
        fetchingPhotos.has(name) ||
        attractionPhotos.value[name] ||
        photoNotes.value[name]
      )
        continue;
      fetchingPhotos.add(name);
      try {
        const loc = spots.find((a) => a.name === name)!.location;
        const r = await fetch(
          "/api/poi/photo?" +
            new URLSearchParams({
              name,
              city,
              lng: String(loc.longitude),
              lat: String(loc.latitude),
            }),
        );
        let { data, message } = await r.json();
        if (!data && message?.includes("10009"))
          data = await browserPhoto(loc, name);
        photoNotes.value[name] = message || "暂无匹配实景图";
        if (data?.id && !ids.has(data.id)) {
          ids.add(data.id);
          attractionPhotos.value[name] = data;
        }
      } catch {
        photoNotes.value[name] = "实景图查询失败";
      } finally {
        fetchingPhotos.delete(name);
      }
    }
  }
  await Promise.all([worker(), worker(), worker()]);
};

function escapeText(text: string) {
  const span = document.createElement("span");
  span.textContent = text;
  return span.innerHTML;
}

function handleImageError(name: string) {
  delete attractionPhotos.value[name];
}

// 导出为图片
const exportAsImage = async () => {
  try {
    message.loading({ content: "正在生成图片...", key: "export", duration: 0 });

    activeDays.value = tripPlan.value?.days.map((d) => d.day_index) ?? [];
    await nextTick();
    await new Promise((resolve) => setTimeout(resolve, 350));
    const element = document.querySelector(".main-content") as HTMLElement;
    if (!element) {
      throw new Error("未找到内容元素");
    }

    // 创建一个独立的容器
    const exportContainer = document.createElement("div");
    exportContainer.style.width = element.offsetWidth + "px";
    exportContainer.style.backgroundColor = "#f5f7fa";
    exportContainer.style.padding = "20px";

    // 复制所有内容
    exportContainer.innerHTML = element.innerHTML;

    // 处理地图截图
    const mapContainer = document.getElementById("amap-container");
    if (mapContainer && map) {
      const mapCanvas = mapContainer.querySelector("canvas");
      if (mapCanvas) {
        const mapSnapshot = mapCanvas.toDataURL("image/png");
        const exportMapContainer =
          exportContainer.querySelector("#amap-container");
        if (exportMapContainer) {
          exportMapContainer.innerHTML = `<img src="${mapSnapshot}" style="width:100%;height:100%;object-fit:cover;" />`;
        }
      }
    }

    // 移除所有ant-card类,替换为纯div
    const cards = exportContainer.querySelectorAll(".ant-card");
    cards.forEach((card) => {
      const cardEl = card as HTMLElement;
      try {
        cardEl.className = ""; // 移除所有类
        cardEl.style.setProperty("background-color", "#ffffff");
        cardEl.style.setProperty("border-radius", "12px");
        cardEl.style.setProperty("box-shadow", "0 4px 12px rgba(0, 0, 0, 0.1)");
        cardEl.style.setProperty("margin-bottom", "20px");
        cardEl.style.setProperty("overflow", "hidden");
      } catch (err) {
        console.error("设置卡片样式失败:", err);
      }
    });

    // 处理卡片头部
    const cardHeads = exportContainer.querySelectorAll(".ant-card-head");
    cardHeads.forEach((head) => {
      const headEl = head as HTMLElement;
      try {
        headEl.style.setProperty("background-color", "#146759");
        headEl.style.setProperty("color", "#ffffff");
        headEl.style.setProperty("padding", "16px 24px");
        headEl.style.setProperty("font-size", "18px");
        headEl.style.setProperty("font-weight", "600");
      } catch (err) {
        console.error("设置卡片头部样式失败:", err);
      }
    });

    // 处理卡片内容
    const cardBodies = exportContainer.querySelectorAll(".ant-card-body");
    cardBodies.forEach((body) => {
      const bodyEl = body as HTMLElement;
      bodyEl.style.setProperty("background-color", "#ffffff");
      bodyEl.style.setProperty("padding", "24px");
    });

    // 处理酒店卡片头部
    const hotelCards = exportContainer.querySelectorAll(".hotel-card");
    hotelCards.forEach((card) => {
      const head = card.querySelector(".ant-card-head") as HTMLElement;
      if (head) {
        head.style.setProperty("background-color", "#1976d2");
      }
      (card as HTMLElement).style.setProperty("background-color", "#e3f2fd");
    });

    // 处理天气卡片
    const weatherCards = exportContainer.querySelectorAll(".weather-card");
    weatherCards.forEach((card) => {
      (card as HTMLElement).style.setProperty("background-color", "#e0f7fa");
    });

    // 处理预算总计
    const budgetTotal = exportContainer.querySelector(".budget-total");
    if (budgetTotal) {
      const el = budgetTotal as HTMLElement;
      el.style.setProperty("background-color", "#146759");
      el.style.setProperty("color", "#ffffff");
      el.style.setProperty("padding", "20px");
      el.style.setProperty("border-radius", "12px");
      el.style.setProperty("margin-bottom", "20px");
    }

    // 处理预算项
    const budgetItems = exportContainer.querySelectorAll(".budget-item");
    budgetItems.forEach((item) => {
      const el = item as HTMLElement;
      el.style.setProperty("background-color", "#f5f7fa");
      el.style.setProperty("padding", "16px");
      el.style.setProperty("border-radius", "8px");
      el.style.setProperty("margin-bottom", "12px");
    });

    // 添加到body(隐藏)
    exportContainer.style.position = "absolute";
    exportContainer.style.left = "-9999px";
    document.body.appendChild(exportContainer);

    const { default: html2canvas } = await import("html2canvas");
    const canvas = await html2canvas(exportContainer, {
      backgroundColor: "#f5f7fa",
      scale: 2,
      logging: false,
      useCORS: true,
      allowTaint: true,
    });

    // 移除容器
    document.body.removeChild(exportContainer);

    // 转换为图片并下载
    const link = document.createElement("a");
    link.download = `旅行计划_${tripPlan.value?.city}_${new Date().getTime()}.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();

    message.success({ content: "图片导出成功!", key: "export" });
  } catch (error: any) {
    console.error("导出图片失败:", error);
    message.error({ content: `导出图片失败: ${error.message}`, key: "export" });
  }
};

// 导出为PDF
const exportAsPDF = async () => {
  try {
    message.loading({ content: "正在生成PDF...", key: "export", duration: 0 });

    activeDays.value = tripPlan.value?.days.map((d) => d.day_index) ?? [];
    await nextTick();
    await new Promise((resolve) => setTimeout(resolve, 350));
    const element = document.querySelector(".main-content") as HTMLElement;
    if (!element) {
      throw new Error("未找到内容元素");
    }

    // 创建一个独立的容器
    const exportContainer = document.createElement("div");
    exportContainer.style.width = element.offsetWidth + "px";
    exportContainer.style.backgroundColor = "#f5f7fa";
    exportContainer.style.padding = "20px";

    // 复制所有内容
    exportContainer.innerHTML = element.innerHTML;

    // 处理地图截图
    const mapContainer = document.getElementById("amap-container");
    if (mapContainer && map) {
      const mapCanvas = mapContainer.querySelector("canvas");
      if (mapCanvas) {
        const mapSnapshot = mapCanvas.toDataURL("image/png");
        const exportMapContainer =
          exportContainer.querySelector("#amap-container");
        if (exportMapContainer) {
          exportMapContainer.innerHTML = `<img src="${mapSnapshot}" style="width:100%;height:100%;object-fit:cover;" />`;
        }
      }
    }

    // 移除所有ant-card类,替换为纯div
    const cards = exportContainer.querySelectorAll(".ant-card");
    cards.forEach((card) => {
      const cardEl = card as HTMLElement;
      try {
        cardEl.className = "";
        cardEl.style.setProperty("background-color", "#ffffff");
        cardEl.style.setProperty("border-radius", "12px");
        cardEl.style.setProperty("box-shadow", "0 4px 12px rgba(0, 0, 0, 0.1)");
        cardEl.style.setProperty("margin-bottom", "20px");
        cardEl.style.setProperty("overflow", "hidden");
      } catch (err) {
        console.error("设置卡片样式失败:", err);
      }
    });

    // 处理卡片头部
    const cardHeads = exportContainer.querySelectorAll(".ant-card-head");
    cardHeads.forEach((head) => {
      const headEl = head as HTMLElement;
      try {
        headEl.style.setProperty("background-color", "#146759");
        headEl.style.setProperty("color", "#ffffff");
        headEl.style.setProperty("padding", "16px 24px");
        headEl.style.setProperty("font-size", "18px");
        headEl.style.setProperty("font-weight", "600");
      } catch (err) {
        console.error("设置卡片头部样式失败:", err);
      }
    });

    // 处理卡片内容
    const cardBodies = exportContainer.querySelectorAll(".ant-card-body");
    cardBodies.forEach((body) => {
      const bodyEl = body as HTMLElement;
      bodyEl.style.setProperty("background-color", "#ffffff");
      bodyEl.style.setProperty("padding", "24px");
    });

    // 处理酒店卡片头部
    const hotelCards = exportContainer.querySelectorAll(".hotel-card");
    hotelCards.forEach((card) => {
      const head = card.querySelector(".ant-card-head") as HTMLElement;
      if (head) {
        head.style.setProperty("background-color", "#1976d2");
      }
      (card as HTMLElement).style.setProperty("background-color", "#e3f2fd");
    });

    // 处理天气卡片
    const weatherCards = exportContainer.querySelectorAll(".weather-card");
    weatherCards.forEach((card) => {
      (card as HTMLElement).style.setProperty("background-color", "#e0f7fa");
    });

    // 处理预算总计
    const budgetTotal = exportContainer.querySelector(".budget-total");
    if (budgetTotal) {
      const el = budgetTotal as HTMLElement;
      el.style.setProperty("background-color", "#146759");
      el.style.setProperty("color", "#ffffff");
      el.style.setProperty("padding", "20px");
      el.style.setProperty("border-radius", "12px");
      el.style.setProperty("margin-bottom", "20px");
    }

    // 处理预算项
    const budgetItems = exportContainer.querySelectorAll(".budget-item");
    budgetItems.forEach((item) => {
      const el = item as HTMLElement;
      el.style.setProperty("background-color", "#f5f7fa");
      el.style.setProperty("padding", "16px");
      el.style.setProperty("border-radius", "8px");
      el.style.setProperty("margin-bottom", "12px");
    });

    // 添加到body(隐藏)
    exportContainer.style.position = "absolute";
    exportContainer.style.left = "-9999px";
    document.body.appendChild(exportContainer);

    const { default: html2canvas } = await import("html2canvas");
    const canvas = await html2canvas(exportContainer, {
      backgroundColor: "#f5f7fa",
      scale: 2,
      logging: false,
      useCORS: true,
      allowTaint: true,
    });

    // 移除容器
    document.body.removeChild(exportContainer);

    const imgData = canvas.toDataURL("image/png");
    const { jsPDF } = await import("jspdf");
    const pdf = new jsPDF({
      orientation: "portrait",
      unit: "mm",
      format: "a4",
    });

    const imgWidth = 210; // A4宽度(mm)
    const imgHeight = (canvas.height * imgWidth) / canvas.width;

    // 如果内容高度超过一页,分页处理
    let heightLeft = imgHeight;
    let position = 0;

    pdf.addImage(imgData, "PNG", 0, position, imgWidth, imgHeight);
    heightLeft -= 297; // A4高度

    while (heightLeft > 0) {
      position = heightLeft - imgHeight;
      pdf.addPage();
      pdf.addImage(imgData, "PNG", 0, position, imgWidth, imgHeight);
      heightLeft -= 297;
    }

    pdf.save(`旅行计划_${tripPlan.value?.city}_${new Date().getTime()}.pdf`);

    message.success({ content: "PDF导出成功!", key: "export" });
  } catch (error: any) {
    console.error("导出PDF失败:", error);
    message.error({ content: `导出PDF失败: ${error.message}`, key: "export" });
  }
};

// 初始化地图
const initMap = async () => {
  const fallback = () => {
    const box = document.getElementById("amap-container");
    if (!box) return;
    box.style.cssText =
      "padding:24px;overflow:auto;height:100%;background:#eef4ed";
    box.replaceChildren();
    tripPlan.value?.days.forEach((day) => {
      const label = document.createElement("div");
      label.style.cssText = "font-weight:600;margin-bottom:10px;color:#1a564d";
      label.textContent = day.date + "　 /　 第 " + (day.day_index + 1) + " 天";
      box.append(label);
      day.attractions.forEach((a, i) => {
        const row = document.createElement("p");
        row.style.cssText =
          "padding:10px 12px;background:white;border-left:3px solid #259682;border-radius:5px";
        row.textContent =
          i + 1 + "　" + a.name + "　 ·　" + a.visit_duration + " 分钟";
        box.append(row);
      });
    });
  };
  if (tripPlan.value?.overall_suggestions.startsWith("离线示例"))
    return fallback();
  const config = await fetch("/api/status")
    .then((r) => r.json())
    .catch(() => null);
  if (config?.photos) void loadAttractionPhotos();
  if (!config?.mapKey) {
    setMapSearch(null);
    return fallback();
  }
  if (config.jsCode)
    (window as any)._AMapSecurityConfig = { securityJsCode: config.jsCode };
  try {
    const { default: AMapLoader } = await import("@amap/amap-jsapi-loader");
    const AMap = await AMapLoader.load({
      key: config.mapKey, // 高德地图Web端(JS API) Key
      version: "2.0",
      plugins: ["AMap.Marker", "AMap.Polyline", "AMap.InfoWindow"],
    });

    AMap.plugin(["AMap.PlaceSearch"], () => setMapSearch(AMap));
    // 创建地图实例
    map = new AMap.Map("amap-container", {
      zoom: 12,
      center: [116.397128, 39.916527], // 默认中心点(北京)
      viewMode: "3D",
    });

    // 添加景点标记
    addAttractionMarkers(AMap);

    message.success("地图加载成功");
  } catch (error) {
    setMapSearch(null);
    fallback();
    message.warning("地图未加载，已切换到路线清单");
  }
};

// 添加景点标记
const addAttractionMarkers = (AMap: any) => {
  if (!tripPlan.value) return;

  const markers: any[] = [];
  const allAttractions: any[] = [];

  // 收集所有景点
  tripPlan.value.days.forEach((day, dayIndex) => {
    day.attractions.forEach((attraction, attrIndex) => {
      if (
        attraction.location &&
        attraction.location.longitude &&
        attraction.location.latitude
      ) {
        allAttractions.push({
          ...attraction,
          dayIndex,
          attrIndex,
        });
      }
    });
  });

  // 创建标记
  allAttractions.forEach((attraction, index) => {
    const marker = new AMap.Marker({
      position: [attraction.location.longitude, attraction.location.latitude],
      title: attraction.name,
      label: {
        content: `<div style="background: #4CAF50; color: white; padding: 4px 8px; border-radius: 4px; font-size: 12px;">${index + 1}</div>`,
        offset: new AMap.Pixel(0, -30),
      },
    });

    // 创建信息窗口
    const infoWindow = new AMap.InfoWindow({
      content: `
        <div style="padding: 10px;">
          <h4 style="margin: 0 0 8px 0;">${escapeText(attraction.name)}</h4>
          <p style="margin: 4px 0;"><strong>地址:</strong> ${escapeText(attraction.address)}</p>
          <p style="margin: 4px 0;"><strong>游览时长:</strong> ${attraction.visit_duration}分钟</p>
          <p style="margin: 4px 0;"><strong>描述:</strong> ${escapeText(attraction.description)}</p>
          <p style="margin: 4px 0; color: #1890ff;"><strong>第${attraction.dayIndex + 1}天 景点${attraction.attrIndex + 1}</strong></p>
        </div>
      `,
      offset: new AMap.Pixel(0, -30),
    });

    // 点击标记显示信息窗口
    marker.on("click", () => {
      infoWindow.open(map, marker.getPosition());
    });

    markers.push(marker);
  });

  // 添加标记到地图
  map.add(markers);

  // 自动调整视野以包含所有标记
  if (allAttractions.length > 0) {
    map.setFitView(markers);
  }

  // 绘制路线
  drawRoutes(AMap, allAttractions);
};

// 绘制路线
const drawRoutes = (AMap: any, attractions: any[]) => {
  if (attractions.length < 2) return;

  // 按天分组绘制路线
  const dayGroups: any = {};
  attractions.forEach((attr) => {
    if (!dayGroups[attr.dayIndex]) {
      dayGroups[attr.dayIndex] = [];
    }
    dayGroups[attr.dayIndex].push(attr);
  });

  // 为每天的景点绘制路线
  Object.values(dayGroups).forEach((dayAttractions: any) => {
    if (dayAttractions.length < 2) return;

    const path = dayAttractions.map((attr: any) => [
      attr.location.longitude,
      attr.location.latitude,
    ]);

    const polyline = new AMap.Polyline({
      path: path,
      strokeColor: ["#126558", "#d27935", "#4055aa"][
        dayAttractions[0].dayIndex % 3
      ],
      strokeWeight: 4,
      strokeOpacity: 0.8,
      strokeStyle: "dashed",
      showDir: true, // 显示方向箭头
    });

    map.add(polyline);
  });
};
</script>

<style scoped>
.result-container {
  min-height: 100vh;
  background: #f5f5ef;
  padding: 40px 20px;
}

.page-header {
  max-width: 1200px;
  margin: 0 auto 30px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  animation: fadeInDown 0.6s ease-out;
}

.back-button {
  border-radius: 8px;
  font-weight: 500;
}

/* 内容布局 */
.content-wrapper {
  max-width: 1400px;
  margin: 0 auto;
  display: flex;
  gap: 24px;
}

.side-nav {
  width: 240px;
  flex-shrink: 0;
}

.side-nav :deep(.ant-menu) {
  border-radius: 12px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
  background: white;
}

.side-nav :deep(.ant-menu-item) {
  margin: 4px 8px;
  border-radius: 8px;
  transition: all 0.3s ease;
}

.side-nav :deep(.ant-menu-item-selected) {
  background: #15584e;
  color: white;
}

.side-nav :deep(.ant-menu-item:hover) {
  background: rgba(102, 126, 234, 0.1);
}

.main-content {
  flex: 1;
  min-width: 0;
}

/* 景点图片样式 */
.illustration {
  height: 200px;
  position: relative;
  background: #e6f3ee;
}
.illustration svg {
  width: 100%;
}
.illustration span {
  position: absolute;
  right: 12px;
  bottom: 10px;
  padding: 3px 8px;
  background: #104f46d9;
  color: white;
  border-radius: 5px;
  font-size: 11px;
}
.attraction-image-wrapper {
  position: relative;
  margin-bottom: 12px;
  border-radius: 8px;
  overflow: hidden;
}

.attraction-image {
  width: 100%;
  height: 200px;
  object-fit: cover;
  transition: transform 0.3s ease;
}

.attraction-image-wrapper:hover .attraction-image {
  transform: scale(1.05);
}

.attraction-badge {
  position: absolute;
  top: 12px;
  left: 12px;
  background: #15584e;
  color: white;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: bold;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
}

.badge-number {
  font-size: 18px;
}

.price-tag {
  position: absolute;
  top: 12px;
  right: 12px;
  background: rgba(255, 77, 79, 0.9);
  color: white;
  padding: 4px 12px;
  border-radius: 12px;
  font-weight: bold;
  font-size: 14px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
}

/* 回到顶部按钮 */
.back-top-button {
  width: 50px;
  height: 50px;
  background: #15584e;
  color: white;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  font-weight: bold;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
  cursor: pointer;
  transition: all 0.3s ease;
}

.back-top-button:hover {
  transform: scale(1.1);
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.4);
}

/* 酒店卡片样式 */
.hotel-card {
  background: linear-gradient(135deg, #e3f2fd 0%, #bbdefb 100%);
  border: none !important;
}

.hotel-card :deep(.ant-card-head) {
  background: linear-gradient(135deg, #1976d2 0%, #1565c0 100%);
}

.hotel-title {
  color: white !important;
  font-weight: 600;
}

/* 顶部信息区布局 */
.top-info-section {
  display: flex;
  gap: 20px;
  margin-bottom: 20px;
}

.left-info {
  flex: 0 0 400px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.right-map {
  flex: 1;
}

/* 行程概览卡片 */
.overview-card {
  height: fit-content;
}

.overview-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.info-label {
  font-size: 14px;
  font-weight: 600;
  color: #666;
}

.info-value {
  font-size: 15px;
  color: #333;
  line-height: 1.6;
}

/* 预算卡片 */
.budget-card {
  height: fit-content;
}

.budget-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}

.budget-item {
  text-align: center;
  padding: 12px;
  background: linear-gradient(135deg, #f5f7fa 0%, #ffffff 100%);
  border-radius: 8px;
  border: 1px solid #e8e8e8;
}

.budget-label {
  font-size: 13px;
  color: #666;
  margin-bottom: 8px;
}

.budget-value {
  font-size: 20px;
  font-weight: 700;
  color: #126558;
}

.budget-total {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  background: #15584e;
  border-radius: 8px;
  color: white;
}

.total-label {
  font-size: 16px;
  font-weight: 600;
}

.total-value {
  font-size: 28px;
  font-weight: 700;
}

/* 地图卡片 */
.map-card {
  height: 100%;
  min-height: 500px;
}

.map-card :deep(.ant-card-body) {
  height: calc(100% - 57px);
  padding: 0;
}

/* 每日行程卡片 */
.days-card {
  margin-top: 20px;
}

.day-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
}

.day-title {
  font-size: 18px;
  font-weight: 600;
  color: #333;
}

.day-date {
  font-size: 14px;
  color: #999;
}

.day-info {
  margin-bottom: 20px;
  padding: 16px;
  background: linear-gradient(135deg, #f5f7fa 0%, #ffffff 100%);
  border-radius: 8px;
  border: 1px solid #e8e8e8;
}

.info-row {
  display: flex;
  gap: 12px;
  margin-bottom: 8px;
}

.info-row:last-child {
  margin-bottom: 0;
}

.info-row .label {
  font-weight: 600;
  color: #666;
  min-width: 100px;
}

.info-row .value {
  color: #333;
  flex: 1;
}

/* 卡片样式优化 */
:deep(.ant-card) {
  border-radius: 12px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
  margin-bottom: 20px;
  transition: all 0.3s ease;
  animation: fadeInUp 0.6s ease-out;
}

:deep(.ant-card:hover) {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
}

:deep(.ant-card-head) {
  background: #15584e;
  color: white !important;
  border-radius: 12px 12px 0 0;
  font-weight: 600;
}

:deep(.ant-card-head-title) {
  color: white !important;
  font-size: 18px;
}

:deep(.ant-card-head-title span) {
  color: white !important;
}

/* Collapse样式 */
:deep(.ant-collapse) {
  border: none;
  background: transparent;
}

:deep(.ant-collapse-item) {
  margin-bottom: 16px;
  border: 1px solid #e8e8e8;
  border-radius: 12px;
  overflow: hidden;
}

:deep(.ant-collapse-header) {
  background: linear-gradient(135deg, #f5f7fa 0%, #ffffff 100%);
  padding: 16px 20px !important;
  font-weight: 600;
}

:deep(.ant-collapse-content) {
  border-top: 1px solid #e8e8e8;
}

:deep(.ant-collapse-content-box) {
  padding: 20px;
}

/* 统计卡片样式 */
:deep(.ant-statistic-title) {
  font-size: 14px;
  color: #666;
  margin-bottom: 8px;
}

:deep(.ant-statistic-content) {
  font-size: 24px;
  font-weight: 600;
  color: #126558;
}

/* 景点卡片样式 */
:deep(.ant-list-item) {
  transition: all 0.3s ease;
}

:deep(.ant-list-item:hover) {
  transform: scale(1.02);
}

/* 动画 */
@keyframes fadeInDown {
  from {
    opacity: 0;
    transform: translateY(-20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* 响应式设计 */
@media (max-width: 768px) {
  .result-container {
    padding: 20px 10px;
  }

  .page-header {
    flex-direction: column;
    gap: 16px;
  }
}
.report {
  border-radius: 14px;
  background: #fff;
  padding: 19px 22px;
  margin-bottom: 18px;
  line-height: 1.9;
  color: #285249;
}
.report b {
  font-size: 18px;
  margin-right: 20px;
}
.report p {
  margin: 3px 0;
  color: #5f706a;
  font-size: 13px;
}
.report summary {
  cursor: pointer;
  font-weight: 600;
}
.over {
  color: #a44019;
}
@media (max-width: 920px) {
  .top-info-section {
    flex-direction: column;
  }
  .map-card {
    min-height: 320px;
    height: 360px;
  }
  .report span {
    display: block;
  }
  .side-nav {
    display: none;
  }
  .main-content {
    width: 100%;
    min-width: 0;
  }
  .content-wrapper {
    display: block;
  }
  .left-info,
  .right-map {
    width: 100% !important;
    flex: auto !important;
  }
}
</style>
