<template>
  <div class="p-4">
    <h1 class="text-2xl font-bold mb-6">System Monitoring Dashboard</h1>

    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <!-- Active Tasks Section -->
      <div class="color-bg rounded-lg shadow p-6">
        <div class="flex justify-between items-center mb-4">
          <h2 class="text-xl font-semibold">
            Active Tasks ({{ activeTasks.length }})
          </h2>
          <button
            @click="refreshData"
            class="px-3 py-1 bg-blue-500 text-white rounded hover:bg-blue-600">
            Refresh
          </button>
        </div>

        <div
          v-if="loading.active"
          class="flex justify-center py-4">
          <div
            class="animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-blue-500"></div>
        </div>

        <div
          v-else-if="activeTasks.length === 0"
          class="py-4 text-center text-gray-500">
          No active tasks found
        </div>

        <div
          v-else
          class="overflow-auto max-h-[500px]">
          <table class="min-w-full divide-y divide-gray-200">
            <thead>
              <tr>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Brief ID
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Task
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Started
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Progress
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-200">
              <tr
                v-for="task in activeTasks"
                :key="task.brief_id"
                class="hover:bg-gray-50">
                <td class="px-3 py-2 whitespace-nowrap">{{ task.brief_id }}</td>
                <td class="px-3 py-2 whitespace-nowrap">
                  {{ task.current_task || 'Unknown' }}
                </td>
                <td class="px-3 py-2 whitespace-nowrap">
                  {{ formatTime(task.started_at) }}
                </td>
                <td class="px-3 py-2 whitespace-nowrap">
                  <div class="w-full bg-gray-200 rounded-full h-2.5">
                    <div
                      class="bg-blue-600 h-2.5 rounded-full"
                      :style="`width: ${task.progress}%`"></div>
                  </div>
                  <span class="text-xs">{{ Math.round(task.progress) }}%</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Stuck Tasks Section -->
      <div class="color-bg rounded-lg shadow p-6">
        <div class="flex justify-between items-center mb-4">
          <h2 class="text-xl font-semibold">
            Stuck Tasks ({{ stuckTasks.length }})
          </h2>
          <button
            @click="refreshData"
            class="px-3 py-1 bg-blue-500 text-white rounded hover:bg-blue-600">
            Refresh
          </button>
        </div>

        <div
          v-if="loading.stuck"
          class="flex justify-center py-4">
          <div
            class="animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-blue-500"></div>
        </div>

        <div
          v-else-if="stuckTasks.length === 0"
          class="py-4 text-center text-gray-500">
          No stuck tasks found (that's good!)
        </div>

        <div
          v-else
          class="overflow-auto max-h-[500px]">
          <table class="min-w-full divide-y divide-gray-200">
            <thead>
              <tr>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Brief ID
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Task
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Runtime
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Progress
                </th>
                <th
                  class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-200">
              <tr
                v-for="task in stuckTasks"
                :key="task.brief_id"
                class="hover:bg-gray-50">
                <td class="px-3 py-2 whitespace-nowrap">{{ task.brief_id }}</td>
                <td class="px-3 py-2 whitespace-nowrap">
                  {{ task.current_task || 'Unknown' }}
                </td>
                <td class="px-3 py-2 whitespace-nowrap">
                  {{ Math.round(task.runtime_minutes) }} minutes
                </td>
                <td class="px-3 py-2 whitespace-nowrap">
                  <div class="w-full bg-gray-200 rounded-full h-2.5">
                    <div
                      class="bg-yellow-500 h-2.5 rounded-full"
                      :style="`width: ${task.progress}%`"></div>
                  </div>
                  <span class="text-xs">{{ Math.round(task.progress) }}%</span>
                </td>
                <td class="px-3 py-2 whitespace-nowrap">
                  <button
                    @click="resetTask(task.brief_id)"
                    :disabled="resetting[task.brief_id]"
                    class="px-2 py-1 text-sm bg-red-500 text-white rounded hover:bg-red-600 disabled:opacity-50">
                    {{ resetting[task.brief_id] ? 'Resetting...' : 'Reset' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'

// Define middleware
definePageMeta({
  middleware: ['auth']
})

// Data refs
const activeTasks = ref([])
const stuckTasks = ref([])
const loading = ref({
  active: true,
  stuck: true
})
const resetting = ref({})

// Methods
const fetchActiveTasks = async () => {
  loading.value.active = true
  try {
    const response = await fetch('/api/monitoring/tasks/active')
    if (!response.ok) throw new Error('Failed to fetch active tasks')
    activeTasks.value = await response.json()
  } catch (error) {
    console.error('Error fetching active tasks:', error)
  } finally {
    loading.value.active = false
  }
}

const fetchStuckTasks = async () => {
  loading.value.stuck = true
  try {
    const response = await fetch('/api/monitoring/tasks/stuck')
    if (!response.ok) throw new Error('Failed to fetch stuck tasks')
    stuckTasks.value = await response.json()
  } catch (error) {
    console.error('Error fetching stuck tasks:', error)
  } finally {
    loading.value.stuck = false
  }
}

const resetTask = async (briefId) => {
  resetting.value[briefId] = true
  try {
    const response = await fetch(`/api/monitoring/tasks/${briefId}/reset`, {
      method: 'POST'
    })
    if (!response.ok) throw new Error(`Failed to reset task ${briefId}`)
    const result = await response.json()

    // Show success message
    alert(`Task reset successfully: ${result.message}`)

    // Refresh data after reset
    await refreshData()
  } catch (error) {
    console.error(`Error resetting task ${briefId}:`, error)
    alert(`Error resetting task: ${error.message}`)
  } finally {
    resetting.value[briefId] = false
  }
}

const refreshData = async () => {
  await Promise.all([fetchActiveTasks(), fetchStuckTasks()])
}

const formatTime = (timeString) => {
  if (!timeString) return 'Unknown'

  try {
    const date = new Date(timeString)
    return date.toLocaleString()
  } catch (e) {
    return timeString
  }
}

// Lifecycle hooks
onMounted(async () => {
  await refreshData()

  // Set up auto-refresh every 15 seconds
  const intervalId = setInterval(refreshData, 15000)

  // Clean up interval on component unmount
  onUnmounted(() => {
    clearInterval(intervalId)
  })
})
</script>
