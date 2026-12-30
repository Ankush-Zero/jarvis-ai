"""Document Tools: create, read, and edit Word (.docx), PowerPoint (.pptx), and PDF (.pdf)
in Documents, Desktop, Downloads, OneDrive Documents, or workspace/."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from jarvis.pc_nav import (
    UserPathError,
    format_display_path,
    resolve_user_target_path,
)
from jarvis.workspace_tools import WORKSPACE_DIR, WorkspacePathError, resolve_workspace_path

try:
    from docx import Document as WordDocument
except ImportError:  # pragma: no cover
    WordDocument = None  # type: ignore[assignment]

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Inches, Pt
except ImportError:  # pragma: no cover
    Presentation = None  # type: ignore[assignment]
    RGBColor = None  # type: ignore[assignment]
    MSO_SHAPE = None  # type: ignore[assignment]
    MSO_ANCHOR = None  # type: ignore[assignment]
    PP_ALIGN = None  # type: ignore[assignment]
    Inches = None  # type: ignore[assignment]
    Pt = None  # type: ignore[assignment]

try:
    from fpdf import FPDF
except ImportError:  # pragma: no cover
    FPDF = None  # type: ignore[assignment]

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None  # type: ignore[assignment]

_USER_FOLDER_PREFIXES = {
    "documents",
    "docs",
    "my documents",
    "onedrive_documents",
    "onedrive documents",
    "desktop",
    "downloads",
    "pictures",
    "music",
    "videos",
    "home",
}

_PPT_THEMES: dict[str, dict[str, str]] = {
    "dark_tech": {
        "bg": "#0B1220",
        "card": "#131F35",
        "card_border": "#243B5E",
        "accent": "#38BDF8",
        "accent_alt": "#818CF8",
        "title": "#F8FAFC",
        "body": "#E2E8F0",
        "muted": "#94A3B8",
        "divider": "#1E3A5F",
    },
    "corporate": {
        "bg": "#F8FAFC",
        "card": "#FFFFFF",
        "card_border": "#CBD5E1",
        "accent": "#0284C7",
        "accent_alt": "#0F2942",
        "title": "#0F172A",
        "body": "#1E293B",
        "muted": "#64748B",
        "divider": "#CBD5E1",
    },
    "emerald": {
        "bg": "#071A17",
        "card": "#0F2E28",
        "card_border": "#1B4D42",
        "accent": "#34D399",
        "accent_alt": "#10B981",
        "title": "#ECFDF5",
        "body": "#D1FAE5",
        "muted": "#6EE7B7",
        "divider": "#134E4A",
    },
    "sunset": {
        "bg": "#18121E",
        "card": "#261C30",
        "card_border": "#423152",
        "accent": "#F59E0B",
        "accent_alt": "#FB7185",
        "title": "#FFFBEB",
        "body": "#F1F5F9",
        "muted": "#CBD5E1",
        "divider": "#4C355A",
    },
    "minimal": {
        "bg": "#FFFFFF",
        "card": "#F1F5F9",
        "card_border": "#E2E8F0",
        "accent": "#4F46E5",
        "accent_alt": "#6366F1",
        "title": "#111827",
        "body": "#374151",
        "muted": "#6B7280",
        "divider": "#E5E7EB",
    },
}


def _hex_to_rgb(hex_color: str) -> Any:
    cleaned = hex_color.lstrip("#")
    return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _ensure_ext(filename: str, ext: str) -> str:
    cleaned = str(filename or "").strip().strip('"').strip("'")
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


def _unwrap_code_fence(text: str) -> str:
    stripped = text.strip()
    match = re.match(r"^```[a-zA-Z0-9_-]*\s*\n(.*?)\n```$", stripped, flags=re.DOTALL)
    if match:
        return match.group(1).strip()
    return stripped


def _resolve_doc_target(
    filename: str,
    ext: str,
    *,
    location: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    home_dir: Path | None = None,
    must_exist: bool = False,
    allow_write: bool = False,
) -> Path:
    """Resolve a document path in user folders (Documents/Desktop/Downloads) or workspace/."""
    with_ext = _ensure_ext(filename, ext)
    if not with_ext:
        raise WorkspacePathError("Filename cannot be empty.")

    loc = str(location or "").strip()
    candidate = Path(with_ext)
    first_part = candidate.parts[0].lower() if len(candidate.parts) > 1 else ""
    targets_user_space = (
        bool(loc)
        or with_ext.startswith("~")
        or candidate.is_absolute()
        or with_ext.startswith(("/", "\\"))
        or first_part in _USER_FOLDER_PREFIXES
    )

    if targets_user_space:
        return resolve_user_target_path(
            with_ext,
            location=loc,
            home_dir=home_dir,
            workspace_dir=workspace_dir,
            must_exist=must_exist,
            allow_write=allow_write,
            default_to_workspace=True,
        )

    ws_target = resolve_workspace_path(with_ext, workspace_dir)
    if must_exist and not ws_target.exists():
        # Also look in Documents / OneDrive\Documents if the user asks to edit/read by bare filename.
        try:
            user_target = resolve_user_target_path(
                with_ext,
                location="documents",
                home_dir=home_dir,
                workspace_dir=workspace_dir,
                must_exist=True,
                allow_write=allow_write,
            )
            if user_target.exists():
                return user_target
        except UserPathError:
            pass
    return ws_target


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
        "▸": ">",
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


def _add_word_formatted_paragraph(doc: Any, text: str, style: str | None = None) -> None:
    """Add a Word paragraph supporting inline **bold** segments."""
    para = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    segments = re.split(r"(\*\*[^*]+\*\*)", text)
    for seg in segments:
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            run = para.add_run(seg[2:-2])
            run.bold = True
        else:
            para.add_run(_strip_inline_markdown(seg))


def create_word_doc(
    filename: str,
    title: str = "",
    content: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Create a formatted Word (.docx) file in Documents, Desktop, Downloads, or workspace/."""
    if WordDocument is None:
        return "python-docx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".docx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            allow_write=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    doc = WordDocument()
    clean_title = _strip_inline_markdown(_coerce_text(title).strip())
    if clean_title:
        doc.add_heading(clean_title, level=0)

    for line in _coerce_text(content).splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            doc.add_heading(_strip_inline_markdown(stripped[4:].strip()), level=3)
        elif stripped.startswith("## "):
            doc.add_heading(_strip_inline_markdown(stripped[3:].strip()), level=2)
        elif stripped.startswith("# "):
            doc.add_heading(_strip_inline_markdown(stripped[2:].strip()), level=1)
        elif stripped.startswith(("- ", "* ", "• ")):
            _add_word_formatted_paragraph(doc, stripped[2:].strip(), style="List Bullet")
        else:
            _add_word_formatted_paragraph(doc, stripped)

    doc.save(str(target))
    return f"Created Word document: {format_display_path(target, workspace_dir)}"


