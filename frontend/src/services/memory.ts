import { ref } from "vue";
import type { TripPlan, TripFormData } from "@/types";
export type Profile = Pick<
  TripFormData,
  "preferences" | "transportation" | "accommodation"
>;
export type Entry = {
  id: string;
  version: number;
  city: string;
  start: string;
  end: string;
  total: number | null;
  updated: string;
};

export async function memory<T>(
  path = "",
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch("/api/memory" + path, {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
    ...(body
      ? {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

export function selectTrip(
  plan: TripPlan,
  id: string = crypto.randomUUID(),
  version = 0,
) {
  sessionStorage.setItem("tripPlan", JSON.stringify(plan));
  sessionStorage.setItem("atlasRecord", JSON.stringify({ id, version }));
}

export function useArchive() {
  let record: { id: string; version: number; dirty?: boolean } = JSON.parse(
    sessionStorage.getItem("atlasRecord") || "null",
  ) ?? { id: crypto.randomUUID(), version: 0 };
  const state = ref<"new" | "pending" | "saved" | "conflict" | "failed">(
    record.dirty ? "failed" : record.version ? "saved" : "new",
  );
  let queue = Promise.resolve();
  function persist(plan: TripPlan, manual = false) {
    const snapshot = JSON.stringify(plan);
    sessionStorage.setItem("tripPlan", snapshot);
    if (
      !manual &&
      !record.version &&
      state.value === "new" &&
      plan.overall_suggestions.startsWith("离线示例")
    )
      return;
    if (state.value === "conflict") {
      if (!manual) return;
      record = { id: crypto.randomUUID(), version: 0 };
    }
    state.value = "pending";
    record.dirty = true;
    sessionStorage.setItem("atlasRecord", JSON.stringify(record));
    const job = (queue = queue.then(async () => {
      if (state.value === "conflict") return;
      try {
        const result = await memory<{ version: number }>(
          "/trips/" + record.id + "?version=" + record.version,
          "PUT",
          JSON.parse(snapshot),
        );
        record.version = result.version;
        record.dirty = job !== queue;
        if (
          JSON.parse(sessionStorage.getItem("atlasRecord") || "null")?.id ===
          record.id
        )
          sessionStorage.setItem("atlasRecord", JSON.stringify(record));
        if (job === queue) state.value = "saved";
      } catch (e) {
        if (e instanceof Error && e.message === "409") state.value = "conflict";
        else if (job === queue) state.value = "failed";
      }
    }));
  }
  return { state, persist };
}
