<script setup lang="ts">
import type { Ref } from 'vue'
import type { Editor } from '@tiptap/core'
import { inject } from 'vue'
import { LucideEllipsis } from 'lucide-vue-next'

const props = defineProps<{
  editor: Editor
}>()

type MenuType = 'row' | 'column' | null

const menuType = ref<MenuType>(null)
const rect = ref<DOMRect | null>(null)
/** DOM cell we're hovering (for resolving editor position when opening dropdown) */
const hoveredCell = ref<Element | null>(null)
/** When dropdown is open, we keep the rect and cell position until closed */
const openRect = ref<DOMRect | null>(null)
const openCellPos = ref<number | null>(null)
/** Cell DOM element when dropdown is open—used to re-query rect on scroll */
const openCellRef = ref<Element | null>(null)
const dropdownOpen = ref<MenuType>(null)

const isDragging = ref(false)
const dragSourceIndex = ref<number | null>(null)
const dragCurrentIndex = ref<number | null>(null)
const dragType = ref<MenuType>(null)
const dragPointerStart = ref<{ x: number; y: number } | null>(null)
const dragTable = ref<HTMLTableElement | null>(null)
const dragCellPos = ref<number | null>(null)
const indicatorRect = ref<{
  top: number
  left: number
  width: number
  height: number
} | null>(null)
let activePointerId: number | null = null

const triggerRef = ref<HTMLElement | null>(null)
const dropdownRef = ref<HTMLElement | null>(null)
/** DOM we attached listeners to; used for cleanup without touching editor.view (which can throw) */
const editorDomRef = ref<HTMLElement | null>(null)
const injectedScrollContainer = inject<Ref<HTMLElement | null>>(
  'tiptapScrollContainer'
)

const OFFSET = 11
const TRIGGER_WIDTH = 24
const TRIGGER_HEIGHT = 12
const TRIGGER_OFFSET = -8
const DRAG_THRESHOLD = 4

function onMouseMove(e: MouseEvent) {
  if (dropdownOpen.value) return
  const cell = (e.target as HTMLElement)?.closest('td, th')
  if (!cell) {
    menuType.value = null
    hoveredCell.value = null
    return
  }

  const r = cell.getBoundingClientRect()

  const nearLeft = e.clientX - r.left < OFFSET
  const nearRight = r.right - e.clientX < OFFSET
  const nearTop = e.clientY - r.top < OFFSET
  const nearBottom = r.bottom - e.clientY < OFFSET

  const table = cell.closest('table')
  const row = cell.closest('tr')
  const isFirstRow = table && row && table.rows[0] === row
  const isFirstColumn = row && (cell as HTMLTableCellElement).cellIndex === 0

  if ((nearLeft || nearRight) && isFirstColumn) {
    menuType.value = 'row'
    rect.value = r
    hoveredCell.value = cell
  } else if ((nearTop || nearBottom) && isFirstRow) {
    menuType.value = 'column'
    rect.value = r
    hoveredCell.value = cell
  } else {
    menuType.value = null
    hoveredCell.value = null
  }
}

function openDropdown() {
  if (!rect.value || !hoveredCell.value) return
  const view = props.editor?.view
  if (!view) return
  const cell = hoveredCell.value
  const pos = view.posAtDOM(cell as Node, 0)
  const cellPos = pos + 1
  const r = (cell as HTMLElement).getBoundingClientRect()
  openRect.value = new DOMRect(r.x, r.y, r.width, r.height)
  openCellPos.value = cellPos
  openCellRef.value = cell
  dropdownOpen.value = menuType.value
}

function closeDropdown() {
  dropdownOpen.value = null
  openRect.value = null
  openCellPos.value = null
  openCellRef.value = null
}

function resetDragState() {
  isDragging.value = false
  dragSourceIndex.value = null
  dragCurrentIndex.value = null
  dragType.value = null
  dragPointerStart.value = null
  dragTable.value = null
  dragCellPos.value = null
  indicatorRect.value = null
  activePointerId = null
}

function getRowIndexFromCell(cell: HTMLElement): number | null {
  const row = cell.closest('tr') as HTMLTableRowElement | null
  const table = row?.closest('table') as HTMLTableElement | null
  if (!row || !table) return null
  const rows = Array.from(table.rows as HTMLCollectionOf<HTMLTableRowElement>)
  const index = rows.indexOf(row)
  return index === -1 ? null : index
}

