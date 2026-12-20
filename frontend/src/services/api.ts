import type { TripFormData, TripPlanResponse, Trace } from "@/types";

export async function generateTripPlan(
  data: TripFormData,
  report: (t: Trace) => void,
): Promise<TripPlanResponse> {
  const controller = new AbortController();
  const expire = () => controller.abort();
  let timer = setTimeout(expire, 360000);
  try {
    const response = await fetch("/api/trip/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      signal: controller.signal,
    });
    if (!response.ok || !response.body) {
      const detail = (await response.json().catch(() => ({}))).detail;
      throw Error(typeof detail === "string" ? detail : "请检查输入和本地服务");
    }
    const stream = response.body
      .pipeThrough(new TextDecoderStream())
      .getReader();
    let pending = "";
    while (true) {
      const { value, done } = await stream.read();
      if (done) break;
      clearTimeout(timer);
      timer = setTimeout(expire, 360000);
      const lines = (pending + value).split("\n");
      pending = lines.pop() || "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const packet = JSON.parse(line);
        if (packet.error) throw Error(packet.error);
        if (packet.event) report(packet.event);
        if (packet.result) return packet.result;
      }
    }
    throw Error("服务连接中断，请重新提交");
  } catch (error) {
    if (controller.signal.aborted)
      throw Error("规划服务连续 6 分钟没有响应，请检查后端连接后重试");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
