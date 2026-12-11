import type {
  CabinetSlot,
  CommandAction,
  CommandLog,
  HealthStatus,
  TelemetryPoint,
} from "../types/cabinet";

const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<{ data: T; latencyMs: number }> {
  const start = performance.now();
  const headers = new Headers(init?.headers);
  // 仅在携带请求体时附带 Content-Type，使 GET 轮询保持为无 OPTIONS 预检的简单跨域请求
  if (init?.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });
  const latencyMs = Math.max(1, Math.round(performance.now() - start));

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody?.detail) {
        detail = errBody.detail;
      }
    } catch {
      // 非 JSON 错误体沿用状态码说明
    }
    throw new Error(detail);
  }

  const data = (await response.json()) as T;
  return { data, latencyMs };
}

export async function fetchHealth(): Promise<HealthStatus> {
  const { data } = await requestJson<HealthStatus>("/api/health");
  return data;
}

export async function fetchSlots(): Promise<{ slots: CabinetSlot[]; latencyMs: number }> {
  const { data, latencyMs } = await requestJson<CabinetSlot[]>("/api/slots");
  return { slots: data, latencyMs };
}

export async function fetchSlotHistory(slotNo: number, limit = 30): Promise<TelemetryPoint[]> {
  const { data } = await requestJson<TelemetryPoint[]>(`/api/slots/${slotNo}/history?limit=${limit}`);
  return data;
}

export async function fetchCommands(limit = 15): Promise<CommandLog[]> {
  const { data } = await requestJson<CommandLog[]>(`/api/commands?limit=${limit}`);
  return data;
}

export async function sendSlotCommand(slotNo: number, action: CommandAction): Promise<CommandLog> {
  const { data } = await requestJson<CommandLog>(`/api/slots/${slotNo}/command`, {
    method: "POST",
    body: JSON.stringify({ action, source: "web" }),
  });
  return data;
}
