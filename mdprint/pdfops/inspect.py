"""PDF inspection, reproducibility and page-size normalisation."""
from __future__ import annotations

from .common import _ID_RE, PT_PER_MM, REPRO_DATE, Path, fitz, hashlib, os, time


def reproducible() -> bool:
    """Is this build asked to be byte-identical for equal input?

    ``MDPRINT_REPRODUCIBLE=1`` (or the standard ``SOURCE_DATE_EPOCH``) makes the PDF
    timestamps constant — MuPDF otherwise writes the current time into ``creationDate``
    and ``modDate``, which is the *only* thing that differs between two identical builds
    (measured), so hashing or diffing output needs this switch.
    """
    if os.environ.get("SOURCE_DATE_EPOCH", "").strip().isdigit():
        return True
    return os.environ.get("MDPRINT_REPRODUCIBLE", "").strip().lower() in (
        "1", "true", "yes", "on")


def fixed_dates() -> dict[str, str]:
    """``{creationDate, modDate}`` for a reproducible build, else an empty dict."""
    if not reproducible():
        return {}
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    stamp = (time.strftime("D:%Y%m%d%H%M%S", time.gmtime(int(epoch))) + "Z"
             if epoch.isdigit() else REPRO_DATE)
    return {"creationDate": stamp, "modDate": stamp}


def stamp_dates(doc: fitz.Document) -> None:
    """Apply the reproducible timestamps to an open document (no-op when off)."""
    dates = fixed_dates()
    if not dates or doc is None:
        return
    current = {k: v for k, v in (doc.metadata or {}).items() if v}
    current.update(dates)
    try:
        doc.set_metadata(current)
    except (ValueError, RuntimeError):      # a save must never fail for a timestamp
        pass


def normalise_ids(path: str | Path) -> bool:
    """Rewrite a saved PDF's trailer /ID pair to a content-derived constant.

    MuPDF derives the /ID from the time, and it is the *last* thing that differs between
    two otherwise identical builds (measured: 118 differing bytes, all inside the two
    trailer ``/ID`` entries).  The replacement is written **in place and at the same
    length**, so every xref offset stays valid and the file cannot be corrupted — the
    only thing that changes is which hex string the trailer names.

    No-op unless the build is reproducible.  Returns True when it rewrote something.
    """
    if not reproducible():
        return False
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return False
    matches = list(_ID_RE.finditer(data))
    if not matches:
        return False
    out = bytearray(data)
    # the basis must not contain any /ID — otherwise the digest depends on the very value
    # it is meant to replace (which is random per run) and two builds still differ
    basis = _ID_RE.sub(b"/ID[<> <>]", data)
    changed = False
    for index, match in enumerate(matches):
        first, second = match.group(1), match.group(2)
        digest = hashlib.blake2b(basis + b"|%d" % index,
                                 digest_size=16).hexdigest().upper()
        pattern = digest * 3                      # long enough for either width
        new_first, new_second = pattern[:len(first)], pattern[:len(second)]
        if new_first.encode() != first or new_second.encode() != second:
            changed = True
        out[match.start(1):match.end(1)] = new_first.encode()
        out[match.start(2):match.end(2)] = new_second.encode()
    if changed:
        path.write_bytes(bytes(out))
    return changed


def open_pdf(path: str | Path) -> fitz.Document:
    return fitz.open(str(path))


def count_pages(path: str | Path) -> int:
    doc = fitz.open(str(path))
    try:
        return doc.page_count
    finally:
        doc.close()


def page_sizes_mm(path: str | Path, limit: int | None = None) -> list[tuple[float, float]]:
    doc = fitz.open(str(path))
    try:
        out: list[tuple[float, float]] = []
        for i in range(doc.page_count):
            page = doc[i]
            if limit is not None and i >= limit:
                break
            out.append((page.rect.width / PT_PER_MM, page.rect.height / PT_PER_MM))
        return out
    finally:
        doc.close()


def size_matches(path: str | Path, w_mm: float, h_mm: float, tol_mm: float = 0.6) -> bool:
    sizes = page_sizes_mm(path, limit=3)
    return all(abs(w - w_mm) <= tol_mm and abs(h - h_mm) <= tol_mm for w, h in sizes)


def normalize_to(src: str | Path, out: str | Path, w_mm: float, h_mm: float,
                 *, tol_mm: float = 3.0) -> int:
    """Copy a PDF onto exact-size pages (used only when the renderer deviated)."""
    source = fitz.open(str(src))
    if not source.page_count:
        source.close()
        raise RuntimeError("renderer produced a PDF without pages")
    target = fitz.open()
    width, height = w_mm * PT_PER_MM, h_mm * PT_PER_MM
    for i in range(source.page_count):
        page = source[i]
        rect = page.rect
        if abs(rect.width - width) > tol_mm * PT_PER_MM or abs(rect.height - height) > tol_mm * PT_PER_MM:
            source.close()
            target.close()
            raise RuntimeError(
                f"page size mismatch: got {rect.width / PT_PER_MM:.2f}x"
                f"{rect.height / PT_PER_MM:.2f}mm, expected {w_mm:.2f}x{h_mm:.2f}mm")
        dst = target.new_page(width=width, height=height)
        dst.show_pdf_page(dst.rect, source, page.number, keep_proportion=False)
    n = target.page_count
    stamp_dates(target)
    target.save(str(out), garbage=4, deflate=True)
    target.close()
    source.close()
    return n