def read_word_doc(
    filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Read text and tables from an existing Word (.docx) document."""
    if WordDocument is None:
        return "python-docx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".docx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            must_exist=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    if not target.exists():
        return f"Word file '{target.name}' was not found."

    try:
        doc = WordDocument(str(target))
        lines: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            lines.append("[Table]")
            for row in table.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    except Exception as exc:
        return f"Could not read Word document '{target.name}': {exc}"

    text = "\n".join(lines).strip()
    if not text:
        return f"Word document '{target.name}' has no extractable text."
    if len(text) > 8000:
        return text[:8000] + "\n... (truncated)"
    return text


def edit_word_doc(
    filename: str,
    append_text: str = "",
    find_text: str = "",
    replace_text: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Edit an existing Word (.docx) file in Documents, Desktop, Downloads, or workspace/."""
    if WordDocument is None:
        return "python-docx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".docx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            must_exist=True,
            allow_write=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    if not target.exists():
        return f"Word file '{target.name}' was not found."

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
                doc.add_heading(_strip_inline_markdown(stripped[4:].strip()), level=3)
            elif stripped.startswith("## "):
                doc.add_heading(_strip_inline_markdown(stripped[3:].strip()), level=2)
            elif stripped.startswith("# "):
                doc.add_heading(_strip_inline_markdown(stripped[2:].strip()), level=1)
            elif stripped.startswith(("- ", "* ", "• ")):
                _add_word_formatted_paragraph(doc, stripped[2:].strip(), style="List Bullet")
            else:
                _add_word_formatted_paragraph(doc, stripped)
            changes += 1

    doc.save(str(target))
    display = format_display_path(target, workspace_dir)
    if needle and changes == 0 and not appended.strip():
        return f"No matches found for '{needle}' in {display}."
    return f"Updated Word document {display} ({changes} edit(s) applied)."


def _parse_bullet_line(line: str) -> tuple[bool, str]:
    """Detect bullet/numbered prefix and return (is_bullet, clean_text)."""
    if re.match(r"^[-*•◦▪▸]\s+", line):
        return True, re.sub(r"^[-*•◦▪▸]\s+", "", line).strip()
    if re.match(r"^\d+[.)]\s+", line):
        return True, re.sub(r"^\d+[.)]\s+", "", line).strip()
    return False, line.strip()


def _parse_slides_from_text(content: str, default_title: str) -> list[dict[str, Any]]:
    """Parse '# Heading', 'Slide 1: Title', bullets, and 'Notes:' into slide dicts."""
    slides: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    unwrapped = _unwrap_code_fence(content)

    for raw_line in unwrapped.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        cleaned_heading_check = _strip_inline_markdown(line)
        slide_label_match = re.match(r"^slide\s+\d+\s*[:\-–—]\s*(.+)$", cleaned_heading_check, re.IGNORECASE)
        if line.startswith(("# ", "## ", "### ")):
            if current is not None:
                slides.append(current)
            heading = _strip_inline_markdown(line.lstrip("# ").strip())
            heading = re.sub(r"^slide\s+\d+\s*[:\-–—]\s*", "", heading, flags=re.IGNORECASE).strip() or heading
            current = {"heading": heading, "bullets": [], "notes": ""}
            continue
        if slide_label_match:
            if current is not None:
                slides.append(current)
            current = {"heading": slide_label_match.group(1).strip(), "bullets": [], "notes": ""}
            continue

        note_match = re.match(r"^(?:speaker\s+)?notes?\s*:\s*(.+)$", cleaned_heading_check, re.IGNORECASE)
        if note_match and current is not None:
            note_text = note_match.group(1).strip()
            current["notes"] = f"{current['notes']}\n{note_text}".strip() if current["notes"] else note_text
            continue

        if current is None:
            current = {"heading": default_title or "Overview", "bullets": [], "notes": ""}
        _is_bullet, bullet = _parse_bullet_line(line)
        cleaned_bullet = _strip_inline_markdown(bullet)
        if cleaned_bullet:
            current["bullets"].append(cleaned_bullet)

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
        parsed_bullets: list[str] = []
        for raw in bullets.splitlines():
            s = raw.strip()
            if not s:
                continue
            _, cleaned = _parse_bullet_line(s)
            parsed_bullets.append(_strip_inline_markdown(cleaned))
        bullets = parsed_bullets
    elif isinstance(bullets, list):
        bullets = [_strip_inline_markdown(str(b).strip()) for b in bullets if str(b).strip()]
    else:
        bullets = [_strip_inline_markdown(str(bullets))] if bullets is not None else []

    notes = item.get("notes") or item.get("speaker_notes") or ""
    return {
        "heading": _strip_inline_markdown(str(heading).strip()) or "Slide",
        "bullets": bullets,
        "notes": _coerce_text(notes).strip(),
    }


def _parse_slides_input(
    slides: list[dict[str, Any]] | dict[str, Any] | list[str] | str,
    default_title: str,
) -> list[dict[str, Any]]:
    if isinstance(slides, dict):
        return [_normalize_slide_item(slides)]
    if isinstance(slides, list):
        if all(isinstance(x, str) for x in slides):
            return _parse_slides_from_text("\n".join(str(x) for x in slides), default_title)
        return [_normalize_slide_item(x) for x in slides if isinstance(x, dict)]

    stripped = _unwrap_code_fence(_coerce_text(slides))
    if stripped.startswith("["):
        try:
            loaded = json.loads(stripped)
            if isinstance(loaded, list):
                return [_normalize_slide_item(x) for x in loaded if isinstance(x, dict)]
        except json.JSONDecodeError:
            pass
    if stripped.startswith("{"):
        try:
            loaded_obj = json.loads(stripped)
            if isinstance(loaded_obj, dict):
                if isinstance(loaded_obj.get("slides"), list):
                    return [
                        _normalize_slide_item(x)
                        for x in loaded_obj["slides"]
                        if isinstance(x, dict)
                    ]
                return [_normalize_slide_item(loaded_obj)]
        except json.JSONDecodeError:
            pass
    return _parse_slides_from_text(stripped, default_title)


def _get_theme(theme_name: str) -> dict[str, str]:
    key = str(theme_name or "dark_tech").strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "dark": "dark_tech",
        "tech": "dark_tech",
        "jarvis": "dark_tech",
        "blue": "corporate",
        "business": "corporate",
        "light": "corporate",
        "green": "emerald",
        "warm": "sunset",
        "amber": "sunset",
        "clean": "minimal",
        "white": "minimal",
    }
    return _PPT_THEMES.get(aliases.get(key, key), _PPT_THEMES["dark_tech"])


