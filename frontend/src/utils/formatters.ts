export const DEVICE_ONLINE_THRESHOLD_MS = 15_000;
export const OCCUPIED_THRESHOLD_GRAMS = 20;

export function formatGrams(grams: number): string {
  return Number.isFinite(grams) ? grams.toFixed(1) : "0.0";
}

export function formatSlotTitle(slotNo: number): string {
  return `${String(slotNo).padStart(2, "0")} 号格`;
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "--:--:--";
  }
  return date.toLocaleTimeString("zh-CN", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "--";
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  const month = pad(date.getMonth() + 1);
  const day = pad(date.getDate());
  const hours = pad(date.getHours());
  const minutes = pad(date.getMinutes());
  const seconds = pad(date.getSeconds());
  return `${month}-${day} ${hours}:${minutes}:${seconds}`;
}

export function isSlotOnline(
  updatedAt: string,
  nowMs = Date.now(),
  thresholdMs = DEVICE_ONLINE_THRESHOLD_MS,
): boolean {
  const ts = new Date(updatedAt).getTime();
  if (Number.isNaN(ts)) {
    return false;
  }
  return nowMs - ts <= thresholdMs;
}

export function formatRelativeAge(iso: string, nowMs = Date.now()): string {
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) {
    return "未知";
  }
  const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
  if (diffSec < 5) {
    return "刚刚";
  }
  if (diffSec < 60) {
    return `${diffSec}秒前`;
  }
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) {
    return `${diffMin}分钟前`;
  }
  const diffHour = Math.floor(diffMin / 60);
  if (diffHour < 24) {
    return `${diffHour}小时前`;
  }
  const diffDay = Math.floor(diffHour / 24);
  return `${diffDay}天前`;
}
