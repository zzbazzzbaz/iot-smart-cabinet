import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import SlotCard from "../src/components/SlotCard.vue";
import type { CabinetSlot, TelemetryPoint } from "../src/types/cabinet";

function makeSlot(overrides: Partial<CabinetSlot> = {}): CabinetSlot {
  return {
    slot_no: 1,
    device_id: "cabinet-01",
    is_open: false,
    pressure_raw: 1242,
    pressure_grams: 303.1,
    is_occupied: true,
    updated_at: "2026-12-12T01:00:00Z",
    ...overrides,
  };
}

const sampleHistory: TelemetryPoint[] = [
  {
    id: 1,
    slot_no: 1,
    is_open: false,
    pressure_raw: 1200,
    pressure_grams: 293.0,
    recorded_at: "2026-12-12T00:59:58Z",
  },
  {
    id: 2,
    slot_no: 1,
    is_open: false,
    pressure_raw: 1242,
    pressure_grams: 303.1,
    recorded_at: "2026-12-12T01:00:00Z",
  },
];

describe("SlotCard", () => {
  it("renders closed occupied slot metrics and emits toggle on click", async () => {
    const slot = makeSlot();
    const wrapper = mount(SlotCard, {
      props: { slot, history: sampleHistory },
    });

    expect(wrapper.text()).toContain("01 号格");
    expect(wrapper.text()).toContain("已关锁");
    expect(wrapper.text()).toContain("有物");
    expect(wrapper.text()).toContain("303.1");
    expect(wrapper.text()).toContain("ADC 1242 / 4095");
    expect(wrapper.text()).toContain("负载 30%");

    const button = wrapper.find("button.action-btn");
    expect(button.text()).toBe("开启柜门");
    expect(button.attributes("disabled")).toBeUndefined();

    await button.trigger("click");
    expect(wrapper.emitted("toggle")).toEqual([[slot]]);
  });

  it("renders open empty slot and disables button while command is pending", () => {
    const wrapper = mount(SlotCard, {
      props: {
        slot: makeSlot({ slot_no: 2, is_open: true, pressure_raw: 0, pressure_grams: 0, is_occupied: false }),
        history: [],
        pendingAction: "close",
      },
    });

    expect(wrapper.text()).toContain("02 号格");
    expect(wrapper.text()).toContain("已开启");
    expect(wrapper.text()).toContain("空置");

    const button = wrapper.find("button.action-btn");
    expect(button.text()).toBe("正在关锁…");
    expect(button.attributes("disabled")).toBeDefined();
  });
});
