<script setup lang="ts">
import CabinetHeader from "./components/CabinetHeader.vue";
import SlotDetailDrawer from "./components/SlotDetailDrawer.vue";
import SlotListTable from "./components/SlotListTable.vue";
import { useCabinetDashboard } from "./composables/useCabinetDashboard";

const {
  slots,
  onlineSlotCount,
  autoRefresh,
  isRefreshing,
  isDetailLoading,
  pendingSlots,
  notice,
  nowMs,
  selectedSlot,
  selectedHistory,
  refreshAll,
  openSlotDetail,
  closeSlotDetail,
  toggleSlot,
  setAutoRefresh,
  dismissNotice,
} = useCabinetDashboard();
</script>

<template>
  <main class="page-shell">
    <CabinetHeader
      :online-slot-count="onlineSlotCount"
      :total-slot-count="slots.length"
      :auto-refresh="autoRefresh"
      :is-refreshing="isRefreshing"
      @update-auto-refresh="setAutoRefresh"
      @refresh="refreshAll"
    />

    <el-alert
      v-if="notice"
      :title="notice.message"
      :type="notice.type"
      show-icon
      closable
      @close="dismissNotice"
    />

    <SlotListTable
      v-if="slots.length > 0"
      :slots="slots"
      :now-ms="nowMs"
      :pending-slots="pendingSlots"
      @select="openSlotDetail"
      @toggle="toggleSlot"
    />

    <el-card v-else shadow="never" class="list-card">
      <el-skeleton :rows="4" animated />
    </el-card>

    <SlotDetailDrawer
      :slot="selectedSlot"
      :history="selectedHistory"
      :now-ms="nowMs"
      :is-loading="isDetailLoading"
      :pending-action="selectedSlot ? pendingSlots[selectedSlot.slot_no] : undefined"
      @close="closeSlotDetail"
      @toggle="toggleSlot"
    />
  </main>
</template>
