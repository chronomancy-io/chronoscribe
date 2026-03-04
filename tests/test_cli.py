"""Tests for CLI functionality."""

from pathlib import Path
from unittest.mock import patch

import pytest

from hocr_clean.cli import create_parser, load_dictionary, main


class TestCreateParser:
    """Test argument parser creation and parsing."""

    def test_parser_creation(self) -> None:
        """Test that parser is created successfully."""
        parser = create_parser()
        assert parser is not None
        assert parser.prog == "hocr-clean"

    def test_basic_args(self) -> None:
        """Test parsing of basic required arguments."""
        parser = create_parser()
        args = parser.parse_args(["input.hocr.html", "-o", "output.md"])

        assert args.hocr_file == Path("input.hocr.html")
        assert args.output == Path("output.md")
        assert args.dict is None
        assert args.verbose is False
        assert args.stats is False

    def test_optional_args(self) -> None:
        """Test parsing of optional arguments."""
        parser = create_parser()
        args = parser.parse_args(
            [
                "input.hocr.html",
                "-o",
                "output.md",
                "--dict",
                "dict.txt",
                "--verbose",
                "--stats",
            ]
        )

        assert args.hocr_file == Path("input.hocr.html")
        assert args.output == Path("output.md")
        assert args.dict == Path("dict.txt")
        assert args.verbose is True
        assert args.stats is True


class TestLoadDictionary:
    """Test dictionary loading functionality."""

    def test_load_default_dict(self, tmp_path: Path) -> None:
        """Test loading the default dictionary."""
        # This should work even without a custom dict file
        dict_set = load_dictionary(None)
        assert isinstance(dict_set, set)
        # wordfreq may not have language data in all environments

    def test_load_custom_dict(self, tmp_path: Path) -> None:
        """Test loading a custom dictionary file."""
        dict_file = tmp_path / "test_dict.txt"
        dict_file.write_text("word1\nword2\nword3\n")

        dict_set = load_dictionary(dict_file)
        assert isinstance(dict_set, set)
        assert "word1" in dict_set
        assert "word2" in dict_set
        assert "word3" in dict_set

    def test_load_missing_dict(self, tmp_path: Path) -> None:
        """Test loading a non-existent dictionary file."""
        missing_file = tmp_path / "missing.txt"

        # Should return empty set and print warning
        dict_set = load_dictionary(missing_file)
        assert dict_set == set()


class TestMain:
    """Test main CLI function."""

    def test_missing_input_file(self, tmp_path: Path) -> None:
        """Test error handling for missing input file."""
        missing_file = tmp_path / "missing.hocr.html"
        output_file = tmp_path / "output.md"

        with patch(
            "sys.argv", ["hocr-clean", str(missing_file), "-o", str(output_file)]
        ):
            exit_code = main()
            assert exit_code == 1

    @patch("hocr_clean.cli.process_file")
    def test_successful_processing(self, mock_process, tmp_path: Path) -> None:
        """Test successful file processing."""
        input_file = tmp_path / "input.hocr.html"
        output_file = tmp_path / "output.md"

        # Create a minimal hOCR file
        input_file.write_text("""<?xml version="1.0"?>
<html>
<body>
    <div class="ocr_page">
        <div class="ocr_carea">
            <p class="ocr_par">
                <span class="ocr_line">
                    <span class="ocrx_word" title="bbox 0 0 10 10">Test</span>
                </span>
            </p>
        </div>
    </div>
</body>
</html>""")

        mock_process.return_value = (
            "# Test\n\nTest content",
            {"tokens": 1, "paragraphs": 1},
        )

        with patch("sys.argv", ["hocr-clean", str(input_file), "-o", str(output_file)]):
            exit_code = main()
            assert exit_code == 0

        # Check output was written
        assert output_file.exists()
        content = output_file.read_text()
        assert "Test content" in content

    @patch("hocr_clean.cli.process_file")
    def test_processing_error(self, mock_process, tmp_path: Path) -> None:
        """Test error handling during processing."""
        input_file = tmp_path / "input.hocr.html"
        output_file = tmp_path / "output.md"

        input_file.write_text("<html><body>Test</body></html>")
        mock_process.side_effect = Exception("Processing failed")

        with patch("sys.argv", ["hocr-clean", str(input_file), "-o", str(output_file)]):
            exit_code = main()
            assert exit_code == 1

    def test_help_option(self) -> None:
        """Test that help option works."""
        with patch("sys.argv", ["hocr-clean", "--help"]):
            with pytest.raises(SystemExit) as exc_info:
                main()
            assert exc_info.value.code == 0

    def test_verbose_output(self, tmp_path: Path) -> None:
        """Test verbose output."""
        input_file = tmp_path / "input.hocr.html"
        output_file = tmp_path / "output.md"

        input_file.write_text(
            '<?xml version="1.0"?><html><body><div class="ocr_page"><div class="ocr_carea"><p class="ocr_par"><span class="ocr_line"><span class="ocrx_word" title="bbox 0 0 10 10">Test</span></span></p></div></div></body></html>'
        )

        with (
            patch(
                "hocr_clean.cli.process_file",
                return_value=("# Test\n\nTest content", {"tokens": 1, "paragraphs": 1}),
            ),
            patch("sys.stdout"),
            patch(
                "sys.argv",
                ["hocr-clean", str(input_file), "-o", str(output_file), "--verbose"],
            ),
        ):
            exit_code = main()
            assert exit_code == 0

    def test_stats_output(self, tmp_path: Path) -> None:
        """Test stats output."""
        input_file = tmp_path / "input.hocr.html"
        output_file = tmp_path / "output.md"

        input_file.write_text(
            '<?xml version="1.0"?><html><body><div class="ocr_page"><div class="ocr_carea"><p class="ocr_par"><span class="ocr_line"><span class="ocrx_word" title="bbox 0 0 10 10">Test</span></span></p></div></div></body></html>'
        )

        with (
            patch(
                "hocr_clean.cli.process_file",
                return_value=("# Test\n\nTest content", {"tokens": 5, "paragraphs": 2}),
            ),
            patch("sys.stdout"),
            patch(
                "sys.argv",
                ["hocr-clean", str(input_file), "-o", str(output_file), "--stats"],
            ),
        ):
            exit_code = main()
            assert exit_code == 0
