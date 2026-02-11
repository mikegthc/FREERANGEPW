import { Table } from '@tiptap/extension-table'
import { Plugin, PluginKey } from 'prosemirror-state'
import type { EditorState, Transaction } from 'prosemirror-state'
import type { Node as ProseNode } from 'prosemirror-model'

type MoveOptions = {
  fromIndex: number
  toIndex: number
}

type Direction = 'up' | 'down' | 'left' | 'right'

function findTable(
  state: EditorState
): { table: ProseNode; tablePos: number } | null {
  const { selection } = state
  const $from = selection.$from

  for (let depth = $from.depth; depth > 0; depth--) {
    const node = $from.node(depth)
    if (node.type.name === 'table') {
      const tablePos = $from.before(depth)
      return { table: node, tablePos }
    }
  }

  return null
}

function moveRowInTable(
  state: EditorState,
  dispatch: ((tr: Transaction) => void) | undefined,
  table: ProseNode,
  tablePos: number,
  fromIndex: number,
  toIndex: number
): boolean {
  const rowCount = table.childCount
  if (
    fromIndex === toIndex ||
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= rowCount ||
    toIndex >= rowCount
  ) {
    return false
  }

  const rows: ProseNode[] = []
  for (let i = 0; i < rowCount; i++) {
    const row = table.child(i)
    if (!row) continue
    rows.push(row as ProseNode)
  }

  const [moved] = rows.splice(fromIndex, 1)
  if (!moved) {
    return false
  }
  rows.splice(toIndex, 0, moved)

  const newTable = table.type.createChecked(
    table.attrs,
    rows as any,
    table.marks
  )
  const tr = state.tr.replaceWith(tablePos, tablePos + table.nodeSize, newTable)

  if (dispatch) {
    dispatch(tr)
  }

  return true
}

function moveColumnInTable(
  state: EditorState,
  dispatch: ((tr: Transaction) => void) | undefined,
  table: ProseNode,
  tablePos: number,
  fromIndex: number,
  toIndex: number
): boolean {
  const rowCount = table.childCount
  if (rowCount === 0) return false

  const firstRow = table.child(0)
  const colCount = firstRow.childCount

  if (
    fromIndex === toIndex ||
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= colCount ||
    toIndex >= colCount
  ) {
    return false
  }

  const newRows: ProseNode[] = []

  for (let rIndex = 0; rIndex < rowCount; rIndex++) {
    const row = table.child(rIndex)
    const cells: ProseNode[] = []

    for (let cIndex = 0; cIndex < row.childCount; cIndex++) {
      cells.push(row.child(cIndex))
    }

    // If row has fewer cells than the header (due to colspans etc.), bail out
    if (cells.length !== colCount) {
      return false
    }

    const [movedCell] = cells.splice(fromIndex, 1)
    if (!movedCell) {
      return false
    }
    cells.splice(toIndex, 0, movedCell)

    const newRow = row.type.createChecked(
      row.attrs,
      cells as any,
      row.marks
    )
    newRows.push(newRow)
  }

  const newTable = table.type.createChecked(table.attrs, newRows, table.marks)
  const tr = state.tr.replaceWith(tablePos, tablePos + table.nodeSize, newTable)

  if (dispatch) {
    dispatch(tr)
  }

  return true
}