function getColumnIndexFromCell(cell: HTMLElement): number | null {
  const htmlCell = cell as HTMLTableCellElement
  if (typeof htmlCell.cellIndex !== 'number') return null
  return htmlCell.cellIndex
}

function computeRowIndexFromPointerY(clientY: number): number | null {
  const table = dragTable.value
  if (!table || !table.rows) return null
  const rows = Array.from(table.rows)
  if (!rows.length) return null

  let targetIndex = rows.length - 1
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i]!.getBoundingClientRect()
    const middleY = r.top + r.height / 2
    if (clientY < middleY) {
      targetIndex = i
      break
    }
  }
  return targetIndex
}

function computeColumnIndexFromPointerX(clientX: number): number | null {
  const table = dragTable.value
  if (!table || !table.rows || table.rows.length === 0) return null
  const rowsArray = Array.from(
    table.rows as HTMLCollectionOf<HTMLTableRowElement>
  )
  const firstRow = rowsArray[0]
  if (!firstRow) return null

  const cells = Array.from(firstRow.cells)
  if (!cells.length) return null

  let targetIndex = cells.length - 1
  for (let i = 0; i < cells.length; i++) {
    const r = cells[i]!.getBoundingClientRect()
    const middleX = r.left + r.width / 2
    if (clientX < middleX) {
      targetIndex = i
      break
    }
  }
  return targetIndex
}

function updateIndicatorForRow(index: number | null) {
  const table = dragTable.value
  if (
    table &&
    table.rows &&
    table.rows.length > 0 &&
    index != null &&
    index >= 0 &&
    index < table.rows.length
  ) {
    const rows = Array.from(table.rows as HTMLCollectionOf<HTMLTableRowElement>)
    const row = rows[index]
    if (!row) {
      indicatorRect.value = null
      return
    }
    const r = row.getBoundingClientRect()
    indicatorRect.value = {
      top: r.top,
      left: r.left,
      width: r.width,
      height: r.height
    }
  } else {
    indicatorRect.value = null
  }
}

function updateIndicatorForColumn(index: number | null) {
  const table = dragTable.value
  if (
    table &&
    table.rows &&
    table.rows.length > 0 &&
    index != null &&
    index >= 0
  ) {
    const rows = Array.from(table.rows as HTMLCollectionOf<HTMLTableRowElement>)
    const firstRow = rows[0]
    if (!firstRow || index >= firstRow.cells.length) {
      indicatorRect.value = null
      return
    }

    const cell = firstRow.cells[index]
    if (!cell) {
      indicatorRect.value = null
      return
    }
    const cellRect = cell.getBoundingClientRect()
    const tableRect = table.getBoundingClientRect()

    indicatorRect.value = {
      top: tableRect.top,
      left: cellRect.left,
      width: cellRect.width,
      height: tableRect.height
    }
  } else {
    indicatorRect.value = null
  }
}

function onGlobalPointerMove(e: PointerEvent) {
  if (activePointerId !== null && e.pointerId !== activePointerId) return
  if (!dragPointerStart.value || !dragType.value) return

  const dx = e.clientX - dragPointerStart.value.x
  const dy = e.clientY - dragPointerStart.value.y

  if (!isDragging.value) {
    if (Math.hypot(dx, dy) < DRAG_THRESHOLD) return
    isDragging.value = true
  }

  if (dragType.value === 'row') {
    const idx = computeRowIndexFromPointerY(e.clientY)
    if (idx != null) {
      dragCurrentIndex.value = idx
      updateIndicatorForRow(idx)
    }
  } else if (dragType.value === 'column') {
    const idx = computeColumnIndexFromPointerX(e.clientX)
    if (idx != null) {
      dragCurrentIndex.value = idx
      updateIndicatorForColumn(idx)
    }
  }
}