def _set_slide_bg(slide: Any, hex_color: str) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = _hex_to_rgb(hex_color)


def _add_rect(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_hex: str,
    border_hex: str | None = None,
    rounded: bool = False,
) -> Any:
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _hex_to_rgb(fill_hex)
    if border_hex:
        shape.line.color.rgb = _hex_to_rgb(border_hex)
        shape.line.width = Pt(1.0)
    else:
        shape.line.fill.background()
    return shape


def _write_bullet_list(
    tf: Any,
    bullets: list[str],
    theme: dict[str, str],
    font_size: int,
) -> None:
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Inches(0.28)
    tf.margin_right = Inches(0.24)
    tf.margin_top = Inches(0.22)
    tf.margin_bottom = Inches(0.18)

    space_after = 12 if len(bullets) <= 4 else 9
    for idx, bullet in enumerate(bullets):
        para = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        para.space_after = Pt(space_after)
        para.line_spacing = 1.18
        para.alignment = PP_ALIGN.LEFT

        marker = para.add_run()
        marker.text = "▸  "
        marker.font.name = "Calibri"
        marker.font.size = Pt(font_size)
        marker.font.bold = True
        marker.font.color.rgb = _hex_to_rgb(theme["accent"])

        # Bold lead-in label when formatted like "Key Term: explanation"
        label_match = re.match(r"^([^:]{2,36}:)\s+(.+)$", bullet)
        if label_match:
            lead = para.add_run()
            lead.text = label_match.group(1) + " "
            lead.font.name = "Calibri"
            lead.font.size = Pt(font_size)
            lead.font.bold = True
            lead.font.color.rgb = _hex_to_rgb(theme["title"])

            rest = para.add_run()
            rest.text = label_match.group(2)
            rest.font.name = "Calibri"
            rest.font.size = Pt(font_size)
            rest.font.color.rgb = _hex_to_rgb(theme["body"])
        else:
            run = para.add_run()
            run.text = bullet
            run.font.name = "Calibri"
            run.font.size = Pt(font_size)
            run.font.color.rgb = _hex_to_rgb(theme["body"])


