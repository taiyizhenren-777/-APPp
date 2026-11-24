"""PDF 文本提取（仅文本型 PDF；扫描件需要 OCR，本版不支持）。

pypdf 是可选依赖：没有安装时调用本模块只抛出 PdfError，
不会在服务启动阶段影响应用。
"""

from __future__ import annotations


class PdfError(Exception):
    pass


def _reader(path: str):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise PdfError("未安装 pypdf，PDF 解析不可用；请运行 安装依赖.bat 或 pip install pypdf")
    try:
        return PdfReader(path)
    except Exception as exc:  # noqa: BLE001
        raise PdfError("无法打开 PDF：%s" % exc)


def extract_text(path: str, max_chars: int = 200_000, max_pages: int = 500) -> dict:
    reader = _reader(path)
    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception:
            raise PdfError("PDF 已加密，无法读取")
    pages = []
    total = 0
    page_count = len(reader.pages)
    for index, page in enumerate(reader.pages):
        if index >= max_pages:
            break
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append({"page": index + 1, "text": text.strip()})
        total += len(text)
        if total >= max_chars:
            break
    if not any(item["text"] for item in pages):
        raise PdfError("没有提取到文字，可能是扫描件或图片 PDF（本版不支持 OCR）")
    return {
        "pages": pages,
        "page_count": page_count,
        "extracted_pages": len(pages),
        "chars": total,
        "truncated": page_count > len(pages) or total >= max_chars,
        "text": "\n\n".join("第 %d 页\n%s" % (item["page"], item["text"])
                            for item in pages if item["text"]),
    }