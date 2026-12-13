import { describe, expect, it } from "vitest";

import {
  formatDateTime,
  formatGrams,
  formatRelativeAge,
  formatSlotTitle,
  formatTime,
  isSlotOnline,
} from "../src/utils/formatters";

describe("formatters", () => {
  it("formats slot titles and gram values", () => {
    expect(formatSlotTitle(1)).toBe("01 号格");
    expect(formatSlotTitle(12)).toBe("12 号格");
    expect(formatGrams(303.14)).toBe("303.1");
    expect(formatGrams(0)).toBe("0.0");
  });

  it("formats time, datetime, online status, and relative age", () => {
    expect(formatTime("invalid-date")).toBe("--:--:--");
    expect(formatTime("2026-12-12T01:02:03Z")).toMatch(/^\d{2}:\d{2}:\d{2}$/);
    expect(formatDateTime("invalid-date")).toBe("--");
    expect(formatDateTime("2026-12-12T01:02:03Z")).toMatch(/^\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);

    const nowMs = new Date("2026-12-12T01:00:10Z").getTime();
    expect(isSlotOnline("2026-12-12T01:00:00Z", nowMs)).toBe(true);
    expect(isSlotOnline("2026-12-12T00:59:50Z", nowMs)).toBe(false);
    expect(isSlotOnline("invalid-date", nowMs)).toBe(false);

    expect(formatRelativeAge("2026-12-12T01:00:08Z", nowMs)).toBe("刚刚");
    expect(formatRelativeAge("2026-12-12T00:59:40Z", nowMs)).toBe("30秒前");
    expect(formatRelativeAge("2026-12-11T01:00:10Z", nowMs)).toBe("1天前");
  });
});
