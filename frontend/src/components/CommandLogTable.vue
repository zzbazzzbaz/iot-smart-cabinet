<script setup lang="ts">
import type { CommandLog, CommandStatus } from "../types/cabinet";
import { formatSlotTitle, formatTime } from "../utils/formatters";

defineProps<{
  commands: readonly CommandLog[];
}>();

const STATUS_META: Record<CommandStatus, { label: string; className: string }> = {
  sent: { label: "已送达设备", className: "status-tag--sent" },
  device_offline: { label: "设备离线", className: "status-tag--offline" },
  failed: { label: "下发失败", className: "status-tag--failed" },
};

function getStatusMeta(status: CommandStatus) {
  return STATUS_META[status] ?? { label: status, className: "status-tag--offline" };
}
</script>

<template>
  <section class="audit-panel">
    <div class="audit-panel__header">
      <h2 class="audit-panel__title">控制指令审计日志</h2>
      <span class="audit-count mono">最近 {{ commands.length }} 条</span>
    </div>

    <div v-if="commands.length === 0" class="audit-empty">
      暂无开关门指令记录，点击上方任意柜格按钮即可测试端到端控制闭环。
    </div>

    <div v-else class="table-wrap">
      <table class="audit-table">
        <thead>
          <tr>
            <th>时间</th>
            <th>柜格</th>
            <th>指令动作</th>
            <th>来源</th>
            <th>投递状态</th>
            <th>指令 ID</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in commands" :key="item.cmd_id">
            <td class="mono">{{ formatTime(item.created_at) }}</td>
            <td class="mono">{{ formatSlotTitle(item.slot_no) }}</td>
            <td>
              <span class="action-chip" :class="item.action === 'open' ? 'action-chip--open' : 'action-chip--close'">
                {{ item.action === "open" ? "开门" : "关门" }}
              </span>
            </td>
            <td>
              <span class="source-chip mono">{{ item.source }}</span>
            </td>
            <td>
              <span class="status-tag" :class="getStatusMeta(item.status).className">
                {{ getStatusMeta(item.status).label }}
              </span>
            </td>
            <td class="mono muted">{{ item.cmd_id.slice(0, 8) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
