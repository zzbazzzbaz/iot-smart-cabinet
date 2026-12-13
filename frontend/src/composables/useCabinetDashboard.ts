import { computed, onMounted, onUnmounted, ref } from "vue";

import {
  fetchSlotHistory,
  fetchSlots,
  sendSlotCommand,
} from "../api/cabinetApi";
import type {
  CabinetSlot,
  CommandAction,
  DashboardNotice,
  TelemetryPoint,
} from "../types/cabinet";
import { isSlotOnline } from "../utils/formatters";

export const POLL_INTERVAL_MS = 2000;

function buildSlotsSignature(slotList: readonly CabinetSlot[]): string {
  return slotList
    .map((slot) => `${slot.slot_no}:${slot.is_open}:${slot.pressure_raw}:${slot.updated_at}`)
    .join("|");
}

export function useCabinetDashboard() {
  const slots = ref<CabinetSlot[]>([]);
  const histories = ref<Record<number, TelemetryPoint[]>>({});
  const isOnline = ref(false);
  const autoRefresh = ref(true);
  const isRefreshing = ref(false);
  const isDetailLoading = ref(false);
  const pendingSlots = ref<Record<number, CommandAction | undefined>>({});
  const notice = ref<DashboardNotice | null>(null);
  const selectedSlotNo = ref<number | null>(null);
  const nowMs = ref(Date.now());

  let pollTimer: ReturnType<typeof setInterval> | null = null;
  let clockTimer: ReturnType<typeof setInterval> | null = null;
  const followUpTimers = new Set<ReturnType<typeof setTimeout>>();
  const slotSafetyTimers = new Map<number, ReturnType<typeof setTimeout>>();
  let lastSignature = "";
  let pollCycleCount = 0;

  const selectedSlot = computed(
    () => slots.value.find((slot) => slot.slot_no === selectedSlotNo.value) ?? null,
  );

  const selectedHistory = computed(() =>
    selectedSlotNo.value !== null ? (histories.value[selectedSlotNo.value] ?? []) : [],
  );

  const onlineSlotCount = computed(
    () => slots.value.filter((slot) => isSlotOnline(slot.updated_at, nowMs.value)).length,
  );

  function clearSlotPending(slotNo: number): void {
    const nextPending = { ...pendingSlots.value };
    delete nextPending[slotNo];
    pendingSlots.value = nextPending;

    const existingTimer = slotSafetyTimers.get(slotNo);
    if (existingTimer) {
      clearTimeout(existingTimer);
      slotSafetyTimers.delete(slotNo);
    }
  }

  function reconcilePendingWithTelemetry(slotList: readonly CabinetSlot[]): void {
    for (const slot of slotList) {
      const targetAction = pendingSlots.value[slot.slot_no];
      if (!targetAction) {
        continue;
      }
      const reached = targetAction === "open" ? slot.is_open : !slot.is_open;
      if (reached) {
        clearSlotPending(slot.slot_no);
      }
    }
  }

  async function refreshSlotDetail(slotNo: number): Promise<void> {
    isDetailLoading.value = true;
    try {
      const points = await fetchSlotHistory(slotNo, 50);
      histories.value = { ...histories.value, [slotNo]: points };
    } finally {
      isDetailLoading.value = false;
    }
  }

  async function syncPoll(forceDetails = false): Promise<void> {
    if (isRefreshing.value && !forceDetails) {
      return;
    }
    isRefreshing.value = true;
    try {
      const { slots: freshSlots } = await fetchSlots();
      slots.value = freshSlots;
      isOnline.value = true;
      nowMs.value = Date.now();
      reconcilePendingWithTelemetry(freshSlots);

      if (notice.value?.type === "error") {
        notice.value = null;
      }

      pollCycleCount += 1;
      const signature = buildSlotsSignature(freshSlots);
      const changed = signature !== lastSignature;
      lastSignature = signature;

      if (selectedSlotNo.value !== null && (forceDetails || changed || pollCycleCount % 3 === 1)) {
        await refreshSlotDetail(selectedSlotNo.value);
      }
    } catch {
      isOnline.value = false;
      notice.value = { type: "error", message: "服务连接异常，请稍后重试" };
    } finally {
      isRefreshing.value = false;
    }
  }

  async function refreshAll(): Promise<void> {
    await syncPoll(true);
  }

  async function openSlotDetail(slotNo: number): Promise<void> {
    selectedSlotNo.value = slotNo;
    await refreshSlotDetail(slotNo);
  }

  function closeSlotDetail(): void {
    selectedSlotNo.value = null;
  }

  function scheduleFollowUpPoll(delayMs: number): void {
    const timer = setTimeout(() => {
      followUpTimers.delete(timer);
      void syncPoll(true);
    }, delayMs);
    followUpTimers.add(timer);
  }

  async function toggleSlot(slot: CabinetSlot): Promise<void> {
    if (pendingSlots.value[slot.slot_no]) {
      return;
    }

    const nextAction: CommandAction = slot.is_open ? "close" : "open";
    pendingSlots.value = { ...pendingSlots.value, [slot.slot_no]: nextAction };

    try {
      const cmd = await sendSlotCommand(slot.slot_no, nextAction);

      if (cmd.status === "device_offline") {
        clearSlotPending(slot.slot_no);
        notice.value = {
          type: "warning",
          message: "设备当前离线，无法执行开关门操作",
        };
        await syncPoll(true);
        return;
      }

      if (notice.value?.type === "warning") {
        notice.value = null;
      }

      const safetyTimer = setTimeout(() => {
        clearSlotPending(slot.slot_no);
      }, 3500);
      slotSafetyTimers.set(slot.slot_no, safetyTimer);

      scheduleFollowUpPoll(500);
      scheduleFollowUpPoll(1200);
    } catch {
      clearSlotPending(slot.slot_no);
      notice.value = { type: "error", message: "开关门操作失败，请稍后重试" };
    }
  }

  function startPolling(): void {
    if (pollTimer !== null) {
      return;
    }
    pollTimer = setInterval(() => {
      void syncPoll(false);
    }, POLL_INTERVAL_MS);
  }

  function stopPolling(): void {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function setAutoRefresh(enabled: boolean): void {
    autoRefresh.value = enabled;
    if (enabled) {
      startPolling();
      void syncPoll(true);
    } else {
      stopPolling();
    }
  }

  function dismissNotice(): void {
    notice.value = null;
  }

  onMounted(() => {
    void refreshAll();
    if (autoRefresh.value) {
      startPolling();
    }
    clockTimer = setInterval(() => {
      nowMs.value = Date.now();
    }, 1000);
  });

  onUnmounted(() => {
    stopPolling();
    if (clockTimer !== null) {
      clearInterval(clockTimer);
      clockTimer = null;
    }
    for (const timer of followUpTimers) {
      clearTimeout(timer);
    }
    followUpTimers.clear();
    for (const timer of slotSafetyTimers.values()) {
      clearTimeout(timer);
    }
    slotSafetyTimers.clear();
  });

  return {
    slots,
    histories,
    isOnline,
    autoRefresh,
    isRefreshing,
    isDetailLoading,
    pendingSlots,
    notice,
    nowMs,
    onlineSlotCount,
    selectedSlotNo,
    selectedSlot,
    selectedHistory,
    refreshAll,
    openSlotDetail,
    closeSlotDetail,
    toggleSlot,
    setAutoRefresh,
    dismissNotice,
  };
}
