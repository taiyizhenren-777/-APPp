"""极简 XLSX 读取（标准库实现，不依赖 openpyxl）。

只读取第一个工作表；支持共享字符串、内联字符串、数字与布尔值。
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col_index(cell_ref: str) -> int:
    letters = re.match(r"([A-Z]+)", cell_ref or "")
    if not letters:
        return 0
    index = 0
    for char in letters.group(1):
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _read_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values = []
    for item in root.findall(NS + "si"):
        texts = [node.text or "" for node in item.iter(NS + "t")]
        values.append("".join(texts))
    return values


def _first_sheet_path(archive: zipfile.ZipFile) -> str:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    sheet = workbook.find(NS + "sheets/" + NS + "sheet")
    if sheet is None:
        return "xl/worksheets/sheet1.xml"
    rel_id = sheet.get(REL_NS + "id")
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    for rel in rels:
        if rel.get("Id") == rel_id:
            target = rel.get("Target")
            if target.startswith("/"):
                return target.lstrip("/")
            return "xl/" + target.lstrip("./")
    return "xl/worksheets/sheet1.xml"


def read_xlsx(path: str) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        shared = _read_shared_strings(archive)
        sheet_path = _first_sheet_path(archive)
        root = ET.fromstring(archive.read(sheet_path))
        rows = []
        for row in root.iter(NS + "row"):
            values = {}
            for cell in row.findall(NS + "c"):
                ref = cell.get("r") or ""
                index = _col_index(ref)
                cell_type = cell.get("t")
                value_node = cell.find(NS + "v")
                if cell_type == "inlineStr":
                    texts = [node.text or "" for node in cell.iter(NS + "t")]
                    raw = "".join(texts)
                elif value_node is None:
                    raw = ""
                elif cell_type == "s":
                    try:
                        raw = shared[int(value_node.text)]
                    except (ValueError, IndexError):
                        raw = ""
                elif cell_type == "b":
                    raw = "TRUE" if value_node.text == "1" else "FALSE"
                else:
                    raw = value_node.text or ""
                values[index] = raw
            if not values:
                rows.append([])
                continue
            width = max(values) + 1
            rows.append([values.get(i, "") for i in range(width)])
        return rows