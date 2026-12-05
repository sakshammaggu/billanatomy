"""Pure-Python real binary PDF fixture generator for testing pdfplumber and PyPDF2."""

from __future__ import annotations

from dataclasses import dataclass, field
import io


_TO_UNICODE_CMAP = """/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Adobe-Identity-UCS def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
1 beginbfchar
<80> <20B9>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end
"""


@dataclass(frozen=True, slots=True)
class PDFTableSpec:
    """Bordered vector table specification rendered at (x, top_y) in PDF points."""

    rows: list[list[str]]
    col_widths: list[float]
    x: float = 40.0
    top_y: float = 650.0
    row_height: float = 20.0
    font_size: int = 9


@dataclass(frozen=True, slots=True)
class PDFPageSpec:
    """Single PDF page composed of positioned text lines and/or bordered vector tables."""

    text_lines: list[tuple[float, float, str]] = field(default_factory=list)
    tables: list[PDFTableSpec] = field(default_factory=list)


def _encode_pdf_text(text: str) -> str:
    """Encode string into PDF literal bytes mapping U+20B9 (`₹`) to byte 0x80."""
    out: list[str] = []
    for ch in text:
        if ch == "₹":
            out.append("\\200")
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "(":
            out.append("\\(")
        elif ch == ")":
            out.append("\\)")
        elif 32 <= ord(ch) <= 126:
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def _render_page_stream(page: PDFPageSpec) -> bytes:
    """Build PDF content stream operators for text lines and vector-bordered tables."""
    ops: list[str] = []

    for x, y, text in page.text_lines:
        encoded = _encode_pdf_text(text)
        ops.append(f"BT /F1 10 Tf {x:.2f} {y:.2f} Td ({encoded}) Tj ET")

    for table in page.tables:
        if not table.rows:
            continue
        num_rows = len(table.rows)
        total_w = sum(table.col_widths)
        total_h = num_rows * table.row_height
        bottom_y = table.top_y - total_h

        # Draw outer & inner grid strokes for pdfplumber extract_tables()
        ops.append("0.5 w 0 0 0 RG")
        for r_idx in range(num_rows + 1):
            y_line = table.top_y - r_idx * table.row_height
            ops.append(f"{table.x:.2f} {y_line:.2f} m {table.x + total_w:.2f} {y_line:.2f} l S")

        cur_x = table.x
        ops.append(f"{cur_x:.2f} {bottom_y:.2f} m {cur_x:.2f} {table.top_y:.2f} l S")
        for width in table.col_widths:
            cur_x += width
            ops.append(f"{cur_x:.2f} {bottom_y:.2f} m {cur_x:.2f} {table.top_y:.2f} l S")

        # Draw cell text safely inside each cell
        for r_idx, row in enumerate(table.rows):
            cell_y = table.top_y - (r_idx * table.row_height) - (table.row_height * 0.7)
            cell_x = table.x + 4.0
            for c_idx, width in enumerate(table.col_widths):
                val = row[c_idx] if c_idx < len(row) else ""
                if val:
                    encoded = _encode_pdf_text(val)
                    ops.append(
                        f"BT /F1 {table.font_size} Tf {cell_x:.2f} {cell_y:.2f} Td ({encoded}) Tj ET"
                    )
                cell_x += width

    return "\n".join(ops).encode("latin-1")


def build_pdf_bytes(
    pages: list[PDFPageSpec],
    *,
    password: str | None = None,
) -> bytes:
    """Assemble a valid multi-page PDF 1.4 document with optional encryption."""
    objects: list[bytes] = []

    def _add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog (placeholder updated after Pages id known), 2: Pages
    catalog_idx = _add_obj(b"")
    pages_idx = _add_obj(b"")

    # 3: ToUnicode CMap, 4: Encoding, 5: Font
    cmap_bytes = _TO_UNICODE_CMAP.encode("ascii")
    cmap_id = _add_obj(
        f"<< /Length {len(cmap_bytes)} >>\nstream\n".encode("ascii")
        + cmap_bytes
        + b"\nendstream"
    )
    enc_id = _add_obj(
        b"<< /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 /Euro] >>"
    )
    font_id = _add_obj(
        f"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding {enc_id} 0 R /ToUnicode {cmap_id} 0 R >>".encode(
            "ascii"
        )
    )

    page_ids: list[int] = []
    for page in pages:
        stream_data = _render_page_stream(page)
        content_id = _add_obj(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream"
        )
        page_id = _add_obj(
            f"<< /Type /Page /Parent {pages_idx} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode(
                "ascii"
            )
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_idx - 1] = f"<< /Type /Catalog /Pages {pages_idx} 0 R >>".encode("ascii")
    objects[pages_idx - 1] = (
        f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")
    )

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{obj_num} 0 obj\n".encode("ascii"))
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_idx} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    raw_pdf = buf.getvalue()

    if password is not None:
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            from PyPDF2 import PdfReader, PdfWriter

        reader = PdfReader(io.BytesIO(raw_pdf))
        writer = PdfWriter()
        for pg in reader.pages:
            writer.add_page(pg)
        writer.encrypt(password)
        enc_buf = io.BytesIO()
        writer.write(enc_buf)
        return enc_buf.getvalue()

    return raw_pdf


def make_text_pdf(lines: list[str], *, password: str | None = None) -> bytes:
    """Create a simple single-page text PDF from top-down lines."""
    positioned = [(40.0, 750.0 - idx * 16.0, line) for idx, line in enumerate(lines)]
    return build_pdf_bytes([PDFPageSpec(text_lines=positioned)], password=password)
