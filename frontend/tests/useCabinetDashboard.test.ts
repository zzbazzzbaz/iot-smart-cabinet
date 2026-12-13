import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";

import * as cabinetApi from "../src/api/cabinetApi";
import { POLL_INTERVAL_MS, useCabinetDashboard } from "../src/composables/useCabinetDashboard";
import type { CabinetSlot, CommandLog } from "../src/types/cabinet";

vi.mock("../src/api/cabinetApi");

const mockedApi = vi.mocked(cabinetApi);

const baseSlots: CabinetSlot[] = [
  {
    slot_no: 1,
    device_id: "cabinet-01",
    is_open: false,
    pressure_raw: 1242,
    pressure_grams: 303.1,
    is_occupied: true,
    updated_at: "2026-12-12T01:00:00Z",
  },
  {
    slot_no: 2,
    device_id: "cabinet-01",
    is_open: false,
    pressure_raw: 0,
    pressure_grams: 0,
    is_occupied: false,
    updated_at: "2026-12-12T00:50:00Z",
  },
];

function mountComposable() {
  let state!: ReturnType<typeof useCabinetDashboard>;
  const Harness = defineComponent({
    setup() {
      state = useCabinetDashboard();
      return () => null;
    },
  });
  const wrapper = mount(Harness);
  return { state, wrapper };
}

describe("useCabinetDashboard", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-12T01:00:05Z"));
    vi.clearAllMocks();

    mockedApi.fetchSlots.mockResolvedValue({
      slots: baseSlots,
      latencyMs: 42,
    });
    mockedApi.fetchSlotHistory.mockResolvedValue([]);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("loads list data, computes online count, and loads history on detail open", async () => {
    const { state, wrapper } = mountComposable();
    await flushPromises();

    expect(state.isOnline.value).toBe(true);
    expect(state.slots.value).toHaveLength(2);
    expect(state.onlineSlotCount.value).toBe(1);
    expect(mockedApi.fetchSlotHistory).not.toHaveBeenCalled();

    await state.openSlotDetail(1);
    expect(state.selectedSlot.value?.slot_no).toBe(1);
    expect(mockedApi.fetchSlotHistory).toHaveBeenCalledWith(1, 50);

    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS);
    await flushPromises();
    expect(mockedApi.fetchSlots).toHaveBeenCalledTimes(2);

    state.setAutoRefresh(false);
    expect(state.autoRefresh.value).toBe(false);

    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3);
    await flushPromises();
    expect(mockedApi.fetchSlots).toHaveBeenCalledTimes(2);

    state.closeSlotDetail();
    expect(state.selectedSlot.value).toBeNull();

    wrapper.unmount();
  });

  it("clears pending state when follow-up telemetry confirms door opened", async () => {
    const { state, wrapper } = mountComposable();
    await flushPromises();

    const sentLog: CommandLog = {
      cmd_id: "cmd-open-2",
      device_id: "cabinet-01",
      slot_no: 2,
      action: "open",
      source: "web",
      status: "sent",
      created_at: "2026-12-12T01:00:05Z",
    };
    mockedApi.sendSlotCommand.mockResolvedValueOnce(sentLog);

    const togglePromise = state.toggleSlot(baseSlots[1]);
    expect(state.pendingSlots.value[2]).toBe("open");
    await togglePromise;
    expect(mockedApi.sendSlotCommand).toHaveBeenCalledWith(2, "open");

    mockedApi.fetchSlots.mockResolvedValueOnce({
      slots: [
        baseSlots[0],
        { ...baseSlots[1], is_open: true, updated_at: "2026-12-12T01:00:06Z" },
      ],
      latencyMs: 38,
    });

    await vi.advanceTimersByTimeAsync(500);
    await flushPromises();

    expect(state.pendingSlots.value[2]).toBeUndefined();
    expect(state.slots.value[1].is_open).toBe(true);

    wrapper.unmount();
  });

  it("surfaces warning notice immediately when device is offline", async () => {
    const { state, wrapper } = mountComposable();
    await flushPromises();

    mockedApi.sendSlotCommand.mockResolvedValueOnce({
      cmd_id: "cmd-offline-1",
      device_id: "cabinet-01",
      slot_no: 1,
      action: "open",
      source: "web",
      status: "device_offline",
      created_at: "2026-12-12T01:00:10Z",
    });

    await state.toggleSlot(baseSlots[0]);
    await flushPromises();

    expect(state.pendingSlots.value[1]).toBeUndefined();
    expect(state.notice.value?.type).toBe("warning");
    expect(state.notice.value?.message).toContain("离线");

    wrapper.unmount();
  });
});