def _render_title_slide(
    slide: Any,
    title: str,
    subtitle: str,
    total_slides: int,
    theme: dict[str, str],
) -> None:
    _set_slide_bg(slide, theme["bg"])

    # Geometric accent panels on the right
    _add_rect(slide, 10.65, 0.0, 2.683, 7.5, theme["card"])
    _add_rect(slide, 10.55, 0.0, 0.10, 7.5, theme["accent"])
    _add_rect(slide, 11.15, 1.35, 1.65, 0.12, theme["accent_alt"])
    _add_rect(slide, 11.15, 1.68, 1.05, 0.12, theme["accent"])

    # Top accent bar on main canvas
    _add_rect(slide, 0.85, 1.85, 1.4, 0.10, theme["accent"])

    title_text = title or "Presentation"
    title_size = 44 if len(title_text) <= 28 else 36 if len(title_text) <= 50 else 30
    title_box = slide.shapes.add_textbox(Inches(0.85), Inches(2.15), Inches(9.2), Inches(2.4))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    run = p.add_run()
    run.text = title_text
    run.font.name = "Calibri"
    run.font.size = Pt(title_size)
    run.font.bold = True
    run.font.color.rgb = _hex_to_rgb(theme["title"])

    sub_text = subtitle.strip() or "Prepared by J.A.R.V.I.S."
    sub_box = slide.shapes.add_textbox(Inches(0.85), Inches(4.55), Inches(8.8), Inches(1.0))
    stf = sub_box.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    srun = sp.add_run()
    srun.text = sub_text
    srun.font.name = "Calibri"
    srun.font.size = Pt(20)
    srun.font.color.rgb = _hex_to_rgb(theme["muted"])

    meta = f"{datetime.now().strftime('%B %d, %Y')}  •  {total_slides} Slides"
    meta_box = slide.shapes.add_textbox(Inches(0.85), Inches(6.55), Inches(8.0), Inches(0.45))
    mp = meta_box.text_frame.paragraphs[0]
    mrun = mp.add_run()
    mrun.text = meta
    mrun.font.name = "Calibri"
    mrun.font.size = Pt(12)
    mrun.font.color.rgb = _hex_to_rgb(theme["muted"])


def _render_section_slide(
    slide: Any,
    heading: str,
    deck_title: str,
    slide_num: int,
    total_slides: int,
    theme: dict[str, str],
) -> None:
    _set_slide_bg(slide, theme["bg"])
    _add_rect(slide, 0.0, 2.35, 13.333, 2.75, theme["card"])
    _add_rect(slide, 0.0, 2.35, 0.16, 2.75, theme["accent"])

    label_box = slide.shapes.add_textbox(Inches(0.95), Inches(2.75), Inches(6.0), Inches(0.45))
    lp = label_box.text_frame.paragraphs[0]
    lrun = lp.add_run()
    lrun.text = f"SECTION  •  SLIDE {slide_num:02d}"
    lrun.font.name = "Calibri"
    lrun.font.size = Pt(12)
    lrun.font.bold = True
    lrun.font.color.rgb = _hex_to_rgb(theme["accent"])

    hbox = slide.shapes.add_textbox(Inches(0.95), Inches(3.25), Inches(11.4), Inches(1.4))
    htf = hbox.text_frame
    htf.word_wrap = True
    hp = htf.paragraphs[0]
    hrun = hp.add_run()
    hrun.text = heading
    hrun.font.name = "Calibri"
    hrun.font.size = Pt(38 if len(heading) <= 36 else 30)
    hrun.font.bold = True
    hrun.font.color.rgb = _hex_to_rgb(theme["title"])

    _add_slide_footer(slide, deck_title, slide_num, total_slides, theme)


