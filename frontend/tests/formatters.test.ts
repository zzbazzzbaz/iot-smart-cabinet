import { describe, expect, it } from "vitest";

import type { TelemetryPoint } from "../src/types/cabinet";
import {
  buildSparklineGeometry,
  calcLoadPercent,
  formatGrams,
  formatSlotTitle,
  formatTime,
} from "../src/utils/formatters";

function makePoint(id: number, pressure_grams: number): TelemetryPoint {
  return {
    id,
    slot_no: 1,
    is_open: false,
    pressure_raw: Math.round((pressure_grams / 1000) * 4095),
    pressure_grams,
    recorded_at: "2026-12-12T00:00:00.000Z",
  };
}

describe("formatters", () => {
  it("formats slot titles and gram values", () => {
    expect(formatSlotTitle(1)).toBe("01 号格");
    expect(formatSlotTitle(12)).toBe("12 号格");
    expect(formatGrams(303.14)).toBe("303.1");
    expect(formatGrams(0)).toBe("0.0");
  });

  it("clamps load percentage between 0 and 100", () => {
    expect(calcLoadPercent(0)).toBe(0);
    expect(calcLoadPercent(-15)).toBe(0);
    expect(calcLoadPercent(500)).toBe(50);
    expect(calcLoadPercent(1250)).toBe(100);
    expect(calcLoadPercent(500, 0)).toBe(0);
  });

  it("handles invalid ISO timestamp safely", () => {
    expect(formatTime("invalid-date")).toBe("--:--:--");
    expect(formatTime("2026-12-12T01:02:03Z")).toMatch(/^\d{2}:\d{2}:\d{2}$/);
  });

  it("builds sparkline geometry safely for 0, 1, flat, and multi-point series", () => {
    const empty = buildSparklineGeometry([]);
    expect(empty.linePath).toBe("");
    expect(empty.latestPoint).toBeNull();

    const single = buildSparklineGeometry([makePoint(1, 250)]);
    expect(single.linePath).toContain("M ");
    expect(single.areaPath).toContain("Z");
    expect(single.latestPoint).not.toBeNull();
    expect(single.peakGrams).toBe(250);

    const flatZero = buildSparklineGeometry([makePoint(1, 0), makePoint(2, 0)], 240, 64, 6);
    expect(flatZero.linePath).not.toContain("NaN");
    expect(flatZero.latestPoint?.y).toBe(58);

    const series = buildSparklineGeometry(
      [makePoint(1, 100), makePoint(2, 500), makePoint(3, 300)],
      240,
      64,
      6,
    );
    expect(series.minGrams).toBe(100);
    expect(series.maxGrams).toBe(500);
    expect(series.peakGrams).toBe(500);
    expect(series.linePath).not.toContain("NaN");
    expect(series.latestPoint?.x).toBe(234);
  });
});
