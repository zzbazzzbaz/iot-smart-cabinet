<script setup lang="ts">
import type { CabinetSlot, CommandAction } from "../types/cabinet";
import {
  formatDateTime,
  formatGrams,
  formatRelativeAge,
  formatSlotTitle,
  isSlotOnline,
} from "../utils/formatters";

const props = defineProps<{
  slots: readonly CabinetSlot[];
  nowMs: number;
  pendingSlots: Record<number, CommandAction | undefined>;
}>();

defineEmits<{
  select: [slotNo: number];
  toggle: [slot: CabinetSlot];
}>();

function isPending(slotNo: number): boolean {
  return Boolean(props.pendingSlots[slotNo]);
}
</script>

<template>
  <el-card shadow="never" class="list-card">
    <el-table
      :data="[...slots]"
      row-key="slot_no"
      class="cabinet-table"
      @row-click="(row: CabinetSlot) => $emit('select', row.slot_no)"
    >
      <el-table-column label="柜格" min-width="110">
        <template #default="{ row }">
          <span class="slot-label">{{ formatSlotTitle(row.slot_no) }}</span>
        </template>
      </el-table-column>

      <el-table-column label="在线状态" min-width="130">
        <template #default="{ row }">
          <div class="status-cell">
            <el-tag
              :type="isSlotOnline(row.updated_at, nowMs) ? 'success' : 'info'"
              effect="light"
              size="small"
              round
            >
              {{ isSlotOnline(row.updated_at, nowMs) ? "在线" : "离线" }}
            </el-tag>
            <span class="sub-text">{{ formatRelativeAge(row.updated_at, nowMs) }}</span>
          </div>
        </template>
      </el-table-column>

      <el-table-column label="柜门状态" min-width="110">
        <template #default="{ row }">
          <el-tag :type="row.is_open ? 'warning' : 'success'" effect="plain" size="small">
            {{ row.is_open ? "已开启" : "已关闭" }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="物品状态" min-width="100">
        <template #default="{ row }">
          <el-tag :type="row.is_occupied ? 'primary' : 'info'" effect="plain" size="small">
            {{ row.is_occupied ? "有物" : "空置" }}
          </el-tag>
        </template>
      </el-table-column>

      <el-table-column label="当前压力" min-width="120">
        <template #default="{ row }">
          <span class="mono weight-text">{{ formatGrams(row.pressure_grams) }} g</span>
        </template>
      </el-table-column>

      <el-table-column label="采样时间" min-width="150">
        <template #default="{ row }">
          <span class="mono time-text">{{ formatDateTime(row.updated_at) }}</span>
        </template>
      </el-table-column>

      <el-table-column label="操作" width="170" align="right">
        <template #default="{ row }">
          <div class="row-actions" @click.stop>
            <el-button link type="primary" @click="$emit('select', row.slot_no)">
              详情
            </el-button>
            <el-button
              size="small"
              :type="row.is_open ? 'warning' : 'primary'"
              plain
              :loading="isPending(row.slot_no)"
              @click="$emit('toggle', row)"
            >
              {{ row.is_open ? "关门" : "开门" }}
            </el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
