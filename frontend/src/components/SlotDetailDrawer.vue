<script setup lang="ts">
import { computed } from "vue";

import type { CabinetSlot, CommandAction, TelemetryPoint } from "../types/cabinet";
import {
  OCCUPIED_THRESHOLD_GRAMS,
  formatDateTime,
  formatGrams,
  formatRelativeAge,
  formatSlotTitle,
  isSlotOnline,
} from "../utils/formatters";
import PressureChart from "./PressureChart.vue";

const props = defineProps<{
  slot: CabinetSlot | null;
  history: readonly TelemetryPoint[];
  nowMs: number;
  isLoading: boolean;
  pendingAction?: CommandAction;
}>();

defineEmits<{
  close: [];
  toggle: [slot: CabinetSlot];
}>();

const visible = computed(() => props.slot !== null);
const online = computed(() =>
  props.slot ? isSlotOnline(props.slot.updated_at, props.nowMs) : false,
);
const reversedHistory = computed(() => [...props.history].reverse());
const isPending = computed(() => Boolean(props.pendingAction));
</script>

<template>
  <el-drawer
    :model-value="visible"
    size="620px"
    destroy-on-close
    @close="$emit('close')"
  >
    <template #header>
      <div v-if="slot" class="drawer-header">
        <div class="drawer-title">
          <span>{{ formatSlotTitle(slot.slot_no) }}</span>
          <el-tag :type="online ? 'success' : 'info'" effect="light" size="small" round>
            {{ online ? "在线" : "离线" }}
          </el-tag>
        </div>
        <el-button
          size="small"
          :type="slot.is_open ? 'warning' : 'primary'"
          :loading="isPending"
          @click="$emit('toggle', slot)"
        >
          {{ slot.is_open ? "关门" : "开门" }}
        </el-button>
      </div>
    </template>

    <div v-if="slot" class="drawer-content">
      <div class="metric-grid">
        <div class="metric-item">
          <span class="metric-label">柜门状态</span>
          <el-tag :type="slot.is_open ? 'warning' : 'success'" effect="plain">
            {{ slot.is_open ? "已开启" : "已关闭" }}
          </el-tag>
        </div>
        <div class="metric-item">
          <span class="metric-label">当前压力</span>
          <div class="metric-value-row">
            <span class="mono metric-num">{{ formatGrams(slot.pressure_grams) }} g</span>
            <el-tag :type="slot.is_occupied ? 'primary' : 'info'" effect="plain" size="small">
              {{ slot.is_occupied ? "有物" : "空置" }}
            </el-tag>
          </div>
        </div>
        <div class="metric-item">
          <span class="metric-label">采样时间</span>
          <span class="mono metric-time">{{ formatDateTime(slot.updated_at) }}</span>
          <span class="sub-text">{{ formatRelativeAge(slot.updated_at, nowMs) }}</span>
        </div>
      </div>

      <section class="drawer-section">
        <h3 class="section-title">历史压力曲线</h3>
        <PressureChart :points="history" />
      </section>

      <section class="drawer-section">
        <div class="section-header">
          <h3 class="section-title">历史记录</h3>
          <span class="sub-text">共 {{ reversedHistory.length }} 条</span>
        </div>

        <el-table
          v-loading="isLoading"
          :data="reversedHistory"
          size="small"
          max-height="300"
          empty-text="暂无历史记录"
        >
          <el-table-column label="采样时间" min-width="145">
            <template #default="{ row }">
              <span class="mono">{{ formatDateTime(row.recorded_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="压力值" min-width="100">
            <template #default="{ row }">
              <span class="mono">{{ formatGrams(row.pressure_grams) }} g</span>
            </template>
          </el-table-column>
          <el-table-column label="柜门状态" width="95">
            <template #default="{ row }">
              <el-tag :type="row.is_open ? 'warning' : 'success'" effect="plain" size="small">
                {{ row.is_open ? "已开启" : "已关闭" }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="物品" width="80">
            <template #default="{ row }">
              <el-tag
                :type="row.pressure_grams >= OCCUPIED_THRESHOLD_GRAMS ? 'primary' : 'info'"
                effect="plain"
                size="small"
              >
                {{ row.pressure_grams >= OCCUPIED_THRESHOLD_GRAMS ? "有物" : "空置" }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>
      </section>
    </div>
  </el-drawer>
</template>
