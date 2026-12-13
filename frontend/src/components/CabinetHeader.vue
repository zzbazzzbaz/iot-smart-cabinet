<script setup lang="ts">
import { Box, Refresh } from "@element-plus/icons-vue";
import { computed } from "vue";

const props = defineProps<{
  onlineSlotCount: number;
  totalSlotCount: number;
  autoRefresh: boolean;
  isRefreshing: boolean;
}>();

defineEmits<{
  updateAutoRefresh: [enabled: boolean];
  refresh: [];
}>();

const hasOnlineSlot = computed(() => props.onlineSlotCount > 0);
</script>

<template>
  <header class="page-header">
    <div class="header-title">
      <el-icon class="title-icon" :size="22"><Box /></el-icon>
      <h1>智能储物柜</h1>
      <el-tag :type="hasOnlineSlot ? 'success' : 'info'" effect="light" round>
        在线 {{ onlineSlotCount }} / {{ totalSlotCount }}
      </el-tag>
    </div>

    <div class="header-controls">
      <div class="auto-refresh-toggle">
        <span class="control-label">自动刷新</span>
        <el-switch
          :model-value="autoRefresh"
          size="small"
          @update:model-value="(val: string | number | boolean) => $emit('updateAutoRefresh', Boolean(val))"
        />
      </div>
      <el-button
        :icon="Refresh"
        :loading="isRefreshing"
        @click="$emit('refresh')"
      >
        刷新
      </el-button>
    </div>
  </header>
</template>
