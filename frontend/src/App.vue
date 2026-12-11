<script setup lang="ts">
import CabinetHeader from "./components/CabinetHeader.vue";
import CommandLogTable from "./components/CommandLogTable.vue";
import SlotCard from "./components/SlotCard.vue";
import { useCabinetDashboard } from "./composables/useCabinetDashboard";

const {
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
} = useCabinetDashboard();
</script>

<template>
  <main class="dashboard-shell">
    <CabinetHeader
      :health="health"
      :is-online="isOnline"
      :latency-ms="latencyMs"
      :last-synced-at="lastSyncedAt"
      :auto-refresh="autoRefresh"
      :is-refreshing="isRefreshing"
      @toggle-auto-refresh="toggleAutoRefresh"
      @refresh="refreshAll"
    />

    <div v-if="notice" class="notice-banner" :class="`notice-banner--${notice.type}`" role="status">
      <span>{{ notice.message }}</span>
      <button type="button" class="notice-close" aria-label="关闭提示" @click="dismissNotice">✕</button>
    </div>

    <section v-if="slots.length > 0" class="slots-grid" aria-label="储物柜实时状态">
      <SlotCard
        v-for="slot in slots"
        :key="slot.slot_no"
        :slot="slot"
        :history="histories[slot.slot_no] ?? []"
        :pending-action="pendingSlots[slot.slot_no]"
        @toggle="toggleSlot"
      />
    </section>

    <section v-else class="slots-loading">
      正在连接阿里云 FC 3.0 读取柜格状态…
    </section>

    <CommandLogTable :commands="commands" />
  </main>
</template>
