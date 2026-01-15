export function usePolling<T>(
  pollFn: () => Promise<T>,
  intervalMs = 2000,
  options?: {
    immediate?: boolean
    stopWhen?: (data: T) => boolean
  }
) {
  const data = ref<T | null>(null)
  const error = ref<Error | null>(null)
  const isPolling = ref(false)

  let timer: ReturnType<typeof setTimeout> | null = null
  let stopped = false

  const stop = () => {
    stopped = true
    isPolling.value = false
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  const poll = async () => {
    if (stopped) return

    try {
      const result = await pollFn()
      data.value = result
      error.value = null

      if (options?.stopWhen?.(result)) {
        stop()
        return
      }
    } catch (err) {
      error.value = err as Error
    }

    timer = setTimeout(poll, intervalMs)
  }

  const start = () => {
    if (isPolling.value) return
    stopped = false
    isPolling.value = true
    poll()
  }

  if (options?.immediate) {
    start()
  }

  onUnmounted(stop)

  return {
    data,
    error,
    isPolling,
    start,
    stop
  }
}
