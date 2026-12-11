<script setup lang="ts">
import { computed } from "vue";

import type { HealthStatus } from "../types/cabinet";
import { formatTime } from "../utils/formatters";

const props = defineProps<{
  health: HealthStatus | null;
  isOnline: boolean;
  latencyMs: number | null;
  lastSyncedAt: string | null;
  autoRefresh: boolean;
  isRefreshing: boolean;
}>();

defineEmits<{
  toggleAutoRefresh: [];
  refresh: [];
}>();

const deviceId = computed(() => props.health?.device_id ?? "cabinet-01");
const syncTimeLabel = computed(() => (props.lastSyncedAt ? formatTime(props.lastSyncedAt) : "--:--:--"));
</script>

<template>
  <header class="console-header">
    <div class="header-brand">
      <div class="brand-badge" aria-hidden="true">
        <span class="brand-grid"></span>
      </div>
      <div>
        <h1 class="brand-title">智能储物柜物联控制台</h1>
        <p class="brand-subtitle">ESP32 · EMQX Cloud Serverless · Aliyun FC 3.0 · PostgreSQL</p>
      </div>
    </div>

    <div class="header-telemetry">
      <div class="status-pill" :class="isOnline ? 'status-pill--ok' : 'status-pill--offline'">
        <span class="status-dot" :class="{ 'status-dot--pulse': isOnline }"></span>
        <span>{{ isOnline ? "云端在线" : "连接断开" }}</span>
      </div>

      <div class="meta-pill" title="目标物联网设备客户端 ID">
        <span class="meta-label">设备</span>
        <span class="meta-value mono">{{ deviceId }}</span>
      </div>

      <div class="meta-pill" title="最近一次 Serverless API 往返耗时（用于观察冷启动与热实例延迟）">
        <span class="meta-label">RTT</span>
        <span class="meta-value mono">{{ latencyMs !== null ? `${latencyMs} ms` : "--" }}</span>
      </div>

      <div class="meta-pill">
        <span class="meta-label">同步</span>
        <span class="meta-value mono">{{ syncTimeLabel }}</span>
      </div>

      <div class="header-actions">
        <button
          type="button"
          class="btn btn-secondary"
          :class="{ 'btn-secondary--active': autoRefresh }"
          @click="$emit('toggleAutoRefresh')"
        >
          {{ autoRefresh ? "自动同步：开" : "自动同步：关" }}
        </button>
        <button type="button" class="btn btn-primary" :disabled="isRefreshing" @click="$emit('refresh')">
          {{ isRefreshing ? "同步中…" : "立即刷新" }}
        </button>
      </div>
    </div>
  </header>
</template>