function finishDragReorder() {
  if (
    !isDragging.value ||
    dragSourceIndex.value == null ||
    dragCurrentIndex.value == null ||
    dragType.value == null
  ) {
    return
  }

  if (!props.editor) return

  const chain: any = props.editor.chain().focus()

  if (dragCellPos.value != null) {
    chain.setTextSelection({ from: dragCellPos.value, to: dragCellPos.value })
  }

  if (dragType.value === 'row') {
    chain
      .moveRow({
        fromIndex: dragSourceIndex.value,
        toIndex: dragCurrentIndex.value
      })
      .run()
  } else if (dragType.value === 'column') {
    chain
      .moveColumn({
        fromIndex: dragSourceIndex.value,
        toIndex: dragCurrentIndex.value
      })
      .run()
  }
}

function removeGlobalPointerListeners() {
  window.removeEventListener('pointermove', onGlobalPointerMove)
  window.removeEventListener('pointerup', onGlobalPointerUp)
  window.removeEventListener('pointercancel', onGlobalPointerUp)
}

function onGlobalPointerUp(e: PointerEvent) {
  if (activePointerId !== null && e.pointerId !== activePointerId) {
    return
  }

  window.getSelection()?.removeAllRanges()

  const wasDragging = isDragging.value

  if (wasDragging) {
    finishDragReorder()
  } else {
    // Treat as click (open dropdown) when there was no drag
    openDropdown()
  }

  removeGlobalPointerListeners()
  resetDragState()
}

function onTriggerPointerDown(e: PointerEvent) {
  if (!hoveredCell.value || !menuType.value) return
  if (!props.editor?.view) return

  const cell = hoveredCell.value as HTMLElement
  const table = cell.closest('table') as HTMLTableElement | null
  if (!table) return

  const rowIndex = menuType.value === 'row' ? getRowIndexFromCell(cell) : null
  const colIndex =
    menuType.value === 'column' ? getColumnIndexFromCell(cell) : null

  const sourceIndex = menuType.value === 'row' ? rowIndex : colIndex
  if (sourceIndex == null) return

  const view = props.editor.view
  const pos = view.posAtDOM(cell as Node, 0)

  activePointerId = e.pointerId
  dragPointerStart.value = { x: e.clientX, y: e.clientY }
  dragType.value = menuType.value
  dragSourceIndex.value = sourceIndex
  dragCurrentIndex.value = sourceIndex
  dragTable.value = table
  dragCellPos.value = pos + 1
  isDragging.value = false

  window.addEventListener('pointermove', onGlobalPointerMove)
  window.addEventListener('pointerup', onGlobalPointerUp)
  window.addEventListener('pointercancel', onGlobalPointerUp)

  e.preventDefault()
}

function onDocumentClick(e: MouseEvent) {
  if (!dropdownOpen.value) return
  const target = e.target as Node
  if (triggerRef.value?.contains(target) || dropdownRef.value?.contains(target))
    return
  closeDropdown()
}

/** Re-query positions from DOM so top/left stay connected to table cell on scroll */
function syncPositionsFromDOM() {
  if (hoveredCell.value) {
    const r = (hoveredCell.value as HTMLElement).getBoundingClientRect()
    rect.value = r
  }
  if (dropdownOpen.value && openCellRef.value) {
    const r = (openCellRef.value as HTMLElement).getBoundingClientRect()
    openRect.value = new DOMRect(r.x, r.y, r.width, r.height)
  }
  if (isDragging.value && dragCurrentIndex.value != null && dragType.value) {
    if (dragType.value === 'row') {
      updateIndicatorForRow(dragCurrentIndex.value)
    } else {
      updateIndicatorForColumn(dragCurrentIndex.value)
    }
  }
}

function triggerButtonStyle(): Record<string, string> {
  const r = dropdownOpen.value && openRect.value ? openRect.value : rect.value
  const kind = dropdownOpen.value ? dropdownOpen.value : menuType.value
  if (!r || !kind) return {}
  if (kind === 'row') {
    return {
      position: 'fixed',
      left: `${r.left - TRIGGER_WIDTH / 2}px`,
      top: `${r.top + r.height / 2 - TRIGGER_HEIGHT / 2}px`,
      width: `${TRIGGER_WIDTH}px`,
      height: `${TRIGGER_HEIGHT}px`,
      transform: 'rotate(90deg)'
    }
  }
  if (kind === 'column') {
    return {
      position: 'fixed',
      left: `${r.left + r.width / 2 - TRIGGER_WIDTH / 2}px`,
      top: `${r.top - TRIGGER_HEIGHT - TRIGGER_OFFSET}px`,
      width: `${TRIGGER_WIDTH}px`,
      height: `${TRIGGER_HEIGHT}px`
    }
  }
  return {}
}