def _add_slide_footer(
    slide: Any,
    deck_title: str,
    slide_num: int,
    total_slides: int,
    theme: dict[str, str],
) -> None:
    _add_rect(slide, 0.75, 6.92, 11.83, 0.018, theme["divider"])
    f_left = slide.shapes.add_textbox(Inches(0.75), Inches(7.00), Inches(8.8), Inches(0.35))
    flp = f_left.text_frame.paragraphs[0]
    flrun = flp.add_run()
    flrun.text = deck_title or "Presentation"
    flrun.font.name = "Calibri"
    flrun.font.size = Pt(10)
    flrun.font.color.rgb = _hex_to_rgb(theme["muted"])

    f_right = slide.shapes.add_textbox(Inches(10.7), Inches(7.00), Inches(1.88), Inches(0.35))
    frp = f_right.text_frame.paragraphs[0]
    frp.alignment = PP_ALIGN.RIGHT
    frrun = frp.add_run()
    frrun.text = f"{slide_num} / {total_slides}"
    frrun.font.name = "Calibri"
    frrun.font.size = Pt(10)
    frrun.font.bold = True
    frrun.font.color.rgb = _hex_to_rgb(theme["accent"])


def _render_content_slide(
    slide: Any,
    item: dict[str, Any],
    deck_title: str,
    slide_num: int,
    total_slides: int,
    theme: dict[str, str],
) -> None:
    heading = str(item.get("heading", "Slide")).strip() or "Slide"
    bullets = [str(b).strip() for b in item.get("bullets", []) if str(b).strip()]
    notes = str(item.get("notes", "")).strip()

    if not bullets:
        _render_section_slide(slide, heading, deck_title, slide_num, total_slides, theme)
    else:
        _set_slide_bg(slide, theme["bg"])
        # Top accent stripe
        _add_rect(slide, 0.0, 0.0, 13.333, 0.12, theme["accent"])

        # Slide title
        title_box = slide.shapes.add_textbox(Inches(0.75), Inches(0.45), Inches(10.6), Inches(0.95))
        ttf = title_box.text_frame
        ttf.word_wrap = True
        tp = ttf.paragraphs[0]
        trun = tp.add_run()
        trun.text = heading
        trun.font.name = "Calibri"
        trun.font.size = Pt(30 if len(heading) <= 44 else 25)
        trun.font.bold = True
        trun.font.color.rgb = _hex_to_rgb(theme["title"])

        # Slide number badge top-right
        badge = _add_rect(slide, 11.68, 0.50, 0.90, 0.44, theme["card"], border_hex=theme["card_border"], rounded=True)
        bp = badge.text_frame.paragraphs[0]
        bp.alignment = PP_ALIGN.CENTER
        brun = bp.add_run()
        brun.text = f"{slide_num:02d}"
        brun.font.name = "Calibri"
        brun.font.size = Pt(14)
        brun.font.bold = True
        brun.font.color.rgb = _hex_to_rgb(theme["accent"])

        # Accent underline below title
        _add_rect(slide, 0.75, 1.38, 1.65, 0.06, theme["accent"])
        _add_rect(slide, 2.45, 1.40, 10.13, 0.02, theme["divider"])

        total_chars = sum(len(b) for b in bullets)
        if len(bullets) >= 6:
            mid = (len(bullets) + 1) // 2
            left_bullets = bullets[:mid]
            right_bullets = bullets[mid:]
            font_size = 15 if total_chars > 520 or len(bullets) > 8 else 17

            left_card = _add_rect(slide, 0.75, 1.78, 5.72, 4.82, theme["card"], border_hex=theme["card_border"], rounded=True)
            right_card = _add_rect(slide, 6.86, 1.78, 5.72, 4.82, theme["card"], border_hex=theme["card_border"], rounded=True)
            _write_bullet_list(left_card.text_frame, left_bullets, theme, font_size)
            _write_bullet_list(right_card.text_frame, right_bullets, theme, font_size)
        else:
            font_size = 20 if len(bullets) <= 4 and total_chars < 260 else 18 if total_chars < 460 else 16
            card = _add_rect(slide, 0.75, 1.78, 11.83, 4.82, theme["card"], border_hex=theme["card_border"], rounded=True)
            _write_bullet_list(card.text_frame, bullets, theme, font_size)

        _add_slide_footer(slide, deck_title, slide_num, total_slides, theme)

    if notes:
        notes_frame = slide.notes_slide.notes_text_frame
        notes_frame.text = notes


