"""Document Tools: create/edit Word (.docx), PowerPoint (.pptx), and PDF (.pdf) in workspace/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

from jarvis.workspace_tools import WORKSPACE_DIR, WorkspacePathError, resolve_workspace_path

try:
    from docx import Document as WordDocument
except ImportError:  # pragma: no cover
    WordDocument = None  # type: ignore[assignment]

try:
    from pptx import Presentation
except ImportError:  # pragma: no cover
    Presentation = None  # type: ignore[assignment]

try:
    from fpdf import FPDF
except ImportError:  # pragma: no cover
    FPDF = None  # type: ignore[assignment]

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None  # type: ignore[assignment]


def _ensure_ext(filename: str, ext: str) -> str:
    cleaned = str(filename or "").strip()
    if cleaned and not cleaned.lower().endswith(ext):
        return f"{cleaned}{ext}"
    return cleaned


def _coerce_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(item) for item in value)
    return str(value)


def _strip_inline_markdown(text: str) -> str:
    """Strip common inline Markdown markers without mangling snake_case identifiers."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text


def _latin1_safe(text: str) -> str:
    """Replace common Unicode punctuation so built-in PDF fonts never crash."""
    replacements = {
        "\t": "    ",
        "\u00a0": " ",
        "\u200b": "",
        "\ufeff": "",
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "▪": "-",
        "◦": "-",
        "…": "...",
        "→": "->",
        "←": "<-",
        "↔": "<->",
        "✓": "[x]",
        "✔": "[x]",
        "✗": "[ ]",
        "×": "x",
        "÷": "/",
        "≤": "<=",
        "≥": ">=",
        "≠": "!=",
        "°": " deg",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def create_word_doc(
    filename: str,
    title: str = "",
    content: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create a formatted Word (.docx) file inside workspace/."""
    if WordDocument is None:
        return "python-docx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".docx"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    doc = WordDocument()
    clean_title = _coerce_text(title).strip()
    if clean_title:
        doc.add_heading(clean_title, level=0)

    for line in _coerce_text(content).splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            doc.add_heading(stripped[4:].strip(), level=3)
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:].strip(), level=2)
        elif stripped.startswith("# "):
            doc.add_heading(stripped[2:].strip(), level=1)
        elif stripped.startswith(("- ", "* ")):
            doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
        else:
            doc.add_paragraph(stripped)

    doc.save(str(target))
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Created Word document: workspace/{rel}"


def edit_word_doc(
    filename: str,
    append_text: str = "",
    find_text: str = "",
    replace_text: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Edit an existing Word (.docx) file in workspace/ by replacing or appending text."""
    if WordDocument is None:
        return "python-docx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".docx"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not target.exists():
        return f"Word file '{target.name}' was not found in workspace/."

    doc = WordDocument(str(target))
    changes = 0
    needle = _coerce_text(find_text)
    replacement = _coerce_text(replace_text)

    if needle:
        for para in doc.paragraphs:
            if needle in para.text:
                para.text = para.text.replace(needle, replacement)
                changes += 1
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        if needle in para.text:
                            para.text = para.text.replace(needle, replacement)
                            changes += 1

    appended = _coerce_text(append_text)
    if appended.strip():
        for line in appended.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("### "):
                doc.add_heading(stripped[4:].strip(), level=3)
            elif stripped.startswith("## "):
                doc.add_heading(stripped[3:].strip(), level=2)
            elif stripped.startswith("# "):
                doc.add_heading(stripped[2:].strip(), level=1)
            elif stripped.startswith(("- ", "* ")):
                doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
            else:
                doc.add_paragraph(stripped)
            changes += 1

    doc.save(str(target))
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    if needle and changes == 0 and not appended.strip():
        return f"No matches found for '{needle}' in workspace/{rel}."
    return f"Updated Word document workspace/{rel} ({changes} edit(s) applied)."


def _parse_slides_from_text(content: str, default_title: str) -> list[dict[str, Any]]:
    """Parse '# Slide Title' + '- bullet' markdown text into slide dicts."""
    slides: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("# ", "## ", "### ")):
            if current is not None:
                slides.append(current)
            current = {"heading": line.lstrip("# ").strip(), "bullets": []}
        else:
            if current is None:
                current = {"heading": default_title or "Overview", "bullets": []}
            bullet = line[2:].strip() if line.startswith(("- ", "* ")) else line
            current["bullets"].append(bullet)

    if current is not None:
        slides.append(current)
    return slides


def _normalize_slide_item(item: dict[str, Any]) -> dict[str, Any]:
    heading = item.get("heading") or item.get("title") or item.get("name") or "Slide"
    bullets = (
        item.get("bullets")
        if "bullets" in item
        else item.get("points")
        if "points" in item
        else item.get("items")
        if "items" in item
        else item.get("content")
        if "content" in item
        else item.get("body", [])
    )
    if isinstance(bullets, str):
        bullets = [
            line[2:].strip() if line.strip().startswith(("- ", "* ")) else line.strip()
            for line in bullets.splitlines()
            if line.strip()
        ]
    elif not isinstance(bullets, list):
        bullets = [str(bullets)] if bullets is not None else []
    return {"heading": str(heading), "bullets": bullets}


def create_powerpoint(
    filename: str,
    title: str = "",
    slides: list[dict[str, Any]] | dict[str, Any] | list[str] | str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create a PowerPoint (.pptx) deck inside workspace/ from outline text or slide dicts."""
    if Presentation is None:
        return "python-pptx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    clean_title = _coerce_text(title).strip()
    parsed_slides: list[dict[str, Any]]
    if isinstance(slides, dict):
        parsed_slides = [_normalize_slide_item(slides)]
    elif isinstance(slides, list):
        if all(isinstance(x, str) for x in slides):
            parsed_slides = _parse_slides_from_text("\n".join(str(x) for x in slides), clean_title)
        else:
            parsed_slides = [_normalize_slide_item(x) for x in slides if isinstance(x, dict)]
    else:
        stripped = _coerce_text(slides).strip()
        if stripped.startswith("["):
            try:
                loaded = json.loads(stripped)
                if isinstance(loaded, list):
                    parsed_slides = [
                        _normalize_slide_item(x) for x in loaded if isinstance(x, dict)
                    ]
                else:
                    parsed_slides = []
            except json.JSONDecodeError:
                parsed_slides = _parse_slides_from_text(stripped, clean_title)
        else:
            parsed_slides = _parse_slides_from_text(stripped, clean_title)

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".pptx"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation()

    # Slide 1: Title slide
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    if title_slide.shapes.title is not None:
        title_slide.shapes.title.text = clean_title or "Presentation"
    if len(title_slide.placeholders) > 1:
        title_slide.placeholders[1].text = "Generated by J.A.R.V.I.S."

    # Content slides
    for item in parsed_slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        if slide.shapes.title is not None:
            slide.shapes.title.text = str(item.get("heading", "Slide"))
        bullets = item.get("bullets", [])
        if len(slide.placeholders) > 1:
            body = slide.placeholders[1].text_frame
            body.clear()
            for idx, bullet in enumerate(bullets):
                para = body.paragraphs[0] if idx == 0 else body.add_paragraph()
                para.text = str(bullet)

    prs.save(str(target))
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Created PowerPoint presentation: workspace/{rel} ({len(prs.slides)} slides)."


def _pdf_write_block(pdf: Any, height: float, text: str) -> None:
    """Render a multi-line text block resetting cursor to the left margin for every line."""
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, height, text, new_x="LMARGIN", new_y="NEXT")


def create_pdf(
    filename: str,
    title: str = "",
    content: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create a formatted PDF (.pdf) document inside workspace/."""
    if FPDF is None:
        return "fpdf2 is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".pdf"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        clean_title = _coerce_text(title).strip()
        if clean_title:
            pdf.set_font("Helvetica", "B", 16)
            _pdf_write_block(pdf, 9, _latin1_safe(_strip_inline_markdown(clean_title)))
            pdf.ln(3)

        pdf.set_font("Helvetica", size=11)
        for line in _coerce_text(content).splitlines():
            stripped = line.strip()
            if not stripped:
                pdf.ln(4)
                continue
            if stripped in {"---", "***", "___"}:
                y = pdf.get_y() + 2
                pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
                pdf.ln(5)
                continue
            if stripped.startswith("### "):
                pdf.ln(1)
                pdf.set_font("Helvetica", "B", 12)
                _pdf_write_block(pdf, 7, _latin1_safe(_strip_inline_markdown(stripped[4:].strip())))
                pdf.set_font("Helvetica", size=11)
            elif stripped.startswith(("## ", "# ")):
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 13)
                _pdf_write_block(pdf, 8, _latin1_safe(_strip_inline_markdown(stripped.lstrip("# ").strip())))
                pdf.set_font("Helvetica", size=11)
            elif stripped.startswith(("- ", "* ")):
                bullet_text = f"  - {_strip_inline_markdown(stripped[2:].strip())}"
                _pdf_write_block(pdf, 6.5, _latin1_safe(bullet_text))
            else:
                _pdf_write_block(pdf, 6.5, _latin1_safe(_strip_inline_markdown(stripped)))

        pdf.output(str(target))
    except Exception as exc:
        return f"Could not create PDF '{target.name}': {exc}"

    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Created PDF document: workspace/{rel}"


def read_pdf_text(filename: str, workspace_dir: Path = WORKSPACE_DIR) -> str:
    """Extract text from an existing PDF inside workspace/."""
    if PdfReader is None:
        return "pypdf is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".pdf"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not target.exists():
        return f"PDF file '{target.name}' was not found in workspace/."

    try:
        reader = PdfReader(str(target))
        total_pages = len(reader.pages)
        pages = [page.extract_text() or "" for page in reader.pages[:10]]
    except Exception as exc:
        return f"Could not read PDF '{target.name}': {exc}"

    text = "\n\n".join(p.strip() for p in pages if p.strip())
    if not text:
        return "No extractable text was found in that PDF."
    if len(text) > 4000:
        return text[:4000] + f"\n... (truncated; {total_pages} page(s) total)"
    if total_pages > 10:
        return text + f"\n... (showing first 10 of {total_pages} pages)"
    return text


DOC_TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "create_word_doc": create_word_doc,
    "edit_word_doc": edit_word_doc,
    "create_powerpoint": create_powerpoint,
    "create_pdf": create_pdf,
    "read_pdf_text": read_pdf_text,
}

