import { defineStore } from 'pinia'
import throttle from 'lodash-es/throttle'
import { BlockSyncService } from '~/services/blockSyncService'
import { useContentStore } from '~/store/content'

export enum BlockOperation {
  CREATE = 'create',
  UPDATE = 'update',
  DELETE = 'delete',
  RESTORE = 'restore',
  BULK_DELETE = 'bulk_delete',
  BULK_RESTORE = 'bulk_restore',
  BULK_CREATE = 'bulk_create'
}

interface QueuedOperation {
  id: string
  operation: BlockOperation
  blockId: string | number
  data?: any
  blockIds?: Array<string | number>
  blocks?: Array<{ tempId: string; data: any }>
}

export const useBlockSyncQueueStore = defineStore('blockSyncQueue', () => {
  const queue = ref<QueuedOperation[]>([])
  const processing = ref(false)
  const contentStore = useContentStore()

  function enqueue(op: QueuedOperation) {
    // Deduplicate same-type operation per block, keep latest
    if (
      op.operation === BlockOperation.BULK_DELETE ||
      op.operation === BlockOperation.BULK_RESTORE ||
      op.operation === BlockOperation.BULK_CREATE
    ) {
      // For bulk operations, dedupe by our generated id only
      queue.value = queue.value.filter((q) => q.id !== op.id)
    } else {
      queue.value = queue.value.filter(
        (q) => !(q.operation === op.operation && q.blockId === op.blockId)
      )
    }
    queue.value.push(op)
    console.log('queue', ...queue.value, queue.value.length)
    processQueueThrottled()
  }

  async function processQueue() {
    if (processing.value || queue.value.length === 0) return
    const documentId = contentStore.document?.id
    if (!documentId) return

    processing.value = true
    const ops = queue.value.splice(0, queue.value.length)
    const failedOps: QueuedOperation[] = []

    for (const op of ops) {
      try {
        if (
          op.operation === BlockOperation.BULK_DELETE &&
          op.blockIds &&
          op.blockIds.length
        ) {
          await BlockSyncService.bulkDeleteBlocks(documentId, op.blockIds)
          continue
        }
        if (
          op.operation === BlockOperation.BULK_RESTORE &&
          op.blockIds &&
          op.blockIds.length
        ) {
          await BlockSyncService.bulkRestoreBlocks(documentId, op.blockIds)
          continue
        }
        if (
          op.operation === BlockOperation.BULK_CREATE &&
          op.blocks &&
          op.blocks.length
        ) {
          console.log('bulk create', op.blocks)
          //await BlockSyncService.bulkCreateBlocks(documentId, op.blocks)
          continue
        }

        await BlockSyncService.syncOperation(
          documentId,
          op.operation,
          op.blockId,
          op.data
        )
      } catch (e: any) {
        const is404 =
          e?.status === 404 ||
          e?.statusCode === 404 ||
          e?.response?.status === 404

        if (is404) {
          console.warn(
            'Block sync queue: 404 error - removing operation from queue:',
            op.id
          )
          // Don't re-queue 404 errors - the resource doesn't exist
          continue
        } else {
          console.error('Block sync queue error:', e)
          // Re-queue non-404 errors
          failedOps.push(op)
        }
      }
    }

    // Re-queue operations that failed with non-404 errors
    if (failedOps.length > 0) {
      queue.value.unshift(...failedOps)
    }

    processing.value = false
  }

  const processQueueThrottled = throttle(processQueue, 500, {
    leading: false,
    trailing: true
  })

  return { queue, processing, enqueue, processQueue, processQueueThrottled }
})
