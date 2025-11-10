import { DocumentService } from '~/services/documentService'
import { useBlockMapperStore } from '~/store/blockMapper'

export class BlockSyncService {
  static async syncOperation(
    documentId: number,
    operation: string,
    blockId: string | number,
    data: any
  ) {
    switch (operation) {
      case 'create':
        return this.createBlock(documentId, String(blockId), data)
      case 'update':
        return this.updateBlock(documentId, blockId, data)
      case 'delete':
        return this.deleteBlock(documentId, blockId)
      case 'restore':
        return this.restoreBlock(documentId, blockId)
      case 'bulk_delete':
      case 'bulk_restore':
      case 'bulk_create':
        return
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

    // Use markdown serialization (CustomMarkdownSerializer now properly handles tables)
    const content = data?.markdown ?? data?.content ?? ''

    const payload = {
      level: data?.level ?? undefined,
      type: data?.type ?? undefined,
      target_id: data?.target_id ?? undefined,
      content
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

  static async restoreBlock(documentId: number, blockId: string | number) {
    const blockMapper = useBlockMapperStore()
    const realId = blockMapper.resolveId(blockId)
    if (!realId) return

    await DocumentService.restoreMultiContentBlocks(documentId, [realId])
  }

  static async bulkDeleteBlocks(
    documentId: number,
    blockIds: Array<string | number>
  ) {
    const blockMapper = useBlockMapperStore()
    const realIds = blockIds
      .map((id) => blockMapper.resolveId(id))
      .filter((v): v is number => typeof v === 'number')
    if (realIds.length === 0) return

    await DocumentService.deleteMultiContentBlocks(documentId, realIds)
    for (const id of realIds) {
      blockMapper.removeBlock(id)
    }
  }

  static async bulkRestoreBlocks(
    documentId: number,
    blockIds: Array<string | number>
  ) {
    const blockMapper = useBlockMapperStore()
    const realIds = blockIds
      .map((id) => blockMapper.resolveId(id))
      .filter((v): v is number => typeof v === 'number')
    if (realIds.length === 0) return

    await DocumentService.restoreMultiContentBlocks(documentId, realIds)
  }

  static async bulkCreateBlocks(
    documentId: number,
    blocks: Array<{ tempId: string; data: any }>
  ) {
    const blockMapper = useBlockMapperStore()

    try {
      // Prepare page_contents array for bulk create
      const pageContents = blocks.map(({ data }) => ({
        type: data.type ?? 'Paragraph',
        content: data.content ?? '',
        ...(data.level !== undefined &&
          data.level !== null && { level: data.level })
      }))

      // Get prev_position from first block and next_position from last block
      const prevPosition = blocks[0]?.data?.prevPosition ?? null
      const nextPosition =
        blocks.length > 0
          ? blocks[blocks.length - 1]?.data?.nextPosition ?? null
          : null

      // Call bulk create endpoint
      const responses = await DocumentService.createMultiContentBlocks(
        documentId,
        {
          prev_position: prevPosition,
          next_position: nextPosition,
          page_contents: pageContents
        }
      )

      // Map temp IDs to real IDs from responses
      blocks.forEach(({ tempId }, index) => {
        if (responses[index]) {
          const response = responses[index]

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
        }
      })
    } catch (error) {
      console.error('❌ Error bulk creating blocks:', error)
      throw error
    }
  }
}