def create_powerpoint(
    filename: str,
    title: str = "",
    slides: list[dict[str, Any]] | dict[str, Any] | list[str] | str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    subtitle: str = "",
    theme: str = "dark_tech",
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Create a polished, 16:9 widescreen PowerPoint (.pptx) deck in Documents, Desktop, or workspace/."""
    if Presentation is None:
        return "python-pptx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    clean_title = _strip_inline_markdown(_coerce_text(title).strip())
    parsed_slides = _parse_slides_input(slides, clean_title)
    if not parsed_slides:
        parsed_slides = [
            {
                "heading": "Overview",
                "bullets": [f"Key highlights and structure for {clean_title or 'this presentation'}."],
                "notes": "",
            }
        ]

    try:
        target = _resolve_doc_target(
            filename,
            ".pptx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            allow_write=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    palette = _get_theme(theme)
    blank_layout = prs.slide_layouts[6]
    total_slides = 1 + len(parsed_slides)

    # Slide 1: Styled Title Slide
    title_slide = prs.slides.add_slide(blank_layout)
    _render_title_slide(title_slide, clean_title, _coerce_text(subtitle), total_slides, palette)

    # Content / Section Slides
    for idx, item in enumerate(parsed_slides, start=2):
        slide = prs.slides.add_slide(blank_layout)
        _render_content_slide(slide, item, clean_title, idx, total_slides, palette)

    prs.save(str(target))
    display = format_display_path(target, workspace_dir)
    return f"Created PowerPoint presentation: {display} ({len(prs.slides)} slides, theme='{theme or 'dark_tech'}')."


def read_powerpoint(
    filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Read slide titles, body text, tables, and speaker notes from a PowerPoint (.pptx) file."""
    if Presentation is None:
        return "python-pptx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".pptx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            must_exist=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    if not target.exists():
        return f"PowerPoint file '{target.name}' was not found."

    try:
        prs = Presentation(str(target))
    except Exception as exc:
        return f"Could not read PowerPoint '{target.name}': {exc}"

    parts = [
        f"Presentation: {format_display_path(target, workspace_dir)} "
        f"({len(prs.slides)} slides, {prs.slide_width.inches:.1f}x{prs.slide_height.inches:.1f} in)"
    ]
    for idx, slide in enumerate(prs.slides, start=1):
        texts: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt:
                    texts.append(txt)
            elif shape.has_table:
                for row in shape.table.rows:
                    row_txt = " | ".join(cell.text.strip() for cell in row.cells)
                    if row_txt.strip(" |"):
                        texts.append(row_txt)
        notes_text = ""
        if slide.has_notes_slide:
            notes_text = slide.notes_slide.notes_text_frame.text.strip()
        slide_block = f"\n--- Slide {idx} ---\n" + ("\n".join(texts) if texts else "(blank)")
        if notes_text:
            slide_block += f"\n[Notes] {notes_text}"
        parts.append(slide_block)

    output = "\n".join(parts)
    if len(output) > 10000:
        return output[:10000] + "\n... (truncated)"
    return output


def _delete_slide_by_index(prs: Any, zero_based_idx: int) -> None:
    xml_slides = prs.slides._sldIdLst
    sld_id = xml_slides[zero_based_idx]
    r_id = sld_id.rId
    prs.part.drop_rel(r_id)
    xml_slides.remove(sld_id)


def _clear_slide_shapes(slide: Any) -> None:
    sp_tree = slide.shapes._spTree
    for child in list(sp_tree):
        tag = child.tag.rsplit("}", 1)[-1]
        if tag in {"sp", "pic", "graphicFrame", "grpSp", "cxnSp"}:
            sp_tree.remove(child)


def _replace_text_in_text_frame(tf: Any, needle: str, replacement: str) -> int:
    count = 0
    for para in tf.paragraphs:
        if needle not in para.text:
            continue
        replaced_in_run = False
        for run in para.runs:
            if needle in run.text:
                run.text = run.text.replace(needle, replacement)
                replaced_in_run = True
        if not replaced_in_run:
            para.text = para.text.replace(needle, replacement)
        count += 1
    return count


def edit_powerpoint(
    filename: str,
    find_text: str = "",
    replace_text: str = "",
    append_slides: str | list[dict[str, Any]] = "",
    slide_number: int = 0,
    new_title: str = "",
    new_bullets: str | list[str] = "",
    speaker_notes: str = "",
    delete_slide_number: int = 0,
    theme: str = "dark_tech",
    location: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    home_dir: Path | None = None,
) -> str:
    """Edit an existing PowerPoint (.pptx) deck: replace text, update a slide, append slides, or delete a slide."""
    if Presentation is None:
        return "python-pptx is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".pptx",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            must_exist=True,
            allow_write=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    if not target.exists():
        return f"PowerPoint file '{target.name}' was not found."

    prs = Presentation(str(target))
    palette = _get_theme(theme)
    changes = 0
    notes: list[str] = []

    needle = _coerce_text(find_text)
    replacement = _coerce_text(replace_text)
    if needle:
        replaced = 0
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    replaced += _replace_text_in_text_frame(shape.text_frame, needle, replacement)
                elif shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            replaced += _replace_text_in_text_frame(cell.text_frame, needle, replacement)
            if slide.has_notes_slide:
                replaced += _replace_text_in_text_frame(
                    slide.notes_slide.notes_text_frame, needle, replacement
                )
        changes += replaced
        notes.append(f"replaced text in {replaced} block(s)")

    target_slide_num = int(slide_number or 0)
    if target_slide_num > 0:
        if target_slide_num > len(prs.slides):
            return f"Slide {target_slide_num} does not exist (presentation has {len(prs.slides)} slides)."
        slide = prs.slides[target_slide_num - 1]
        clean_new_title = _strip_inline_markdown(_coerce_text(new_title).strip())
        bullet_list: list[str] = []
        if isinstance(new_bullets, list):
            bullet_list = [_strip_inline_markdown(str(b).strip()) for b in new_bullets if str(b).strip()]
        elif _coerce_text(new_bullets).strip():
            for raw in _coerce_text(new_bullets).splitlines():
                s = raw.strip()
                if not s:
                    continue
                _, cleaned = _parse_bullet_line(s)
                bullet_list.append(_strip_inline_markdown(cleaned))

        if clean_new_title or bullet_list:
            existing_title = ""
            if slide.shapes.title is not None and slide.shapes.title.text.strip():
                existing_title = slide.shapes.title.text.strip()
            else:
                for shp in slide.shapes:
                    if shp.has_text_frame and shp.text_frame.text.strip():
                        existing_title = shp.text_frame.text.strip()
                        break

            deck_title = ""
            if prs.slides and prs.slides[0].shapes.title is not None:
                deck_title = prs.slides[0].shapes.title.text.strip()

            _clear_slide_shapes(slide)
            _render_content_slide(
                slide,
                {
                    "heading": clean_new_title or existing_title or f"Slide {target_slide_num}",
                    "bullets": bullet_list,
                    "notes": _coerce_text(speaker_notes).strip(),
                },
                deck_title or target.stem,
                target_slide_num,
                len(prs.slides),
                palette,
            )
            changes += 1
            notes.append(f"updated slide {target_slide_num}")
        elif _coerce_text(speaker_notes).strip():
            slide.notes_slide.notes_text_frame.text = _coerce_text(speaker_notes).strip()
            changes += 1
            notes.append(f"updated notes on slide {target_slide_num}")

    has_append = bool(append_slides) if isinstance(append_slides, list) else bool(_coerce_text(append_slides).strip())
    if has_append:
        new_items = _parse_slides_input(append_slides, "New Slide")
        blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]
        projected_total = len(prs.slides) + len(new_items)
        deck_title = target.stem
        for item in new_items:
            slide = prs.slides.add_slide(blank_layout)
            _render_content_slide(slide, item, deck_title, len(prs.slides), projected_total, palette)
        changes += len(new_items)
        notes.append(f"added {len(new_items)} slide(s)")

    del_num = int(delete_slide_number or 0)
    if del_num > 0:
        if del_num > len(prs.slides):
            return f"Cannot delete slide {del_num} (presentation has {len(prs.slides)} slides)."
        if len(prs.slides) <= 1:
            return "Cannot delete the only remaining slide in a presentation."
        _delete_slide_by_index(prs, del_num - 1)
        changes += 1
        notes.append(f"deleted slide {del_num}")

    display = format_display_path(target, workspace_dir)
    if changes == 0:
        if needle:
            return f"No matches found for '{needle}' in {display}."
        return "Provide find_text, append_slides, slide_number, or delete_slide_number to edit the presentation."

    prs.save(str(target))
    summary = ", ".join(notes) if notes else f"{changes} edit(s)"
    return f"Updated PowerPoint {display}: {summary} (now {len(prs.slides)} slides)."


