import { defineStore } from 'pinia'
import throttle from 'lodash-es/throttle'
import { BlockSyncService } from '~/services/blockSyncService'
import { useContentStore } from '~/store/content'

export enum BlockOperation {
  CREATE = 'create',
  UPDATE = 'update',
  DELETE = 'delete'
}

interface QueuedOperation {
  id: string
  operation: BlockOperation
  blockId: string | number
  data?: any
}

export const useBlockSyncQueueStore = defineStore('blockSyncQueue', () => {
  const queue = ref<QueuedOperation[]>([])
  const processing = ref(false)
  const contentStore = useContentStore()

  function enqueue(op: QueuedOperation) {
    // Deduplicate same-type operation per block, keep latest
    queue.value = queue.value.filter(
      (q) => !(q.operation === op.operation && q.blockId === op.blockId)
    )
    queue.value.push(op)
    processQueueThrottled()
  }

  async function processQueue() {
    console.log(queue.value)
    if (processing.value || queue.value.length === 0) return
    const documentId = contentStore.document?.id
    if (!documentId) return

    processing.value = true
    const ops = queue.value.splice(0, queue.value.length)

    try {
      for (const op of ops) {
        await BlockSyncService.syncOperation(
          documentId,
          op.operation,
          op.blockId,
          op.data
        )
      }
    } catch (e) {
      console.error('Block sync queue error:', e)
      // On failure, re-queue remaining ops (best-effort)
      queue.value.unshift(...ops)
    } finally {
      processing.value = false
    }
  }

  const processQueueThrottled = throttle(processQueue, 500, {
    leading: false,
    trailing: true
  })

  return { queue, processing, enqueue, processQueue, processQueueThrottled }
})
