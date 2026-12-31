"""Pull readable text out of a PDF."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from html import unescape
from pathlib import Path

PAGE_RE = re.compile(r"page\s+\d+\s+of\s+\d+", re.I)
STATUS_RE = re.compile(
    r"^(CONFIRMED|ANNOUNCED|CLAIM|FORECAST|UNCONFIRMED)\b", re.I
)

_TOOL_SECONDS = 120


def pdf_info(path: Path) -> dict[str, str]:
    try:
        out = subprocess.check_output(
            ["pdfinfo", str(path)], text=True, stderr=subprocess.DEVNULL, timeout=_TOOL_SECONDS
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    info: dict[str, str] = {}
    for line in out.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        info[key.strip().lower()] = value.strip()
    return info


_WORD = re.compile(
    r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
    re.I,
)
_DIGITS = re.compile(r"^\d+$")


_NUMBER = r"(?<![\d.,]){}(?!\d|[.,]\d)"  # a whole number, not some digits of a longer one


def _numbers(path: Path) -> list[tuple[str, str]]:
    """Every whole number of the PDF in reading order, as (its digits glued together, how it should read).

    pdftotext -layout drops a superscript and glues the digits together, so 2 to the 1000 comes out as 21000.
    """
    try:
        html = subprocess.check_output(
            ["pdftotext", "-bbox-layout", str(path), "-"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=_TOOL_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    words = []
    for match in _WORD.finditer(html):
        xmin, ymin, xmax, ymax, raw = match.groups()
        words.append((float(xmin), float(ymin), float(xmax), float(ymax), unescape(raw)))
    found: list[tuple[str, str]] = []
    after_power = False
    for left, right in zip(words, [*words[1:], None]):
        if after_power:  # the exponent of the pair before
            after_power = False
        elif right and _raised(left, right):
            after_power = True
            found.append((left[4] + right[4], f"{left[4]}^{right[4]}"))
        else:
            found.extend((number, number) for number in re.findall(_NUMBER.format(r"\d+"), left[4]))
    return found


def _raised(left: tuple, right: tuple) -> bool:
    """Two numbers side by side, the second one small and high."""
    x0, y0, x1, y1, base = left
    nx0, ny0, nx1, ny1, exp = right
    if not (_DIGITS.match(base) and _DIGITS.match(exp)) or not -1 <= nx0 - x1 <= 8:
        return False
    base_h, exp_h = y1 - y0, ny1 - ny0
    if base_h <= 0 or exp_h <= 0:
        return False
    return (ny0 < y0 and ny1 <= y1 - 2) or (exp_h < base_h * 0.75 and (ny0 + ny1) / 2 < y0 + base_h * 0.55)


def restore_powers(text: str, numbers: list[tuple[str, str]]) -> str:
    """Put the ^ back where the PDF raises a number, and leave the same digits alone everywhere else."""
    for glued in {glued for glued, proper in numbers if glued != proper}:
        wanted = [proper for digits, proper in numbers if digits == glued]
        pattern = re.compile(_NUMBER.format(glued))
        if len(pattern.findall(text)) == len(wanted):
            each = iter(wanted)
            text = pattern.sub(lambda match: next(each), text)
        elif glued not in wanted and len(set(wanted)) == 1:  # it is a power every time
            text = pattern.sub(wanted[0], text)
    return text


def pdftotext(path: Path) -> str:
    try:
        return subprocess.check_output(
            ["pdftotext", "-layout", str(path), "-"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=_TOOL_SECONDS,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("pdftotext is not installed.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("This PDF took too long to read.") from exc
    except subprocess.CalledProcessError as exc:
        # pdftotext exits 1 when it can't open the file (damaged, password-protected, or not a PDF) and
        # 3 when the PDF forbids copying its text. Both are the file's fault, so anyone may be told.
        if exc.returncode == 1:
            raise ValueError("This PDF could not be opened. It may be damaged, password-protected, or not a PDF.") from exc
        if exc.returncode == 3:
            raise ValueError("This PDF does not allow its text to be copied, so it can't be read aloud.") from exc
        raise RuntimeError(f"Could not read the PDF (exit {exc.returncode}).") from exc


def collapse_tracked(line: str) -> str:
    """Join a line of single spaced capitals: 'P r a t e e k' -> 'Prateek'."""
    tokens = line.split()
    if len(tokens) >= 4 and all(len(token) == 1 and token.isalpha() for token in tokens):
        return "".join(tokens)
    return line


def _repeated_furniture(pages: list[list[str]]) -> set[str]:
    if len(pages) < 2:
        return set()
    counts: dict[str, int] = {}
    for page in pages:
        seen: set[str] = set()
        for line in page:
            key = re.sub(r"\s+", " ", line).strip().lower()
            if not key or len(key) > 80 or key in seen:
                continue
            seen.add(key)
            counts[key] = counts.get(key, 0) + 1
    # A header appears once a page. A line that repeats within a page is content, such as a speaker's name.
    for page in pages:
        lines = [re.sub(r"\s+", " ", line).strip().lower() for line in page]
        for key in {line for line in lines if line and lines.count(line) > 1}:
            counts.pop(key, None)
    threshold = max(2, len(pages) // 2)
    return {key for key, count in counts.items() if count >= threshold}


def clean_text(raw: str) -> str:
    pages = [page.splitlines() for page in raw.split("\f")]
    furniture = _repeated_furniture(pages)
    kept: list[str] = []
    for page in pages:
        for line in page:
            collapsed = collapse_tracked(line.strip())
            if not collapsed:
                kept.append("")
                continue
            key = re.sub(r"\s+", " ", collapsed).strip().lower()
            if key in furniture or PAGE_RE.search(collapsed):
                continue
            kept.append(collapsed)
        kept.append("")
    text = "\n".join(kept)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def section_labels(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        match = STATUS_RE.match(line.strip())
        if match:
            label = match.group(1).upper()
            if label not in found:
                found.append(label)
    return found


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def ocr_available() -> bool:
    return bool(shutil.which("tesseract") and shutil.which("pdftoppm"))


def scan_warning() -> str:
    if ocr_available():
        return "Almost no text came out of this PDF, and Tesseract did not recover a page of words."
    return "Almost no text came out of this PDF. It may be a scan. Install tesseract to read it."


def ocr_pdf(path: Path, page_limit: int = 12) -> str:
    """Read a scanned PDF when tesseract and pdftoppm are installed. Otherwise return nothing."""
    tesseract = shutil.which("tesseract")
    pdftoppm = shutil.which("pdftoppm")
    if not tesseract or not pdftoppm:
        return ""
    with tempfile.TemporaryDirectory(prefix="readout-ocr-") as tmp:
        folder = Path(tmp)
        raster = subprocess.run(
            [pdftoppm, "-png", "-r", "150", "-f", "1", "-l", str(page_limit), str(path), str(folder / "p")],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        if raster.returncode != 0:
            return ""
        pages = []
        for image in sorted(folder.glob("p*.png")):
            read = subprocess.run(
                [tesseract, str(image), "stdout", "-l", "eng"],
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            if read.returncode == 0 and read.stdout.strip():
                pages.append(read.stdout.strip())
        return "\n\n".join(pages)


def extract_pdf(path: Path) -> dict:
    info = pdf_info(path)
    raw = pdftotext(path)
    text = clean_text(raw)
    text = restore_powers(text, _numbers(path))
    words = word_count(text)
    warnings: list[str] = []
    if words < 40:
        try:
            recovered = ocr_pdf(path)
        except (OSError, subprocess.TimeoutExpired):  # what was read without it still counts
            recovered = ""
        if word_count(recovered) >= 40:
            text = recovered
            words = word_count(text)
            warnings.append("This PDF had almost no text layer. The words were read with Tesseract.")
        else:
            warnings.append(scan_warning())
    pages = info.get("pages") or ""
    return {
        "title": info.get("title") or "",
        "author": info.get("author") or "",
        "pages": pages,
        "text": text,
        "word_count": words,
        "labels": section_labels(text),
        "warnings": warnings,
    }
