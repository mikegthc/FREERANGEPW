<template>
  <Doughnut
    :data="computedChartData"
    :options="chartOptions"
    class="w-full h-[280px]" />
</template>

<script lang="ts" setup>
import { Doughnut } from 'vue-chartjs'
import {
  Chart as ChartJS,
  Title,
  Tooltip,
  Legend,
  ArcElement,
  CategoryScale
} from 'chart.js'
ChartJS.register(Title, Tooltip, Legend, ArcElement, CategoryScale)

// Define props to accept the input object
const props = defineProps({
  chartData: {
    type: Object,
    required: true,
    default: () => ({ kd: 34, volume: 33, gap: 33 }) // Default values
  }
})

// Compute the chart data reactively based on the input prop
const computedChartData = computed(() => ({
  labels: ['KD', 'Volume', 'Gap'], // Labels for the chart
  datasets: [
    {
      label: 'Score Distribution', // Dataset label
      data: [props.chartData.kd, props.chartData.volume, props.chartData.gap], // Use reactive input data
      backgroundColor: ['#30c55e', '#ef4444', '#3b82f6'], // Colors for each segment
      hoverBackgroundColor: ['#30c55e', '#ef4444', '#3b82f6'] // Colors on hover
    }
  ]
}))

// Define the chart options
const chartOptions = {
  responsive: true, // Make the chart responsive
  plugins: {
    legend: {
      display: true, // Show the legend
      position: 'top' // Position of the legend
    },
    tooltip: {
      enabled: true // Enable tooltips
    }
  }
}
</script>
