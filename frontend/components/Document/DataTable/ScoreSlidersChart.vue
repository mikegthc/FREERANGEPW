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
import ChartDataLabels from 'chartjs-plugin-datalabels'

ChartJS.register(
  Title,
  Tooltip,
  Legend,
  ArcElement,
  CategoryScale,
  ChartDataLabels
)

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
      backgroundColor: ['#ec4899', '#fb923c', '#0ea5e9'], // Colors for each segment
      hoverBackgroundColor: ['#ec4899', '#fb923c', '#0ea5e9'], // Colors on hover,
      datalabels: {
        anchor: 'center',
        color: '#fff',
        font: {
          size: 14,
          weight: '600'
        }
      }
    }
  ]
}))

// Define the chart options
const chartOptions = {
  responsive: true, // Make the chart responsive
  plugins: {
    legend: {
      display: false, // Show the legend
      position: 'top' // Position of the legend
    },
    tooltip: {
      enabled: true // Enable tooltips
    }
  }
}
</script>
