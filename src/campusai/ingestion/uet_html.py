"""Read article evidence from saved UET HTML while preserving table geometry."""

from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag


@dataclass(frozen=True)
class TableCell:
    text: str
    header: bool
    rowspan: int
    colspan: int


@dataclass(frozen=True)
class ArticleBlock:
    headings: tuple[str, ...]
    section_id: str | None
    text: str
    rows: tuple[tuple[TableCell, ...], ...] = ()


def table_grid(rows: tuple[tuple[TableCell, ...], ...]) -> tuple[tuple[TableCell | None, ...], ...]:
    """Expand explicit spans so every table row uses the same column positions."""
    grid: list[dict[int, TableCell]] = [{} for _ in rows]
    width = 0
    for row_index, row in enumerate(rows):
        column = 0
        for cell in row:
            while column in grid[row_index]:
                column += 1
            end_row = row_index + cell.rowspan
            end_column = column + cell.colspan
            if not 0 < cell.rowspan <= len(rows) - row_index or not 0 < cell.colspan <= 100:
                raise ValueError("unsupported HTML table span")
            if end_column > 100:
                raise ValueError("HTML table exceeds supported width")
            for target_row in grid[row_index:end_row]:
                for target_column in range(column, end_column):
                    if target_column in target_row:
                        raise ValueError("overlapping HTML table cells")
                    target_row[target_column] = cell
            width = max(width, end_column)
            column = end_column
    return tuple(tuple(row.get(column) for column in range(width)) for row in grid)


def article_content(soup: BeautifulSoup) -> Tag | None:
    return (
        soup.select_one(".article-body")
        or soup.select_one(".content-inside, .entry-content, .post-content")
        or soup.select_one("article, main")
    )


def _cell_span(cell: Tag, name: str) -> int:
    value = str(cell.get(name, "1"))
    return int(value) if value.isdecimal() and len(value) <= 4 else 1


def _table_rows(table: Tag) -> tuple[tuple[TableCell, ...], ...]:
    return tuple(
        tuple(
            TableCell(
                text=cell.get_text(" ", strip=True),
                header=cell.name == "th",
                rowspan=_cell_span(cell, "rowspan"),
                colspan=_cell_span(cell, "colspan"),
            )
            for cell in row.find_all(["th", "td"], recursive=False)
        )
        for row in table.find_all("tr")
        if row.find_parent("table") is table
    )


def article_blocks(raw: bytes) -> list[ArticleBlock]:
    soup = BeautifulSoup(raw, "html.parser")
    content = article_content(soup)
    if content is None:
        return []
    for node in content.select("script, style, nav, aside, footer, form, template"):
        node.decompose()
    title = soup.find("h1")
    title_text = title.get_text(" ", strip=True) if title else ""
    headings = [(0, title_text, None)] if title_text and title not in content.descendants else []
    blocks = []
    for node in content.select("h1, h2, h3, h4, h5, h6, p, li, table, blockquote"):
        if node.find_parent(["table", "li", "blockquote"]):
            continue
        if node.name.startswith("h"):
            level = int(node.name[1])
            label = node.get_text(" ", strip=True)
            if not label:
                continue
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, label, node.get("id")))
            blocks.append(ArticleBlock(tuple(text for _, text, _ in headings), node.get("id"), label))
            continue
        path = tuple(label for _, label, _ in headings)
        section_id = next((anchor for _, _, anchor in reversed(headings) if anchor), None)
        if node.name == "table":
            caption = node.find("caption", recursive=False)
            blocks.append(ArticleBlock(path, section_id, caption.get_text(" ", strip=True) if caption else "",
                                       _table_rows(node)))
        else:
            text = node.get_text(" ", strip=True)
            if text:
                blocks.append(ArticleBlock(path, section_id, text))
    return blocks