DOC_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "create_word_doc",
            "description": "Create a new Word (.docx) document inside workspace/ with headings, bullets, and paragraphs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name, e.g. 'report.docx'."},
                    "title": {"type": "string", "description": "Document title heading."},
                    "content": {"type": "string", "description": "Body text (supports # headings and - bullets)."},
                },
                "required": ["filename", "title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_word_doc",
            "description": "Modify an existing Word (.docx) document in workspace/ by replacing text and/or appending paragraphs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Existing .docx filename in workspace/."},
                    "append_text": {"type": "string", "description": "Optional text to append at the end."},
                    "find_text": {"type": "string", "description": "Optional exact text to find."},
                    "replace_text": {"type": "string", "description": "Replacement text for find_text."},
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_powerpoint",
            "description": "Create a PowerPoint (.pptx) presentation in workspace/. Pass slides as '# Slide Title' lines followed by '- bullet' lines.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name, e.g. 'ai_intro.pptx'."},
                    "title": {"type": "string", "description": "Main presentation title."},
                    "slides": {
                        "type": "string",
                        "description": "Slide outline using '# Heading' for each slide and '- bullet' for bullet points.",
                    },
                },
                "required": ["filename", "title", "slides"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_pdf",
            "description": "Create a PDF (.pdf) document inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name, e.g. 'summary.pdf'."},
                    "title": {"type": "string", "description": "PDF title heading."},
                    "content": {"type": "string", "description": "Body content for the PDF."},
                },
                "required": ["filename", "title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_pdf_text",
            "description": "Read and extract text from an existing PDF file inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "PDF filename inside workspace/."}
                },
                "required": ["filename"],
            },
        },
    },
]
