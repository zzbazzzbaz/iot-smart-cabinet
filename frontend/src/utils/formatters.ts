import type { TelemetryPoint } from "../types/cabinet";

export const DEFAULT_MAX_GRAMS = 1000;

export interface SparklinePoint {
  x: number;
  y: number;
}

export interface SparklineGeometry {
  linePath: string;
  areaPath: string;
  latestPoint: SparklinePoint | null;
  minGrams: number;
  maxGrams: number;
  peakGrams: number;
}

export function formatGrams(grams: number): string {
  return Number.isFinite(grams) ? grams.toFixed(1) : "0.0";
}

export function formatSlotTitle(slotNo: number): string {
  return `${String(slotNo).padStart(2, "0")} 号格`;
}

export function calcLoadPercent(grams: number, maxGrams = DEFAULT_MAX_GRAMS): number {
  if (!Number.isFinite(grams) || maxGrams <= 0) {
    return 0;
  }
  const pct = (grams / maxGrams) * 100;
  return Math.max(0, Math.min(100, Math.round(pct)));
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

export function buildSparklineGeometry(
  points: readonly TelemetryPoint[],
  width = 240,
  height = 64,
  padding = 6,
): SparklineGeometry {
  if (points.length === 0) {
    return {
      linePath: "",
      areaPath: "",
      latestPoint: null,
      minGrams: 0,
      maxGrams: 0,
      peakGrams: 0,
    };
  }

  const values = points.map((p) => p.pressure_grams);
  const minGrams = Math.min(...values);
  const maxGrams = Math.max(...values);
  const span = maxGrams - minGrams;
  const usableWidth = Math.max(1, width - padding * 2);
  const usableHeight = Math.max(1, height - padding * 2);

  const flatY = maxGrams <= 0 ? height - padding : height * 0.5;
  const toY = (val: number): number =>
    span < 1e-6 ? flatY : padding + usableHeight - ((val - minGrams) / span) * usableHeight;

  let coords: SparklinePoint[];
  if (points.length === 1) {
    const y = toY(values[0]);
    coords = [
      { x: padding, y },
      { x: width - padding, y },
    ];
  } else {
    coords = values.map((val, idx) => ({
      x: padding + (idx / (points.length - 1)) * usableWidth,
      y: toY(val),
    }));
  }

  const linePath = coords
    .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
    .join(" ");
  const first = coords[0];
  const last = coords[coords.length - 1];
  const areaPath = `${linePath} L ${last.x.toFixed(1)} ${height.toFixed(1)} L ${first.x.toFixed(1)} ${height.toFixed(1)} Z`;

  return {
    linePath,
    areaPath,
    latestPoint: last,
    minGrams,
    maxGrams,
    peakGrams: maxGrams,
  };
}
