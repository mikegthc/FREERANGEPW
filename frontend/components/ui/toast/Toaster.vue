<script setup lang="ts">
import { isVNode } from 'vue'
import {
  IconAlertTriangleFilled,
  IconCircleCheckFilled,
  IconInfoCircleFilled
} from '@tabler/icons-vue'
import {
  Toast,
  ToastClose,
  ToastDescription,
  ToastProvider,
  ToastTitle,
  ToastViewport
} from '.'
import { useToast } from './use-toast'

const { toasts } = useToast()
</script>

<template>
  <ToastProvider>
    <Toast
      v-for="toast in toasts"
      :key="toast.id"
      v-bind="toast">
      <div class="flex items-center gap-3">
        <!-- Leading icon -->
        <div class="flex items-center shrink-0">
          <IconCircleCheckFilled
            v-if="toast.variant === 'success'"
            class="h-4 w-4 text-white dark:text-emerald-300" />
          <IconAlertTriangleFilled
            v-else-if="toast.variant === 'destructive'"
            class="h-4 w-4 text-white dark:text-red-300" />
          <IconInfoCircleFilled
            v-else
            class="h-4 w-4 text-white dark:text-zinc-300" />
        </div>

        <!-- Content -->
        <div class="grid gap-1 flex-1">
          <ToastTitle v-if="toast.title">
            {{ toast.title }}
          </ToastTitle>
          <template v-if="toast.description">
            <ToastDescription v-if="isVNode(toast.description)">
              <component :is="toast.description" />
            </ToastDescription>
            <ToastDescription v-else>
              {{ toast.description }}
            </ToastDescription>
          </template>
        </div>

        <!-- Close button -->
        <ToastClose />
      </div>

      <!-- Optional action slot (e.g. Undo button) -->
      <component :is="toast.action" />
    </Toast>
    <ToastViewport />
  </ToastProvider>
</template>
