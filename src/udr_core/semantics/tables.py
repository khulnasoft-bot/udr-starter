# Copyright (c) KhulnaSoft, Ltd. All rights reserved.
# Licensed under the MIT License.
"""Unified table-grid and span normalization (B2).

``TableItem`` preserves the *source* table: rows hold cells with
``row_span``/``column_span`` and there is no requirement that rows be
rectangular. ``TableGrid`` resolves that source shape into a canonical
occupancy grid: every cell claims the next free column, spans mark the
positions they cover, and overlaps are recorded as conflicts rather
than silently repaired.
"""

from __future__ import annotations

from pydantic import Field

from udr_core.models.base import UDRModel
from udr_core.models.elements import TableCell, TableItem


class CellLocation(UDRModel):
    """Where one ``TableCell`` sits on the resolved grid.

    ``row_index``/``cell_index`` address the source
    ``item.rows[row_index].cells[cell_index]``; ``row``/``column`` are
    the grid coordinates of the cell's top-left (origin) position.
    """

    row_index: int = Field(ge=0)
    cell_index: int = Field(ge=0)
    row: int = Field(ge=0)
    column: int = Field(ge=0)
    row_span: int = Field(ge=1)
    column_span: int = Field(ge=1)


class TableGrid(UDRModel):
    """Resolved occupancy grid for a ``TableItem``.

    ``covered[(r, c)]`` maps every grid position — including positions
    covered by a span — to the ``CellLocation`` of the cell that owns
    it. ``conflicts`` describes overlaps where a later cell's span
    landed on an already-occupied position (first placement wins).
    """

    locations: list[CellLocation]
    covered: dict[tuple[int, int], CellLocation]
    conflicts: list[str] = Field(default_factory=list)
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    header_row_count: int = Field(ge=0)

    def cell_at(self, row: int, column: int) -> CellLocation | None:
        """Origin cell covering grid position ``(row, column)``."""
        return self.covered.get((row, column))

    def is_origin_position(self, row: int, column: int) -> bool:
        loc = self.covered.get((row, column))
        return loc is not None and loc.row == row and loc.column == column

    def header_row_indices(self) -> list[int]:
        return list(range(min(self.header_row_count, self.row_count)))

    @staticmethod
    def _cell_is_header(
        item: TableItem, row_index: int, cell_index: int
    ) -> bool:
        try:
            return item.rows[row_index].cells[cell_index].is_header
        except IndexError:
            return False

    def header_column_indices(self, item: TableItem) -> list[int]:
        """Columns whose every covering origin cell is a header cell."""
        result: list[int] = []
        for c in range(self.column_count):
            covering = {
                (loc.row_index, loc.cell_index)
                for (_, cc), loc in self.covered.items()
                if cc == c
            }
            if covering and all(
                self._cell_is_header(item, ri, ci) for ri, ci in covering
            ):
                result.append(c)
        return result


def _place(
    item: TableItem,
) -> tuple[
    list[CellLocation], dict[tuple[int, int], CellLocation], list[str]
]:
    covered: dict[tuple[int, int], CellLocation] = {}
    locations: list[CellLocation] = []
    conflicts: list[str] = []

    for row_index, row in enumerate(item.rows):
        column = 0
        for cell_index, cell in enumerate(row.cells):
            while (row_index, column) in covered:
                column += 1
            loc = CellLocation(
                row_index=row_index,
                cell_index=cell_index,
                row=row_index,
                column=column,
                row_span=max(cell.row_span, 1),
                column_span=max(cell.column_span, 1),
            )
            locations.append(loc)
            for r in range(loc.row, loc.row + loc.row_span):
                for c in range(loc.column, loc.column + loc.column_span):
                    existing = covered.get((r, c))
                    if existing is not None and existing != loc:
                        conflicts.append(
                            f"cell ({loc.row_index},{loc.cell_index}) "
                            f"span overlaps cell "
                            f"({existing.row_index},{existing.cell_index}) "
                            f"at grid ({r},{c})"
                        )
                        continue
                    covered[(r, c)] = loc
            column += loc.column_span
    return locations, covered, conflicts


def grid_for_table(item: TableItem) -> TableGrid:
    """Resolve ``item``'s source rows/cells into a ``TableGrid``."""
    locations, covered, conflicts = _place(item)
    row_count = max((r for r, _ in covered), default=-1) + 1
    column_count = max((c for _, c in covered), default=-1) + 1
    return TableGrid(
        locations=locations,
        covered=covered,
        conflicts=conflicts,
        row_count=max(row_count, len(item.rows)),
        column_count=column_count,
        header_row_count=item.header_row_count,
    )


def grid_cell(
    item: TableItem, grid: TableGrid, row: int, column: int
) -> TableCell | None:
    """The ``TableCell`` owning grid position ``(row, column)``."""
    loc = grid.cell_at(row, column)
    if loc is None:
        return None
    try:
        return item.rows[loc.row_index].cells[loc.cell_index]
    except IndexError:
        return None
