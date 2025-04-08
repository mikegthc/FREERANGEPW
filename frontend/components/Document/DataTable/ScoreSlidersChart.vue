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
    required: true
  },
  sliderFields: {
    type: Array,
    required: true
  }
})

const labels = props.sliderFields.map((field) => field.label) // Extract labels from the sliderFields prop
const colors = props.sliderFields.map((field) => field.chartColor) // Extract colors from the sliderFields prop

// Compute the chart data reactively based on the input prop
const computedChartData = computed(() => ({
  labels: labels, // Labels for the chart
  datasets: [
    {
      label: 'Score Distribution', // Dataset label
      data: Object.values(props.chartData), // Use reactive input data
      backgroundColor: colors, // Colors for each segment
      hoverBackgroundColor: colors, // Colors on hover,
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