export const TableWithReorder = Table.extend({
  addProseMirrorPlugins() {
    const parent = this.parent?.() ?? []

    const ensureEditableCells = new Plugin({
      key: new PluginKey('ensureEditableTableCells'),
      appendTransaction(transactions, oldState, newState) {
        // Skip if nothing changed
        if (!transactions.some((tr) => tr.docChanged)) {
          return null
        }

        const { schema } = newState
        const paragraphType = schema.nodes.paragraph
        const tableCellType = schema.nodes.tableCell

        if (!paragraphType || !tableCellType) {
          return null
        }

        const replacements: { from: number; to: number; node: ProseNode }[] = []
        newState.doc.descendants((node, pos) => {
          if (node.type === tableCellType && node.content.size === 0) {
            const paragraph = paragraphType.create()
            const newCell = tableCellType.create(
              node.attrs,
              paragraph,
              node.marks
            )
            replacements.push({
              from: pos,
              to: pos + node.nodeSize,
              node: newCell
            })
          }
        })

        if (replacements.length === 0) return null

        const tr = newState.tr
        // Apply from highest position first so earlier positions stay valid
        replacements
          .sort((a, b) => b.from - a.from)
          .forEach(({ from, to, node }) => {
            tr.replaceWith(from, to, node)
          })
        return tr
      }
    })

    return [...parent, ensureEditableCells]
  },

  addCommands() {
    const parent = this.parent?.()

    return {
      ...(parent || {}),

      moveRow:
        (options: MoveOptions) =>
        ({ state, dispatch }: { state: EditorState; dispatch: (tr: Transaction) => void }) => {
          const ctx = findTable(state)
          if (!ctx) return false
          return moveRowInTable(
            state,
            dispatch,
            ctx.table,
            ctx.tablePos,
            options.fromIndex,
            options.toIndex
          )
        },

      moveColumn:
        (options: MoveOptions) =>
        ({ state, dispatch }: { state: EditorState; dispatch: (tr: Transaction) => void }) => {
          const ctx = findTable(state)
          if (!ctx) return false
          return moveColumnInTable(
            state,
            dispatch,
            ctx.table,
            ctx.tablePos,
            options.fromIndex,
            options.toIndex
          )
        },

      moveRowRelative:
        (direction: Direction) =>
        ({ state, dispatch }: { state: EditorState; dispatch: (tr: Transaction) => void }) => {
          if (direction !== 'up' && direction !== 'down') return false
          const ctx = findTable(state)
          if (!ctx) return false

          const { table, tablePos } = ctx
          const { selection } = state
          const from = selection.from

          // Find current row index based on selection position
          let rowIndex = -1
          let pos = tablePos + 1 // position right after the table's opening token

          for (let i = 0; i < table.childCount; i++) {
            const row = table.child(i)
            const rowStart = pos
            const rowEnd = pos + row.nodeSize

            if (from >= rowStart && from <= rowEnd) {
              rowIndex = i
              break
            }

            pos = rowEnd
          }

          if (rowIndex < 0) return false

          const targetIndex = direction === 'up' ? rowIndex - 1 : rowIndex + 1
          return moveRowInTable(state, dispatch, table, tablePos, rowIndex, targetIndex)
        },

      moveColumnRelative:
        (direction: Direction) =>
        ({ state, dispatch }: { state: EditorState; dispatch: (tr: Transaction) => void }) => {
          if (direction !== 'left' && direction !== 'right') return false
          const ctx = findTable(state)
          if (!ctx) return false

          const { table, tablePos } = ctx
          const { selection } = state
          const from = selection.from

          const rowCount = table.childCount
          if (rowCount === 0) return false

          const firstRow = table.child(0)
          const colCount = firstRow.childCount

          // Determine row and column index for current selection
          let rowIndex = -1
          let colIndex = -1
          let pos = tablePos + 1

          for (let rIndex = 0; rIndex < rowCount; rIndex++) {
            const row = table.child(rIndex)
            let rowPos = pos + 1 // first child position inside the row

            for (let cIndex = 0; cIndex < row.childCount; cIndex++) {
              const cell = row.child(cIndex)
              const cellStart = rowPos
              const cellEnd = rowPos + cell.nodeSize

              if (from >= cellStart && from <= cellEnd) {
                rowIndex = rIndex
                colIndex = cIndex
                break
              }

              rowPos = cellEnd
            }

            if (rowIndex !== -1) break
            pos += row.nodeSize
          }

          if (rowIndex < 0 || colIndex < 0) return false

          const targetIndex = direction === 'left' ? colIndex - 1 : colIndex + 1
          return moveColumnInTable(
            state,
            dispatch,
            table,
            tablePos,
            colIndex,
            targetIndex
          )
        }
    } as any
  }
})

export default TableWithReorder

