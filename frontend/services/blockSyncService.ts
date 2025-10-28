import { DocumentService } from '~/services/documentService'
import { useBlockMapperStore } from '~/store/blockMapper'
import { BlockOperation } from '~/store/blockSyncQueue'

export class BlockSyncService {
  static async syncOperation(
    documentId: number,
    operation: BlockOperation,
    blockId: string | number,
    data: any
  ) {
    const blockMapper = useBlockMapperStore()
    switch (operation) {
      case BlockOperation.CREATE:
        return this.createBlock(documentId, String(blockId), data)
      case BlockOperation.UPDATE:
        return this.updateBlock(documentId, blockId, data)
      case BlockOperation.DELETE:
        return this.deleteBlock(documentId, blockId)
    }
  }

  static async createBlock(
    documentId: number,
    tempId: string,
    context: any,
    retryCount = 0
  ): Promise<any> {
    const blockMapper = useBlockMapperStore()
    const MAX_RETRIES = 2

    try {
      const response = await DocumentService.createContentDocumentContent(
        documentId,
        {
          prev_position: context?.prevPosition,
          next_position: context?.nextPosition,
          type: context?.type ?? 'Paragraph',
          content: context?.content ?? ''
        }
      )

      blockMapper.setMapping(tempId, {
        id: response.id,
        position: response.position ?? null,
        type: response.type ?? null,
        level: response.level ?? null,
        target_id: response.target_id ?? null
      })

      // Add to data map for O(1) lookups
      blockMapper.setBlockData(response.id, {
        id: response.id,
        position: response.position,
        type: response.type,
        level: response.level,
        content: response.content,
        target_type: response.target_type,
        target_id: response.target_id,
        created_at: response.created_at,
        updated_at: response.updated_at
      })

      return response
    } catch (error: any) {
      // If we got an error and have prevId/nextId in context, retry with updated positions
      if (retryCount < MAX_RETRIES && context?.prevId && context?.nextId) {
        console.log(
          `🔄 Retrying block create for ${tempId} (attempt ${retryCount + 1})`
        )

        // Wait a bit for pending creates to complete
        await new Promise((resolve) => setTimeout(resolve, 100))

        // Get fresh positions from newly created blocks
        const neighbors = blockMapper.getPrevNextPositionsByAdjacentIds(
          context.prevId,
          context.nextId
        )

        // Retry with updated positions
        return this.createBlock(
          documentId,
          tempId,
          {
            ...context,
            prevPosition: neighbors.prevPosition,
            nextPosition: neighbors.nextPosition
          },
          retryCount + 1
        )
      }

      throw error
    }
  }

  static async updateBlock(
    documentId: number,
    blockId: string | number,
    data: any
  ) {
    const blockMapper = useBlockMapperStore()
    const realId = blockMapper.resolveId(blockId)
    if (!realId) return

    const payload = {
      level: data?.level ?? undefined,
      type: data?.type ?? undefined,
      target_id: data?.target_id ?? undefined,
      content: data?.markdown ?? data?.content ?? ''
    }

    const response = await DocumentService.updateContentDocumentContent(
      documentId,
      realId,
      payload
    )

    // Keep local map in sync
    const existing = blockMapper.getBlockById(realId)
    if (existing && response) {
      blockMapper.setBlockData(realId, { ...existing, ...response })
    }

    return response
  }

  static async deleteBlock(documentId: number, blockId: string | number) {
    const blockMapper = useBlockMapperStore()
    const realId = blockMapper.resolveId(blockId)
    if (!realId) return

    await DocumentService.deleteMultiContentBlocks(documentId, [realId])
    blockMapper.removeBlock(realId)
  }
}