def _pdf_write_block(pdf: Any, height: float, text: str) -> None:
    """Render a multi-line text block resetting cursor to the left margin for every line."""
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, height, text, new_x="LMARGIN", new_y="NEXT")


def create_pdf(
    filename: str,
    title: str = "",
    content: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Create a formatted PDF (.pdf) document in Documents, Desktop, Downloads, or workspace/."""
    if FPDF is None:
        return "fpdf2 is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".pdf",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            allow_write=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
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
            elif stripped.startswith(("- ", "* ", "• ")):
                bullet_text = f"  - {_strip_inline_markdown(stripped[2:].strip())}"
                _pdf_write_block(pdf, 6.5, _latin1_safe(bullet_text))
            else:
                _pdf_write_block(pdf, 6.5, _latin1_safe(_strip_inline_markdown(stripped)))

        pdf.output(str(target))
    except Exception as exc:
        return f"Could not create PDF '{target.name}': {exc}"

    return f"Created PDF document: {format_display_path(target, workspace_dir)}"


def read_pdf_text(
    filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Extract text from an existing PDF in Documents, Desktop, Downloads, or workspace/."""
    if PdfReader is None:
        return "pypdf is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"

    try:
        target = _resolve_doc_target(
            filename,
            ".pdf",
            location=location,
            workspace_dir=workspace_dir,
            home_dir=home_dir,
            must_exist=True,
        )
    except (WorkspacePathError, UserPathError) as exc:
        return str(exc)

    if not target.exists():
        return f"PDF file '{target.name}' was not found."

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
    "read_word_doc": read_word_doc,
    "edit_word_doc": edit_word_doc,
    "create_powerpoint": create_powerpoint,
    "read_powerpoint": read_powerpoint,
    "edit_powerpoint": edit_powerpoint,
    "create_pdf": create_pdf,
    "read_pdf_text": read_pdf_text,
}

