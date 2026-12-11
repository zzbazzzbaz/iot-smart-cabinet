import { onMounted, onUnmounted, ref } from "vue";

import {
  fetchCommands,
  fetchHealth,
  fetchSlotHistory,
  fetchSlots,
  sendSlotCommand,
} from "../api/cabinetApi";
import type {
  CabinetSlot,
  CommandAction,
  CommandLog,
  DashboardNotice,
  HealthStatus,
  TelemetryPoint,
} from "../types/cabinet";

export const POLL_INTERVAL_MS = 1800;

function buildSlotsSignature(slotList: readonly CabinetSlot[]): string {
  return slotList
    .map((slot) => `${slot.slot_no}:${slot.is_open}:${slot.pressure_raw}:${slot.updated_at}`)
    .join("|");
}

export function useCabinetDashboard() {
  const slots = ref<CabinetSlot[]>([]);
  const histories = ref<Record<number, TelemetryPoint[]>>({});
  const commands = ref<CommandLog[]>([]);
  const health = ref<HealthStatus | null>(null);
  const isOnline = ref(false);
  const latencyMs = ref<number | null>(null);
  const lastSyncedAt = ref<string | null>(null);
  const autoRefresh = ref(true);
  const isRefreshing = ref(false);
  const pendingSlots = ref<Record<number, CommandAction | undefined>>({});
  const notice = ref<DashboardNotice | null>(null);

  let pollTimer: ReturnType<typeof setInterval> | null = null;
  const followUpTimers = new Set<ReturnType<typeof setTimeout>>();
  const slotSafetyTimers = new Map<number, ReturnType<typeof setTimeout>>();
  let lastSignature = "";
  let pollCycleCount = 0;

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

  async function refreshHistoriesAndCommands(slotList: readonly CabinetSlot[]): Promise<void> {
    const [cmdResult, ...histResults] = await Promise.allSettled([
      fetchCommands(15),
      ...slotList.map(async (slot) => ({
        slotNo: slot.slot_no,
        points: await fetchSlotHistory(slot.slot_no, 30),
      })),
    ]);

    if (cmdResult.status === "fulfilled") {
      commands.value = cmdResult.value;
    }

    const updatedHistories: Record<number, TelemetryPoint[]> = { ...histories.value };
    for (const item of histResults) {
      if (item.status === "fulfilled") {
        updatedHistories[item.value.slotNo] = item.value.points;
      }
    }
    histories.value = updatedHistories;
  }

  async function syncPoll(forceDetails = false): Promise<void> {
    if (isRefreshing.value && !forceDetails) {
      return;
    }
    isRefreshing.value = true;
    try {
      const { slots: freshSlots, latencyMs: rtt } = await fetchSlots();
      slots.value = freshSlots;
      latencyMs.value = rtt;
      isOnline.value = true;
      lastSyncedAt.value = new Date().toISOString();
      reconcilePendingWithTelemetry(freshSlots);

      if (notice.value?.type === "error") {
        notice.value = null;
      }

      pollCycleCount += 1;
      const signature = buildSlotsSignature(freshSlots);
      const changed = signature !== lastSignature;
      lastSignature = signature;

      if (forceDetails || changed || pollCycleCount % 3 === 1 || commands.value.length === 0) {
        await refreshHistoriesAndCommands(freshSlots);
      }
    } catch (error) {
      isOnline.value = false;
      const msg = error instanceof Error ? error.message : "云端 API 连接异常";
      notice.value = { type: "error", message: `无法连接云端服务：${msg}` };
    } finally {
      isRefreshing.value = false;
    }
  }

  async function refreshAll(): Promise<void> {
    try {
      health.value = await fetchHealth();
    } catch {
      // 健康检查异常将在随后的 syncPoll 中统一呈现
    }
    await syncPoll(true);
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
      commands.value = [cmd, ...commands.value.filter((item) => item.cmd_id !== cmd.cmd_id)].slice(0, 15);

      if (cmd.status === "device_offline") {
        clearSlotPending(slot.slot_no);
        const deviceName = slot.device_id || "cabinet-01";
        notice.value = {
          type: "warning",
          message: `指令已记录，但设备 ${deviceName} 当前未连接 MQTT（请确认 Wokwi 仿真已启动）`,
        };
        await syncPoll(true);
        return;
      }

      if (notice.value?.type === "warning") {
        notice.value = null;
      }

      // 下行指令送达后密集回采两次，等待设备回传最新状态；超过 3.5 秒未收到回传则解除锁定
      const safetyTimer = setTimeout(() => {
        clearSlotPending(slot.slot_no);
      }, 3500);
      slotSafetyTimers.set(slot.slot_no, safetyTimer);

      scheduleFollowUpPoll(500);
      scheduleFollowUpPoll(1200);
    } catch (error) {
      clearSlotPending(slot.slot_no);
      const msg = error instanceof Error ? error.message : "指令下发失败";
      notice.value = { type: "error", message: `柜格控制指令失败：${msg}` };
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

  function toggleAutoRefresh(): void {
    autoRefresh.value = !autoRefresh.value;
    if (autoRefresh.value) {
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
  });

  onUnmounted(() => {
    stopPolling();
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
    commands,
    health,
    isOnline,
    latencyMs,
    lastSyncedAt,
    autoRefresh,
    isRefreshing,
    pendingSlots,
    notice,
    refreshAll,
    toggleSlot,
    toggleAutoRefresh,
    dismissNotice,
  };
}
