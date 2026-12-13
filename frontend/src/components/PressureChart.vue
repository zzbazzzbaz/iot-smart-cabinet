<script setup lang="ts">
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { nextTick, onMounted, onUnmounted, ref, watch } from "vue";

import type { TelemetryPoint } from "../types/cabinet";
import { formatDateTime, formatGrams, formatTime } from "../utils/formatters";

echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);

const props = defineProps<{
  points: readonly TelemetryPoint[];
}>();

const chartEl = ref<HTMLDivElement | null>(null);
let chartInstance: echarts.ECharts | null = null;
let resizeObserver: ResizeObserver | null = null;

function buildOption(points: readonly TelemetryPoint[]): echarts.EChartsCoreOption {
  const firstDay = points.length > 0 ? points[0].recorded_at.slice(0, 10) : "";
  const isMultiDay = points.some((p) => p.recorded_at.slice(0, 10) !== firstDay);
  const labels = points.map((p) =>
    isMultiDay ? formatDateTime(p.recorded_at) : formatTime(p.recorded_at),
  );

  return {
    animationDuration: 260,
    grid: { top: 20, right: 20, bottom: 28, left: 52 },
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const list = Array.isArray(params) ? params : [params];
        const first = list[0] as { dataIndex?: number } | undefined;
        const point = first?.dataIndex !== undefined ? points[first.dataIndex] : undefined;
        if (!point) {
          return "";
        }
        const doorText = point.is_open ? "已开启" : "已关闭";
        return [
          `<div>${formatDateTime(point.recorded_at)}</div>`,
          `<div>压力：<b>${formatGrams(point.pressure_grams)} g</b></div>`,
          `<div>柜门：${doorText}</div>`,
        ].join("");
      },
    },
    xAxis: {
      type: "category",
      data: labels,
      boundaryGap: false,
      axisLine: { lineStyle: { color: "#dcdfe6" } },
      axisLabel: { color: "#909399", fontSize: 11 },
    },
    yAxis: {
      type: "value",
      min: 0,
      axisLabel: { color: "#909399", fontSize: 11, formatter: "{value} g" },
      splitLine: { lineStyle: { color: "#ebeef5", type: "dashed" } },
    },
    series: [
      {
        name: "压力",
        type: "line",
        smooth: true,
        symbolSize: 6,
        lineStyle: { width: 2.5, color: "#409eff" },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "rgba(64, 158, 255, 0.25)" },
            { offset: 1, color: "rgba(64, 158, 255, 0.02)" },
          ]),
        },
        data: points.map((p) => ({
          value: Number(p.pressure_grams.toFixed(1)),
          itemStyle: { color: p.is_open ? "#e6a23c" : "#409eff" },
        })),
      },
    ],
  };
}

function renderChart(): void {
  if (!chartEl.value || props.points.length === 0) {
    return;
  }
  if (!chartInstance) {
    chartInstance = echarts.init(chartEl.value);
  }
  chartInstance.setOption(buildOption(props.points), true);
}

function handleResize(): void {
  chartInstance?.resize();
}

onMounted(async () => {
  await nextTick();
  renderChart();
  if (typeof ResizeObserver !== "undefined" && chartEl.value) {
    resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(chartEl.value);
  }
  window.addEventListener("resize", handleResize);
});

watch(
  () => props.points,
  async (nextPoints) => {
    if (nextPoints.length === 0) {
      chartInstance?.dispose();
      chartInstance = null;
      return;
    }
    await nextTick();
    renderChart();
  },
  { deep: true },
);

onUnmounted(() => {
  window.removeEventListener("resize", handleResize);
  resizeObserver?.disconnect();
  chartInstance?.dispose();
  chartInstance = null;
});
</script>

<template>
  <div class="chart-wrapper">
    <div v-if="points.length > 0" ref="chartEl" class="echarts-container"></div>
    <el-empty v-else description="暂无历史压力数据" :image-size="64" />
  </div>
</template>
