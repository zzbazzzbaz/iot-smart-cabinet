import { flushPromises, mount } from "@vue/test-utils";
import ElementPlus from "element-plus";
import { describe, expect, it, vi } from "vitest";

vi.mock("echarts/core", () => ({
  use: vi.fn(),
  init: vi.fn(() => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
  })),
  graphic: {
    LinearGradient: vi.fn(),
  },
}));

import SlotDetailDrawer from "../src/components/SlotDetailDrawer.vue";
import SlotListTable from "../src/components/SlotListTable.vue";
import type { CabinetSlot, TelemetryPoint } from "../src/types/cabinet";

const NOW_MS = new Date("2026-12-12T01:00:10Z").getTime();

const slots: CabinetSlot[] = [
  {
    slot_no: 1,
    device_id: "cabinet-01",
    is_open: true,
    pressure_raw: 2048,
    pressure_grams: 500.1,
    is_occupied: true,
    updated_at: "2026-12-12T01:00:05Z",
  },
  {
    slot_no: 2,
    device_id: "cabinet-01",
    is_open: false,
    pressure_raw: 0,
    pressure_grams: 0,
    is_occupied: false,
    updated_at: "2026-12-12T00:40:00Z",
  },
];

const sampleHistory: TelemetryPoint[] = [
  {
    id: 1,
    slot_no: 1,
    is_open: false,
    pressure_raw: 1200,
    pressure_grams: 293.0,
    recorded_at: "2026-12-12T01:00:01Z",
  },
  {
    id: 2,
    slot_no: 1,
    is_open: true,
    pressure_raw: 2048,
    pressure_grams: 500.1,
    recorded_at: "2026-12-12T01:00:05Z",
  },
];

describe("SlotListTable", () => {
  it("renders Element Plus table with online/offline status and emits actions", async () => {
    const wrapper = mount(SlotListTable, {
      props: {
        slots,
        nowMs: NOW_MS,
        pendingSlots: {},
      },
      global: {
        plugins: [ElementPlus],
      },
    });
    await flushPromises();

    const text = wrapper.text();
    expect(text).toContain("01 号格");
    expect(text).toContain("在线");
    expect(text).toContain("已开启");
    expect(text).toContain("500.1 g");
    expect(text).toContain("02 号格");
    expect(text).toContain("离线");
    expect(text).toContain("已关闭");

    const detailBtn = wrapper.findAll("button").find((btn) => btn.text().trim() === "详情");
    expect(detailBtn).toBeDefined();
    await detailBtn!.trigger("click");
    expect(wrapper.emitted("select")).toEqual([[1]]);

    const closeDoorBtn = wrapper.findAll("button").find((btn) => btn.text().trim() === "关门");
    expect(closeDoorBtn).toBeDefined();
    await closeDoorBtn!.trigger("click");
    expect(wrapper.emitted("toggle")).toEqual([[slots[0]]]);
  });
});

describe("SlotDetailDrawer", () => {
  it("renders historical pressure chart and records inside Element Plus drawer", async () => {
    const wrapper = mount(SlotDetailDrawer, {
      props: {
        slot: slots[0],
        history: sampleHistory,
        nowMs: NOW_MS,
        isLoading: false,
      },
      global: {
        plugins: [ElementPlus],
        stubs: {
          teleport: true,
        },
      },
    });
    await flushPromises();

    const text = wrapper.text();
    expect(text).toContain("01 号格");
    expect(text).toContain("在线");
    expect(text).toContain("历史压力曲线");
    expect(text).toContain("500.1 g");
    expect(text).toContain("293.0 g");
    expect(text).toContain("已开启");
    expect(text).toContain("已关闭");
  });
});