function onEditorMouseLeave(e: MouseEvent) {
  if (dropdownOpen.value) return
  const related = e.relatedTarget as Node | null
  if (
    related &&
    (triggerRef.value?.contains(related) ||
      dropdownRef.value?.contains(related))
  )
    return
  menuType.value = null
  hoveredCell.value = null
}

function onScrollContainerScroll() {
  requestAnimationFrame(() => syncPositionsFromDOM())
}

function attachListeners(dom: HTMLElement) {
  dom.addEventListener('mousemove', onMouseMove)
  dom.addEventListener('mouseleave', onEditorMouseLeave)
}

function detachListeners(dom: HTMLElement) {
  dom.removeEventListener('mousemove', onMouseMove)
  dom.removeEventListener('mouseleave', onEditorMouseLeave)
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick, true)
})

// Attach to editor DOM when it becomes available (editor.view getter can throw if not mounted)
function getEditorDom(): HTMLElement | null {
  try {
    return props.editor?.view?.dom ?? null
  } catch {
    return null
  }
}

watch(
  () => getEditorDom(),
  (dom, prevDom) => {
    if (prevDom) {
      detachListeners(prevDom)
      editorDomRef.value = null
    }
    if (dom) {
      attachListeners(dom)
      editorDomRef.value = dom
    }
  },
  { immediate: true }
)

watch(
  () => injectedScrollContainer?.value ?? null,
  (el, prevEl) => {
    if (prevEl) {
      prevEl.removeEventListener('scroll', onScrollContainerScroll)
    }
    if (el) {
      el.addEventListener('scroll', onScrollContainerScroll, { passive: true })
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  const dom = editorDomRef.value
  if (dom) detachListeners(dom)
  const sc = injectedScrollContainer?.value
  if (sc) sc.removeEventListener('scroll', onScrollContainerScroll)
  document.removeEventListener('click', onDocumentClick, true)
  removeGlobalPointerListeners()
})
</script>

<template>
  <!-- Trigger button: show on hover or frozen when dropdown is open -->
  <button
    v-if="(menuType && rect) || (dropdownOpen && openRect)"
    ref="triggerRef"
    type="button"
    class="flex items-center justify-center border p-0 bg-white cursor-pointer shadow-md z-10 transition-colors transition-background duration-150 active:cursor-grabbing hover:bg-accent"
    :style="triggerButtonStyle()"
    :aria-label="menuType === 'row' ? 'Row options' : 'Column options'"
    @pointerdown="onTriggerPointerDown">
    <LucideEllipsis class="w-4 h-4" />
  </button>

  <!-- Dropdown: show when trigger was clicked -->
  <div
    ref="dropdownRef"
    class="fixed z-10">
    <LibraryTiptapExtensionsTableColumnMenu
      v-if="dropdownOpen === 'column' && openRect && openCellPos != null"
      :editor="editor"
      :rect="openRect"
      :cell-pos="openCellPos"
      @close="closeDropdown" />
    <LibraryTiptapExtensionsTableRowMenu
      v-if="dropdownOpen === 'row' && openRect && openCellPos != null"
      :editor="editor"
      :rect="openRect"
      :cell-pos="openCellPos"
      @close="closeDropdown" />
  </div>

  <!-- Drag destination indicator -->
  <div
    v-if="indicatorRect"
    class="fixed pointer-events-none border-2 border-primary box-shadow-sm z-10"
    :style="{
      top: `${indicatorRect.top}px`,
      left: `${indicatorRect.left}px`,
      width: `${indicatorRect.width}px`,
      height: `${indicatorRect.height}px`
    }" />
</template>

<style scoped>
.table-dnd-indicator {
  position: fixed;
  pointer-events: none;
  border: 2px solid #4f46e5;
  border-radius: 4px;
  box-shadow: 0 0 0 1px rgba(79, 70, 229, 0.4);
  z-index: 98;
}
</style>
