"""Document Tools: create/edit Word (.docx), PowerPoint (.pptx), and PDF (.pdf) in workspace/."""

from __future__ import annotations

import json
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
    cleaned = filename.strip()
    if cleaned and not cleaned.lower().endswith(ext):
        return f"{cleaned}{ext}"
    return cleaned


def _latin1_safe(text: str) -> str:
    """Replace common Unicode punctuation so built-in PDF fonts never crash."""
    replacements = {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "…": "...",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def create_word_doc(
    filename: str,
    title: str,
    content: str,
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
    if title.strip():
        doc.add_heading(title.strip(), level=0)

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("## "):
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

    if find_text:
        for para in doc.paragraphs:
            if find_text in para.text:
                para.text = para.text.replace(find_text, replace_text)
                changes += 1

    if append_text.strip():
        for line in append_text.splitlines():
            if line.strip():
                doc.add_paragraph(line.strip())
                changes += 1

    doc.save(str(target))
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Updated Word document workspace/{rel} ({changes} edit(s) applied)."


def _parse_slides_from_text(content: str, default_title: str) -> list[dict[str, Any]]:
    """Parse '# Slide Title' + '- bullet' markdown text into slide dicts."""
    slides: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("# ", "## ")):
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


def create_powerpoint(
    filename: str,
    title: str,
    slides: list[dict[str, Any]] | str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create a PowerPoint (.pptx) deck inside workspace/ from outline text or slide dicts."""
    if Presentation is None:
        return "python-pptx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    parsed_slides: list[dict[str, Any]]
    if isinstance(slides, str):
        stripped = slides.strip()
        if stripped.startswith("["):
            try:
                loaded = json.loads(stripped)
                parsed_slides = loaded if isinstance(loaded, list) else []
            except json.JSONDecodeError:
                parsed_slides = _parse_slides_from_text(stripped, title)
        else:
            parsed_slides = _parse_slides_from_text(stripped, title)
    else:
        parsed_slides = slides

    try:
        target = resolve_workspace_path(_ensure_ext(filename, ".pptx"), workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation()

    # Slide 1: Title slide
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = title.strip() or "Presentation"
    if len(title_slide.placeholders) > 1:
        title_slide.placeholders[1].text = "Generated by J.A.R.V.I.S."

    # Content slides
    for item in parsed_slides:
        if not isinstance(item, dict):
            continue
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = str(item.get("heading", "Slide"))
        bullets = item.get("bullets", [])
        if isinstance(bullets, str):
            bullets = [bullets]
        body = slide.placeholders[1].text_frame
        body.clear()
        for idx, bullet in enumerate(bullets):
            para = body.paragraphs[0] if idx == 0 else body.add_paragraph()
            para.text = str(bullet)

    prs.save(str(target))
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Created PowerPoint presentation: workspace/{rel} ({len(prs.slides)} slides)."


def create_pdf(
    filename: str,
    title: str,
    content: str,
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
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    if title.strip():
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 10, _latin1_safe(title.strip()))
        pdf.ln(4)

    pdf.set_font("Helvetica", size=11)
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            pdf.ln(4)
            continue
        if stripped.startswith(("# ", "## ")):
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 8, _latin1_safe(stripped.lstrip("# ").strip()))
            pdf.set_font("Helvetica", size=11)
        else:
            pdf.multi_cell(0, 7, _latin1_safe(stripped))

    pdf.output(str(target))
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

    reader = PdfReader(str(target))
    pages = [page.extract_text() or "" for page in reader.pages[:10]]
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    if not text:
        return "No extractable text was found in that PDF."
    return text[:4000]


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