_LOCATION_PARAM: dict[str, Any] = {
    "type": "string",
    "description": (
        "Target folder: 'documents' (Ankush's Documents folder), 'onedrive_documents', "
        "'desktop', 'downloads', or 'workspace'. Default to 'documents' when saving or "
        "editing the user's documents or presentations."
    ),
}

DOC_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "create_word_doc",
            "description": "Create a new Word (.docx) document in Documents, Desktop, Downloads, or workspace/ with headings, bold text, bullets, and paragraphs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name or path, e.g. 'report.docx' or 'Documents/report.docx'."},
                    "title": {"type": "string", "description": "Document title heading."},
                    "content": {"type": "string", "description": "Body text (supports # headings, **bold**, and - bullets)."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename", "title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_word_doc",
            "description": "Read text and tables from an existing Word (.docx) document in Documents, Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Existing .docx filename or path."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_word_doc",
            "description": "Modify an existing Word (.docx) document in Documents, Desktop, Downloads, or workspace/ by replacing text and/or appending paragraphs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Existing .docx filename or path."},
                    "append_text": {"type": "string", "description": "Optional text to append at the end."},
                    "find_text": {"type": "string", "description": "Optional exact text to find."},
                    "replace_text": {"type": "string", "description": "Replacement text for find_text."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_powerpoint",
            "description": (
                "Create a polished, styled 16:9 widescreen PowerPoint (.pptx) presentation in "
                "Documents, Desktop, Downloads, or workspace/. Write detailed slides with 3-5 "
                "informative bullet points per slide (use 'Label: explanation' for crisp bold lead-ins) "
                "and optional 'Notes: ...' lines for speaker notes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name or path, e.g. 'ai_intro.pptx' or 'presentation/ai_intro.pptx'."},
                    "title": {"type": "string", "description": "Main presentation title."},
                    "subtitle": {"type": "string", "description": "Optional subtitle shown on the title slide."},
                    "slides": {
                        "type": "string",
                        "description": (
                            "Rich slide outline using '# Slide Heading' for each slide, '- bullet' "
                            "(3-5 informative bullets each), and optional 'Notes: speaker note'. "
                            "JSON list of {heading, bullets, notes} objects is also accepted."
                        ),
                    },
                    "theme": {
                        "type": "string",
                        "enum": ["dark_tech", "corporate", "emerald", "sunset", "minimal"],
                        "description": "Visual theme for the deck (default 'dark_tech').",
                    },
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename", "title", "slides"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_powerpoint",
            "description": "Read slide titles, bullets, tables, and speaker notes from an existing PowerPoint (.pptx) file in Documents, Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Existing .pptx filename or path."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_powerpoint",
            "description": (
                "Edit an existing PowerPoint (.pptx) presentation in Documents, Desktop, Downloads, or workspace/. "
                "Supports find/replace text, updating a specific slide number, appending new styled slides, or deleting a slide."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Existing .pptx filename or path."},
                    "find_text": {"type": "string", "description": "Optional exact text to find across all slides."},
                    "replace_text": {"type": "string", "description": "Replacement text for find_text."},
                    "append_slides": {"type": "string", "description": "Optional new slides to append ('# Heading' + '- bullet' outline or JSON)."},
                    "slide_number": {"type": "integer", "description": "Optional 1-indexed slide number to rewrite/update."},
                    "new_title": {"type": "string", "description": "New heading when updating slide_number."},
                    "new_bullets": {"type": "string", "description": "New bullet points (one '- bullet' per line) when updating slide_number."},
                    "speaker_notes": {"type": "string", "description": "Speaker notes for slide_number."},
                    "delete_slide_number": {"type": "integer", "description": "Optional 1-indexed slide number to delete."},
                    "theme": {
                        "type": "string",
                        "enum": ["dark_tech", "corporate", "emerald", "sunset", "minimal"],
                        "description": "Visual theme for updated or appended slides.",
                    },
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_pdf",
            "description": "Create a formatted PDF (.pdf) document in Documents, Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name or path, e.g. 'summary.pdf'."},
                    "title": {"type": "string", "description": "PDF title heading."},
                    "content": {"type": "string", "description": "Body content for the PDF."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename", "title", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_pdf_text",
            "description": "Read and extract text from an existing PDF file in Documents, Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "PDF filename or path."},
                    "location": _LOCATION_PARAM,
                },
                "required": ["filename"],
            },
        },
    },
]
