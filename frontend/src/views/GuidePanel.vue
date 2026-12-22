<template>
  <section v-if="rows.length" class="guides">
    <details :open="preview || warnings.length > 0">
      <summary>
        本地攻略 · {{ rows.length }} 条参考资料
        <span>{{
          warnings.length ? "请核对闭馆日期" : preview ? "免费预览" : "查看来源"
        }}</span>
      </summary>
      <p>
        {{
          preview
            ? "按目的地、兴趣和特别安排检索，未调用模型。"
            : "日期标签按景点名或菜名匹配。"
        }}资料含路线建议，开放情况以最新公告为准。
      </p>
      <div class="tiles">
        <article v-for="{ g, days, alerts } in rows" :key="g.title">
          <small
            >{{ g.kind }}　·　{{
              days.length ? days.join("、") : "备选参考"
            }}</small
          >
          <h4>{{ g.title }}</h4>
          <small v-if="g.match_reason" class="reason">{{ g.match_reason }}</small>
          <p>{{ g.note }}</p>
          <strong v-if="alerts.length"
            >{{ alerts.join("、") }} 可能闭馆，请核对节假日安排</strong
          >
          <footer>
            <a :href="g.url" target="_blank" rel="noopener noreferrer"
              >{{ g.source }} ↗</a
            >　整理于 {{ g.checked }}
          </footer>
        </article>
      </div>
    </details>
  </section>
</template>
<script setup lang="ts">
import { computed } from "vue";
import type { TripPlan, Guide } from "@/types";
const props = defineProps<{
  plan: Pick<TripPlan, "city" | "days" | "guides" | "day_guides">;
  preview?: boolean;
}>();
const rows = computed(() => {
  const { guides, day_guides, days, city } = props.plan;
  const unique = new Map<string, Guide>();
  for (const g of [
    ...(guides || []),
    ...Object.values(day_guides || {}).flat(),
  ]) {
    if (
      g.city === city.trim().replace(/市$/, "") &&
      /^https:\/\/[a-z0-9.-]+\//i.test(g.url)
    )
      unique.set(g.title, g);
  }
  return Array.from(unique.values(), (g) => {
    const labels: string[] = [],
      alerts: string[] = [];
    days.forEach((day, i) => {
      const names = g.kind === "美食" ? day.meals : day.attractions;
      if (
        !names.some((x) =>
          g.aliases.some(
            (a) => a && x.name.replace(/[（）()\s]/g, "").includes(a),
          ),
        )
      )
        return;
      labels.push("第 " + (i + 1) + " 天");
      if (
        g.closed &&
        (new Date(day.date + "T00:00:00Z").getUTCDay() || 7) === g.closed
      )
        alerts.push(day.date);
    });
    return { g, days: labels, alerts };
  }).sort(
    (a, b) =>
      b.alerts.length - a.alerts.length || b.days.length - a.days.length,
  );
});
const warnings = computed(() => rows.value.filter((r) => r.alerts.length));
</script>
<style scoped>
.guides {
  background: #fffdf6;
  border: 1px solid #e0dac3;
  border-radius: 16px;
  padding: 15px 20px;
  margin: 0 0 18px;
  color: #174f46;
}
summary {
  cursor: pointer;
  font-weight: 650;
}
summary span {
  float: right;
  font-size: 13px;
  color: #845319;
}
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(235px, 100%), 1fr));
  gap: 12px;
}
article {
  padding: 16px;
  border: 1px solid #e5e6d9;
  border-radius: 12px;
  background: white;
  display: flex;
  flex-direction: column;
}
small,
a {
  color: #156456;
}
.reason {
  align-self: flex-start;
  margin-top: 8px;
  padding: 3px 9px;
  border-radius: 10px;
  background: #edf6f1;
  font-size: 12px;
}
h4 {
  font-size: 16px;
  margin: 7px 0 0;
}
p {
  font-size: 13px;
  line-height: 1.7;
  color: #465951;
  margin: 8px 0 12px;
}
strong {
  font-size: 13px;
  color: #9a4217;
  margin-bottom: 10px;
}
footer {
  margin-top: auto;
  font-size: 12px;
  color: #61736b;
}
a {
  text-decoration: underline;
}
</style>

