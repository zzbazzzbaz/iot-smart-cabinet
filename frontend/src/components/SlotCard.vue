<script setup lang="ts">
import { computed } from "vue";

import type { CabinetSlot, CommandAction, TelemetryPoint } from "../types/cabinet";
import {
  calcLoadPercent,
  formatGrams,
  formatSlotTitle,
  formatTime,
} from "../utils/formatters";
import PressureSparkline from "./PressureSparkline.vue";

const props = defineProps<{
  slot: CabinetSlot;
  history: readonly TelemetryPoint[];
  pendingAction?: CommandAction;
}>();

defineEmits<{
  toggle: [slot: CabinetSlot];
}>();

const slotTitle = computed(() => formatSlotTitle(props.slot.slot_no));
const loadPercent = computed(() => calcLoadPercent(props.slot.pressure_grams));
const formattedGrams = computed(() => formatGrams(props.slot.pressure_grams));
const updatedLabel = computed(() => formatTime(props.slot.updated_at));
const isPending = computed(() => Boolean(props.pendingAction));

const actionButtonText = computed(() => {
  if (props.pendingAction === "open") {
    return "正在开启…";
  }
  if (props.pendingAction === "close") {
    return "正在关锁…";
  }
  return props.slot.is_open ? "关闭柜门" : "开启柜门";
});
</script>

<template>
  <article
    class="slot-card"
    :class="{
      'slot-card--open': slot.is_open,
      'slot-card--pending': isPending,
    }"
  >
    <div class="slot-card__header">
      <div class="slot-title-group">
        <span class="slot-index mono">{{ slotTitle }}</span>
        <span class="badge" :class="slot.is_open ? 'badge--open' : 'badge--closed'">
          {{ slot.is_open ? "已开启" : "已关锁" }}
        </span>
      </div>
      <span class="badge" :class="slot.is_occupied ? 'badge--occupied' : 'badge--empty'">
        {{ slot.is_occupied ? "有物" : "空置" }}
      </span>
    </div>

    <div class="slot-metric">
      <div class="metric-row">
        <span class="metric-value mono">{{ formattedGrams }}</span>
        <span class="metric-unit">g</span>
      </div>
      <div class="load-track" aria-hidden="true">
        <div
          class="load-fill"
          :class="slot.is_occupied ? 'load-fill--occupied' : 'load-fill--empty'"
          :style="{ width: `${loadPercent}%` }"
        ></div>
      </div>
      <div class="metric-subrow">
        <span class="mono">ADC {{ slot.pressure_raw }} / 4095</span>
        <span class="mono">负载 {{ loadPercent }}%</span>
      </div>
    </div>

    <PressureSparkline
      :points="history"
      :accent-tone="slot.is_occupied ? 'occupied' : 'default'"
    />

    <div class="slot-card__footer">
      <span class="slot-updated mono">更新于 {{ updatedLabel }}</span>
      <button
        type="button"
        class="action-btn"
        :class="slot.is_open ? 'action-btn--close' : 'action-btn--open'"
        :disabled="isPending"
        @click="$emit('toggle', slot)"
      >
        {{ actionButtonText }}
      </button>
    </div>
  </article>
</template>
