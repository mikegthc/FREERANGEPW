import { defineStore } from 'pinia'

interface BlockData {
  id: number
  position: string | null
  type: string | null
  level: number | null
  target_id: number | null
}

export const useBlockMapperStore = defineStore('blockMapper', () => {
  const tempIdToBlock = ref<Record<string, BlockData>>({})

  function setMapping(tempId: string, data: BlockData) {
    tempIdToBlock.value[tempId] = data
  }

  function resolveId(id: string | number | null): number | null {
    if (id === null || id === undefined) return null
    const idStr = String(id)
    if (idStr.startsWith('temp-')) {
      const mapped = tempIdToBlock.value[idStr]
      return mapped ? mapped.id : null
    }
    const num = Number(id)
    return Number.isFinite(num) ? num : null
  }

  function getMappedData(id: string | number | null): BlockData | null {
    if (id === null || id === undefined) return null
    const idStr = String(id)
    if (idStr.startsWith('temp-')) {
      return tempIdToBlock.value[idStr] || null
    }
    return null
  }

  function clear() {
    tempIdToBlock.value = {}
  }

  return { tempIdToBlock, setMapping, resolveId, getMappedData, clear }
})
