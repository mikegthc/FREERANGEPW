<script setup lang="ts">
import type { Editor } from '@tiptap/core'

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
const dropdownOpen = ref<MenuType>(null)

const triggerRef = ref<HTMLElement | null>(null)
const dropdownRef = ref<HTMLElement | null>(null)
/** DOM we attached listeners to; used for cleanup without touching editor.view (which can throw) */
const editorDomRef = ref<HTMLElement | null>(null)

const OFFSET = 6
const TRIGGER_SIZE = 24
const TRIGGER_OFFSET = -8

function onMouseMove(e: MouseEvent) {
  const cell = (e.target as HTMLElement)?.closest('td, th')
  if (!cell) {
    if (!dropdownOpen.value) {
      menuType.value = null
      hoveredCell.value = null
    }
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
    if (!dropdownOpen.value) {
      menuType.value = null
      hoveredCell.value = null
    }
  }
}

function openDropdown() {
  if (!rect.value || !hoveredCell.value) return
  const view = props.editor?.view
  if (!view) return
  const pos = view.posAtDOM(hoveredCell.value as Node, 0)
  const cellPos = pos + 1
  openRect.value = new DOMRect(
    rect.value.x,
    rect.value.y,
    rect.value.width,
    rect.value.height
  )
  openCellPos.value = cellPos
  dropdownOpen.value = menuType.value
}

function closeDropdown() {
  dropdownOpen.value = null
  openRect.value = null
  openCellPos.value = null
}

function onDocumentClick(e: MouseEvent) {
  if (!dropdownOpen.value) return
  const target = e.target as Node
  if (triggerRef.value?.contains(target) || dropdownRef.value?.contains(target))
    return
  closeDropdown()
}

function triggerButtonStyle(): Record<string, string> {
  if (!rect.value) return {}
  const r = rect.value
  if (menuType.value === 'row') {
    return {
      position: 'fixed',
      left: `${r.left - TRIGGER_SIZE - TRIGGER_OFFSET}px`,
      top: `${r.top + r.height / 2 - TRIGGER_SIZE / 2}px`,
      width: `${TRIGGER_SIZE}px`,
      height: `${TRIGGER_SIZE}px`
    }
  }
  if (menuType.value === 'column') {
    return {
      position: 'fixed',
      left: `${r.left + r.width / 2 - TRIGGER_SIZE / 2}px`,
      top: `${r.top - TRIGGER_SIZE - TRIGGER_OFFSET}px`,
      width: `${TRIGGER_SIZE}px`,
      height: `${TRIGGER_SIZE}px`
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

onBeforeUnmount(() => {
  const dom = editorDomRef.value
  if (dom) detachListeners(dom)
  document.removeEventListener('click', onDocumentClick, true)
})
</script>

<template>
  <!-- Trigger button: show on hover near row/column border -->
  <button
    v-if="menuType && rect"
    ref="triggerRef"
    type="button"
    class="table-menu-trigger"
    :style="triggerButtonStyle()"
    :aria-label="menuType === 'row' ? 'Row options' : 'Column options'"
    @click="openDropdown">
    <span
      class="table-menu-trigger-icon"
      aria-hidden="true">
      ⋮
    </span>
  </button>

  <!-- Dropdown: show when trigger was clicked -->
  <div
    ref="dropdownRef"
    class="table-menu-dropdown-wrapper">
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
</template>

<style scoped>
.table-menu-trigger {
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: white;
  color: #475569;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
  z-index: 99;
  padding: 0;
  transition: background-color 0.15s, color 0.15s;
}

.table-menu-trigger:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.table-menu-trigger-icon {
  font-size: 14px;
  line-height: 1;
}

.table-menu-dropdown-wrapper {
  position: fixed;
  z-index: 100;
  /* Position is set by child TableRowMenu/TableColumnMenu */
}
</style>
