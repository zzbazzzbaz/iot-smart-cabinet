<script setup lang="ts">
import { computed, useId } from "vue";

import type { TelemetryPoint } from "../types/cabinet";
import { buildSparklineGeometry, formatGrams } from "../utils/formatters";

const props = defineProps<{
  points: readonly TelemetryPoint[];
  accentTone?: "default" | "occupied";
}>();

const SVG_WIDTH = 240;
const SVG_HEIGHT = 64;
const gradientId = `spark-${useId()}`;

const geometry = computed(() => buildSparklineGeometry(props.points, SVG_WIDTH, SVG_HEIGHT));
const strokeColor = computed(() => (props.accentTone === "occupied" ? "#0D9488" : "#3B82F6"));
</script>

<template>
  <div class="sparkline-box">
    <div class="sparkline-meta">
      <span class="sparkline-label">近期压力趋势</span>
      <span v-if="points.length > 0" class="sparkline-stats mono">
        峰值 {{ formatGrams(geometry.peakGrams) }} g · {{ points.length }} 点
      </span>
      <span v-else class="sparkline-stats">暂无历史数据</span>
    </div>

    <div class="sparkline-canvas">
      <svg
        v-if="points.length > 0"
        class="sparkline-svg"
        :viewBox="`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`"
        preserveAspectRatio="none"
        role="img"
        aria-label="压力传感器历史趋势图"
      >
        <defs>
          <linearGradient :id="gradientId" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" :stop-color="strokeColor" stop-opacity="0.24" />
            <stop offset="100%" :stop-color="strokeColor" stop-opacity="0.02" />
          </linearGradient>
        </defs>
        <path :d="geometry.areaPath" :fill="`url(#${gradientId})`" />
        <path
          :d="geometry.linePath"
          fill="none"
          :stroke="strokeColor"
          stroke-width="2.2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <circle
          v-if="geometry.latestPoint"
          :cx="geometry.latestPoint.x"
          :cy="geometry.latestPoint.y"
          r="3.2"
          :fill="strokeColor"
          stroke="#FFFFFF"
          stroke-width="1.5"
        />
      </svg>
      <div v-else class="sparkline-empty">等待设备上报压力采样</div>
    </div>
  </div>
</template>
