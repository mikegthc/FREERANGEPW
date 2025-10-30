import { defineStore } from 'pinia'
import type { ContentBlock } from '~/types/content'

interface BlockData {
  id: number
  position: string | null
  type: string | null
  level: number | null
  target_id: number | null
}

interface TempIdMapping extends BlockData {}

export const useBlockMapperStore = defineStore('blockMapper', () => {
  // Temporary ID -> Real ID mapping (for blocks being created)
  const tempIdToBlock = ref<Record<string, TempIdMapping>>({})

  // Block ID -> Block Data map (for quick lookups)
  const blockDataMap = ref<Map<number, ContentBlock>>(new Map())
  // Current editor order of blocks (can include temp IDs)
  const orderedIds = ref<Array<string | number>>([])

  // ==========================================
  // Temporary ID Management
  // ==========================================

  function setMapping(tempId: string, data: TempIdMapping) {
    tempIdToBlock.value[tempId] = data
  }

  function resolveId(id: string | number | null): number | null {
    if (id === null || id === undefined) return null
    const idStr = String(id)

    // Check if it's already a real ID
    if (/^\d+$/.test(idStr)) {
      return Number(idStr)
    }

    // Check if it's a temp ID that's been mapped
    if (idStr.startsWith('temp-')) {
      const mapped = tempIdToBlock.value[idStr]
      return mapped?.id ?? null
    }

    return null
  }

  function getMappedData(id: string | number | null): TempIdMapping | null {
    if (!id) return null
    const idStr = String(id)
    return idStr.startsWith('temp-') ? tempIdToBlock.value[idStr] ?? null : null
  }

  // ==========================================
  // Block Data Map Management
  // ==========================================

  function initializeBlocks(blocks: ContentBlock[]) {
    const map = new Map<number, ContentBlock>()
    blocks.forEach((block) => {
      map.set(block.id, block)
    })
    blockDataMap.value = map
  }

  function getBlockById(id: string | number | null): ContentBlock | null {
    if (!id) return null
    const realId = resolveId(id)
    if (!realId) return null
    return blockDataMap.value.get(realId) ?? null
  }

  function setBlockData(id: number, data: ContentBlock) {
    blockDataMap.value.set(id, data)
  }

  function updateBlockFields(id: number, fields: Partial<ContentBlock>) {
    const existing = blockDataMap.value.get(id)
    if (existing) {
      blockDataMap.value.set(id, { ...existing, ...fields })
    }
  }

  function removeBlock(id: number) {
    blockDataMap.value.delete(id)
  }

  function getAllBlocks(): ContentBlock[] {
    return Array.from(blockDataMap.value.values())
  }

  function hasBlock(id: number): boolean {
    return blockDataMap.value.has(id)
  }

  function getBlockCount(): number {
    return blockDataMap.value.size
  }

  function findBlocks(
    predicate: (block: ContentBlock) => boolean
  ): ContentBlock[] {
    return Array.from(blockDataMap.value.values()).filter(predicate)
  }

  function getBlocksByType(type: string): ContentBlock[] {
    return findBlocks((block) => block.type === type)
  }

  function getBlocksOrdered(): ContentBlock[] {
    return getAllBlocks().sort((a, b) => a.position.localeCompare(b.position))
  }

  function clear() {
    tempIdToBlock.value = {}
    blockDataMap.value.clear()
    orderedIds.value = []
  }

  const blockMap = computed(() => blockDataMap.value)
  const size = computed(() => blockDataMap.value.size)

  // ==========================================
  // Ordering helpers
  // ==========================================

  function setOrderedIds(ids: Array<string | number>) {
    orderedIds.value = ids.slice()
  }

  function getPrevNextPositionsByAdjacentIds(
    prevId: string | number | null,
    nextId: string | number | null
  ): { prevPosition: string | null; nextPosition: string | null } {
    let prevPosition: string | null = null
    let nextPosition: string | null = null

    const resolvedPrev = resolveId(prevId)
    const resolvedNext = resolveId(nextId)

    if (resolvedPrev !== null) {
      const prevBlock = getBlockById(resolvedPrev)
      prevPosition = prevBlock?.position ?? null
    }
    if (resolvedNext !== null) {
      const nextBlock = getBlockById(resolvedNext)
      nextPosition = nextBlock?.position ?? null
    }

    return { prevPosition, nextPosition }
  }

  function getPrevNextPositionsForIndex(index: number): {
    prevPosition: string | null
    nextPosition: string | null
  } {
    // Scan left for first resolvable real ID
    let prevPosition: string | null = null
    for (let i = index - 1; i >= 0; i--) {
      const real = resolveId(orderedIds.value[i])
      if (real !== null) {
        const b = getBlockById(real)
        prevPosition = b?.position ?? null
        if (prevPosition) break
      }
    }

    // Scan right for first resolvable real ID
    let nextPosition: string | null = null
    for (let i = index; i < orderedIds.value.length; i++) {
      const real = resolveId(orderedIds.value[i])
      if (real !== null) {
        const b = getBlockById(real)
        nextPosition = b?.position ?? null
        if (nextPosition) break
      }
    }

    return { prevPosition, nextPosition }
  }

  return {
    // State
    tempIdToBlock,
    blockDataMap: blockMap,
    orderedIds,

    // Temp ID management
    setMapping,
    resolveId,
    getMappedData,

    // Block data map management
    initializeBlocks,
    getBlockById,
    setBlockData,
    updateBlockFields,
    removeBlock,

    // Utility functions
    getAllBlocks,
    hasBlock,
    getBlockCount,
    findBlocks,
    getBlocksByType,
    getBlocksOrdered,
    clear,

    // Computed
    size,

    // Ordering helpers
    setOrderedIds,
    getPrevNextPositionsByAdjacentIds,
    getPrevNextPositionsForIndex
  }
})
