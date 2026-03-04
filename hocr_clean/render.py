"""Markdown Renderer - Convert paragraphs to clean Markdown output."""

from __future__ import annotations

from hocr_clean.cde.capitalization import CapitalizationNormalizer
from hocr_clean.cde.context_disambiguator import ContextDisambiguator
from hocr_clean.stages.layout import Paragraph


class MarkdownRenderer:
    """Convert Paragraph objects to Markdown format.

    Responsibilities:
    - Detect and format headings
    - Build table of contents from scanned CONTENTS page
    - De-duplicate running headers across pages
    - Filter OCR noise and diagram artifacts
    - Apply CDE capitalization and context disambiguation
    - Clean whitespace and normalize typography
    """

    # Running header fragments that appear across pages and should be stripped.
    # These are common title fragments from Coleman Collection texts.
    # Matched case-insensitively as substrings after normalizing whitespace.
    # NOTE: Do NOT include "chapter" or "part" here - those are legitimate headings!
    RUNNING_HEADER_FRAGMENTS: frozenset[str] = frozenset(
        [
            # Generic fragments that appear in running headers (book titles)
            "introduction to",
            "an introduction",
            "flatland",
            "fourth dimension",
            "symbolic logic",
            "laws of thought",
            "on growth and form",
            "grammar of ornament",
        ]
    )

    # Diagram/table artifact markers - simple string checks
    DIAGRAM_MARKERS: frozenset[str] = frozenset(["->", "<-", "^", ">", "<"])

    @staticmethod
    def _is_diagram_artifact(text: str) -> bool:
        """Check if text looks like a diagram/table artifact."""
        stripped = text.strip()
        lower = stripped.lower()

        # Never filter out legitimate chapter/part/section headings
        if lower.startswith(("chapter", "part ", "section", "preface", "introduction")):
            return False

        # Contains arrow notation
        if any(marker in text for marker in MarkdownRenderer.DIAGRAM_MARKERS):
            return True

        # All caps with only letters, numbers, spaces (like "A B C D" grid)
        # But NOT real headings like "CHAPTER ONE"
        if len(stripped) >= 3:
            non_space = stripped.replace(" ", "").replace(".", "").replace("-", "")
            if non_space.isupper() and non_space.isalnum():
                # Check if it has vowels - real words have vowels
                vowels = set("AEIOU")
                has_vowel = any(c in vowels for c in non_space)
                # Real headings have vowels and more than a few characters
                if not has_vowel or len(non_space) <= 4:
                    return True
        return False

    @staticmethod
    def _is_section_ref(text: str) -> bool:
        """Check if text matches section reference pattern like '1/3' or 's.9/14'."""
        t = text.strip()
        # Pattern: digit(s)/digit(s) at start
        if "/" in t:
            parts = t.split("/", 1)
            if len(parts) == 2:
                left = parts[0].lstrip("sS.")
                if left.isdigit() and parts[1][:1].isdigit():
                    return True
        return False

    @staticmethod
    def _is_numbered_heading(text: str) -> bool:
        """Check if text starts with 'digit(s):' pattern like '3: The Machine'."""
        t = text.strip()
        if ":" in t:
            colon_idx = t.index(":")
            prefix = t[:colon_idx].strip()
            if prefix.isdigit():
                return True
        return False

    @staticmethod
    def _extract_page_number(text: str) -> tuple[str, str]:
        """Extract trailing page number from TOC entry.

        Returns (title, page_suffix) where page_suffix is like ' (p. 42)' or ''.
        Uses dot leaders (..) or multiple spaces as separators.
        """
        # Look for dot leaders or 2+ spaces followed by number/roman numeral
        for sep in ["  ", ".."]:
            if sep in text:
                parts = text.rsplit(sep, 1)
                if len(parts) == 2:
                    candidate = parts[1].strip(" .")
                    # Check if it's a page number (digits or roman numerals)
                    if candidate.isdigit():
                        return parts[0].strip(" ."), f" (p. {candidate})"
                    # Roman numerals
                    if candidate and all(c in "IVXLCDM" for c in candidate.upper()):
                        return parts[0].strip(" ."), f" (p. {candidate})"
        return text, ""

    @staticmethod
    def _is_only_digits_and_spaces(text: str) -> bool:
        """Check if text contains only digits and whitespace.

        Args:
            text: Text to check

        Returns:
            True if all characters are digits or whitespace
        """
        return all(c.isdigit() or c.isspace() for c in text)

    @staticmethod
    def _slugify_char(c: str) -> str:
        """Convert a single character for GitHub-style slug generation.

        Args:
            c: Character to convert

        Returns:
            Converted character (lowercase alphanumeric, hyphen, or empty string)
        """
        if c.isalnum() or c in "-_":
            return c.lower()
        if c.isspace():
            return "-"
        return ""

    def _slugify(self, text: str) -> str:
        """Best-effort GitHub-style anchor slug for Markdown headings."""
        # Convert character by character
        chars = [self._slugify_char(c) for c in text.strip()]
        s = "".join(chars)
        # Collapse multiple dashes
        while "--" in s:
            s = s.replace("--", "-")
        return s.strip("-")

    def __init__(
        self,
        min_heading_tokens: int = 10,
        heading_level: int = 2,
        dict_set: set[str] | None = None,
    ) -> None:
        """Initialize renderer.

        Args:
            min_heading_tokens: Max tokens for a paragraph to be considered a heading
            heading_level: Default heading level (##) for detected headings
            dict_set: Optional dictionary for capitalization normalization
        """
        self.min_heading_tokens = min_heading_tokens
        self.heading_level = heading_level
        self.cap_normalizer = CapitalizationNormalizer(dict_set) if dict_set else None
        self.context_disambiguator = ContextDisambiguator()

    def render(self, paragraphs: list[Paragraph]) -> str:
        """Convert Paragraph objects to Markdown.

        Args:
            paragraphs: List of paragraphs to render

        Returns:
            Markdown string
        """
        # If the document contains a scanned "CONTENTS" page, rewrite it into a proper Markdown TOC.
        toc_range = self._find_contents_range(paragraphs)
        toc_lines: list[str] | None = None
        if toc_range is not None:
            toc_lines = self._build_toc(paragraphs[toc_range[0] : toc_range[1]])

        output: list[str] = []

        last_heading_text: str | None = None
        last_heading_page: int | None = None

        heading_prefix = "#" * self.heading_level + " "

        emitted_toc = False

        for idx, para in enumerate(paragraphs):
            # Replace the detected contents block with a single TOC section.
            if toc_range is not None and toc_lines is not None:
                start, end = toc_range
                if idx == start and not emitted_toc:
                    output.extend(toc_lines)
                    emitted_toc = True
                    continue
                if start <= idx < end:
                    continue

            rendered = self._render_paragraph(para)
            if not rendered:
                continue

            # De-duplicate running headers that OCR often emits as standalone paragraphs.
            # Example: "PREFACE" appears at the top of multiple pages.
            if rendered.startswith(heading_prefix):
                heading_text = rendered[len(heading_prefix) :].strip()
                if (
                    last_heading_text is not None
                    and heading_text == last_heading_text
                    and heading_text.isupper()
                    and len(heading_text.split()) <= 3
                    and last_heading_page is not None
                    and para.page != last_heading_page
                ):
                    continue

                last_heading_text = heading_text
                last_heading_page = para.page

            output.append(rendered)

        result = "\n\n".join(output).strip()

        # Final pass 1: CDE capitalization normalization
        if self.cap_normalizer:
            result = self.cap_normalizer.normalize(result)

        # Final pass 2: CDE context disambiguation (lo/to, lhe/the, etc.)
        result = self.context_disambiguator.disambiguate(result)

        # Final pass 3: Fix missing sentence boundaries (OCR drops periods)
        result = self.context_disambiguator.fix_missing_sentence_boundaries(result)

        # Final pass 4: Fix broken paragraphs (OCR splits at page boundaries)
        result = self.context_disambiguator.fix_broken_paragraphs(result)

        return result

    def _find_contents_range(
        self, paragraphs: list[Paragraph]
    ) -> tuple[int, int] | None:
        """Return (start_idx, end_idx) for the scanned TOC block, if present.

        Heuristic: look for a paragraph whose plain text is exactly "CONTENTS" on an early page,
        then include subsequent paragraphs until we hit an obvious start-of-body section header.
        """
        if not paragraphs:
            return None

        def plain(p: Paragraph) -> str:
            text = " ".join(t.text for t in p.tokens)
            return self._clean_whitespace(text)

        start: int | None = None
        for i, p in enumerate(paragraphs):
            if p.page > 25:
                break
            if plain(p).strip().upper() == "CONTENTS":
                start = i
                break

        if start is None:
            return None

        # Stop when the real body begins (common pattern: "1/3 ..." section headers).
        for j in range(start + 1, len(paragraphs)):
            t = plain(paragraphs[j]).strip()
            if self._is_section_ref(t):
                return (start, j)
            # Safety: don't consume too much.
            if j - start > 400:
                return (start, j)

        return (start, len(paragraphs))

    def _build_toc(self, toc_paragraphs: list[Paragraph]) -> list[str]:
        """Convert a scanned TOC page into a Markdown TOC section with links."""
        heading_prefix = "#" * self.heading_level + " "

        def plain_text(p: Paragraph) -> str:
            text = " ".join(t.text for t in p.tokens)
            return self._clean_whitespace(text).strip()

        def strip_heading_prefix(s: str) -> str:
            if s.startswith(heading_prefix):
                return s[len(heading_prefix) :].strip()
            return s

        def is_page_num_token(s: str) -> bool:
            t = s.strip().strip(".")
            if not t:
                return False
            if t.isdigit():
                return True
            tl = t.lower()
            return bool(1 <= len(tl) <= 6 and all(c in "ivxlcdm" for c in tl))

        lines: list[str] = ["## Contents", ""]
        items: list[str] = []

        def is_structural_entry(title: str) -> bool:
            """Keep only high-signal TOC entries.

            We want a usable TOC, not a verbatim OCR dump of the contents page.
            """
            t = title.strip()
            if not t:
                return False

            tl = t.lower()
            if tl in {
                "preface",
                "foreword",
                "introduction",
                "conclusion",
                "index",
                "bibliography",
                "references",
            }:
                return True

            # Parts and chapters are always useful.
            if tl.startswith("part "):
                return True
            if tl.startswith("chapter "):
                return True

            # Numbered sections (e.g., "3: The Determinate Machine ...").
            if MarkdownRenderer._is_numbered_heading(t):
                return True

            # Some scanned TOCs include "S.9/14" style section references.
            return MarkdownRenderer._is_section_ref(tl)

        current_part: str | None = None
        current_chapter: str | None = None

        for p in toc_paragraphs:
            rendered = self._render_paragraph(p)
            if not rendered:
                continue

            raw = strip_heading_prefix(rendered)
            raw = raw.strip()
            if not raw:
                continue
            upper = raw.upper()

            if upper == "CONTENTS":
                continue
            if upper == "PAGE":
                continue
            if raw.lower() == "preface":
                # Explicit TOC item for Preface.
                items.append(f"- [Preface](#{self._slugify('Preface')})")
                continue
            if is_page_num_token(raw):
                continue

            # Extract a trailing page number when it's cleanly separated.
            title, page_suffix = self._extract_page_number(raw)

            # Drop low-signal numeric clusters (common in scanned TOC columns).
            if self._is_only_digits_and_spaces(title):
                continue

            # Filter out descriptive filler lines (often wrapped under headings in scanned TOCs).
            if not is_structural_entry(title):
                continue

            slug = self._slugify(title)

            tl = title.lower()
            is_part = tl.startswith("part ")
            is_chapter = tl.startswith("chapter ")
            is_numbered_section = self._is_numbered_heading(title)

            # Track hierarchy context.
            if is_part:
                current_part = title
                current_chapter = None
            elif is_chapter:
                current_chapter = title
            elif is_numbered_section:
                # Keep current context.
                pass

            # Choose indentation level.
            # Hierarchy: Part (0) -> Chapter (1) -> numbered section (2).
            if is_part:
                level = 0
            elif is_chapter:
                # Nest chapters under the current part when we have one.
                level = 1 if current_part else 0
            elif is_numbered_section:
                if current_chapter and current_part:
                    level = 2
                elif current_part:
                    level = 1
                else:
                    level = 1
            else:
                # Fallback for structural-but-nonstandard entries (preface etc.).
                level = 0

            indent = "  " * level
            items.append(f"{indent}- [{title}](#{slug}){page_suffix}")

        # Deduplicate consecutive identical items.
        deduped: list[str] = []
        for it in items:
            if deduped and deduped[-1] == it:
                continue
            deduped.append(it)

        lines.extend(deduped)
        return lines

    def _render_paragraph(self, para: Paragraph) -> str:
        """Render a single paragraph to Markdown.

        Args:
            para: Paragraph to render

        Returns:
            Markdown string for this paragraph
        """
        if not para.tokens:
            return ""

        # Join token text with spaces
        text = " ".join(t.text for t in para.tokens)

        # Clean up whitespace
        text = self._clean_whitespace(text)

        # Drop obvious OCR noise (common in front matter stamps/scans).
        # Keep this conservative to avoid removing real content.
        if self._is_noise_paragraph(para, text):
            return ""

        # Drop running headers that leaked through layout detection
        if self._is_running_header(text):
            return ""

        # Drop diagram artifacts
        if self._is_diagram_artifact_instance(text):
            return ""

        # Detect and format headings
        if self._is_heading(para):
            prefix = "#" * self.heading_level
            return f"{prefix} {text}"

        # Regular paragraph
        return text

    def _is_heading(self, para: Paragraph) -> bool:
        """Detect if paragraph is likely a heading.

        Args:
            para: Paragraph to check

        Returns:
            True if paragraph appears to be a heading
        """
        if not para.tokens:
            return False

        # Short paragraphs might be headings
        if len(para.tokens) > self.min_heading_tokens:
            return False

        text = " ".join(t.text for t in para.tokens)
        stripped = text.strip()

        # Filter out running headers (page headers like "AN INTRODUCTION TO CYBERNETICS")
        if self._is_running_header(text):
            return False

        # Filter out diagram/table artifacts
        if self._is_diagram_artifact_instance(text):
            return False

        # Filter out very short text that's likely garbage (1-2 chars, or 3-4 non-word chars)
        no_space = stripped.replace(" ", "")
        # Only allow if it's a real word or known heading
        if len(no_space) <= 4 and stripped.lower() not in {
            "index",
            "part",
            "note",
            "notes",
        }:
            return False

        # Filter out single-letter combinations like "I J" or "0 I"
        words = stripped.split()
        if all(len(w) <= 2 for w in words) and len(words) <= 4:
            return False

        # All caps text is likely a heading (but must be meaningful)
        if text.isupper() and len(text) > 3:
            # Must have at least one word >= 4 chars to be a real heading
            return bool(any(len(w) >= 4 for w in words))

        # Check for common heading patterns
        return bool(self._looks_like_chapter_heading(text))

    def _is_running_header(self, text: str) -> bool:
        """Check if text is a running header that appears on most pages.

        Running headers are typically:
        - Short fragments of the book title
        - Section references like "1/3" followed by title fragments
        - Common structural words like "introduction to", "chapter", "part"

        Args:
            text: Text to check

        Returns:
            True if text matches a running header pattern
        """
        # Normalize whitespace
        normalized = " ".join(text.split()).strip().lower()

        # Very short text that's just a fragment
        if len(normalized) < 20:
            # Check for common running header fragments
            for fragment in self.RUNNING_HEADER_FRAGMENTS:
                if fragment in normalized:
                    return True

        # Section reference followed by title fragment (e.g., "1/3 AN INTRODUCTION")
        if self._is_section_ref(normalized) and "/" in normalized:
            # Strip the section ref and check what remains
            idx = normalized.index("/")
            # Find end of section ref (first space after /)
            rest_start = normalized.find(" ", idx)
            if rest_start > 0:
                rest = normalized[rest_start:].strip()
                # Check if remainder is a title fragment
                for fragment in self.RUNNING_HEADER_FRAGMENTS:
                    if fragment in rest:
                        return True

        return False

    def _is_diagram_artifact_instance(self, text: str) -> bool:
        """Check if text is a diagram/table artifact that shouldn't be a heading.

        Args:
            text: Text to check

        Returns:
            True if text looks like a diagram artifact
        """
        stripped = text.strip()

        # Skip if it's a legitimate chapter/part heading
        lower = stripped.lower()
        if lower.startswith(("chapter", "part ", "section")):
            return False

        # Check for arrow/caret notation (diagrams)
        if "->" in stripped or "^" in stripped or "<-" in stripped:
            return True

        # Starts with punctuation (like ", A B CD")
        if stripped and stripped[0] in ",.;:":
            return True

        # Very short with "or" (like "D or")
        words = stripped.split()
        if len(words) <= 3 and "or" in [w.lower() for w in words]:
            return True

        # Pure letter/number grids (like "A B C D" or "0 1 2")
        no_space = stripped.replace(" ", "")
        if len(no_space) >= 3 and no_space.isupper() and no_space.isalnum():
            # But allow real words like "MECHANISM" or "CHANGE"
            # Check if it looks like a real word (has vowels) vs grid (no vowels)
            vowels = set("AEIOU")
            has_vowel = any(c in vowels for c in no_space)
            unique_chars = len(set(no_space))

            # If it's just a grid pattern (few unique chars, short, or no vowels in long string)
            if unique_chars <= 4 and len(no_space) <= 10:
                return True
            if len(no_space) >= 4 and not has_vowel:
                return True

        return False

    def _looks_like_chapter_heading(self, text: str) -> bool:
        """Check if text looks like a chapter or section heading.

        Args:
            text: Text to check

        Returns:
            True if text appears to be a chapter heading
        """
        text_lower = text.lower().strip()

        # Common chapter/section prefixes
        prefixes = [
            "chapter",
            "section",
            "part",
            "appendix",
            "introduction",
            "conclusion",
            # NOTE: "preface"/"foreword" often appear as running headers or in TOCs.
            # We'll still detect them as headings when they look like real headings
            # (typically all-caps) via the earlier all-caps rule.
            "acknowledgements",
            "bibliography",
            "references",
            "index",
            "contents",
        ]

        for prefix in prefixes:
            if text_lower.startswith(prefix):
                return True

        # Roman numerals or numbers at start (only if followed by *some* alphabetic content).
        words = text_lower.split()
        if words:
            first_word = words[0].strip(".")
            rest = " ".join(words[1:])
            rest_has_alpha = any(ch.isalpha() for ch in rest)
            # Check for roman numerals
            if (
                len(words) >= 2
                and rest_has_alpha
                and all(c in "ivxlcdm" for c in first_word)
                and 1 <= len(first_word) <= 6
            ):
                return True
            # Check for numbers
            if len(words) >= 2 and rest_has_alpha and first_word.isdigit():
                return True

        return False

    def _is_noise_paragraph(self, para: Paragraph, text: str) -> bool:
        """Heuristic filter for very-low-confidence OCR garbage paragraphs."""
        # If we have no confidence signal, don't drop.
        conf = getattr(para, "avg_confidence", 100.0)
        is_early_page = getattr(para, "page", 999999) <= 15

        stripped = text.strip()
        if not stripped:
            return True

        alpha = sum(ch.isalpha() for ch in stripped)
        alnum = sum(ch.isalnum() for ch in stripped)
        no_space = "".join(ch for ch in stripped if not ch.isspace())
        unique = set(no_space)
        no_space_len = max(len(no_space), 1)
        alnum_ratio = alnum / no_space_len

        # Early pages contain lots of stamps/ornamentation and TOC page-number blocks.
        # Be slightly more aggressive there.
        if is_early_page:
            # Pure number blocks (TOC columns, scan artifacts). Keep conservative length bound.
            allowed_chars = set("0123456789 ./:-")
            if len(stripped) <= 80 and all(c in allowed_chars for c in stripped):
                return True

            # Decorative OCR patterns like "I I I I" or "----" (single repeated char).
            if len(no_space) >= 4 and len(unique) == 1:
                return True

            # Isolated page-number-like tokens, including OCR slips like "vu".
            if 1 <= len(no_space) <= 4:
                romanish = set("ivxlcdmuIVXLCDMU")
                if all(ch in romanish for ch in no_space) and alpha == len(no_space):
                    return True

            # Single letters on early pages are usually scan artifacts (library stamps)
            if len(no_space) == 1 and no_space.isalpha():
                return True

            # Low-information junk paragraphs (stamps/ornamentation) often have low alnum ratio.
            if len(stripped) <= 60 and alnum_ratio < 0.55 and alpha < 8:
                return True

            # Common scan/ornament tokens that OCR emits on title/stamp pages.
            if any(ch in "<>^" for ch in stripped) and alnum_ratio < 0.75:
                return True

        # From here on, only drop when confidence is very low.
        if conf >= 20.0:
            return False

        # If it's mostly punctuation/symbols and very low confidence, treat as noise.
        if len(stripped) >= 3 and alpha < 2 and alnum < 2:
            return True

        # If alphabetic ratio is extremely low (e.g., "3^^^^^^^E"), drop.
        if len(stripped) >= 8 and (alpha / len(stripped)) < 0.15:
            return True

        # Short low-confidence junk that contains a lot of non-alphanumerics.
        return bool(
            len(stripped) <= 30
            and alnum <= 3
            and any(not ch.isalnum() and not ch.isspace() for ch in stripped)
        )

    def _clean_whitespace(self, text: str) -> str:
        """Clean up whitespace issues in text.

        Args:
            text: Text to clean

        Returns:
            Cleaned text
        """
        # Remove multiple spaces
        while "  " in text:
            text = text.replace("  ", " ")

        # Fix space before punctuation
        for punct in ".,;:!?)\"'":
            text = text.replace(f" {punct}", punct)

        # Fix space after opening quotes/parens
        for char in "\"'([":
            text = text.replace(f"{char} ", char)

        # Ensure space after punctuation if followed by letter
        result = []
        for i, c in enumerate(text):
            result.append(c)
            if c in ".,;:!?" and i + 1 < len(text):
                next_c = text[i + 1]
                if next_c.isalpha():
                    result.append(" ")
        text = "".join(result)

        return text.strip()

    def render_with_metadata(
        self, paragraphs: list[Paragraph], title: str | None = None
    ) -> str:
        """Render paragraphs with optional YAML frontmatter.

        Args:
            paragraphs: List of paragraphs to render
            title: Optional document title

        Returns:
            Markdown string with frontmatter
        """
        output: list[str] = []

        # Add frontmatter if title provided
        if title:
            output.append("---")
            output.append(f"title: {title}")
            output.append("---")
            output.append("")

        # Render paragraphs
        content = self.render(paragraphs)
        output.append(content)

        return "\n".join(output)
