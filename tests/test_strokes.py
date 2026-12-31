import pytest

from spineworks.filters import run_strokes
from spineworks.humdrum import HumdrumDocument


@pytest.mark.parametrize(
    ("comment", "suffix"),
    [
        ("!LO:TX:t=|", "|"),
        ("!LO:TX:a:t=|", "|>"),
        ("!LO:TX:b:t=|", "|<"),
    ],
)
def test_runs_strokes_and_preserves_source(comment, suffix):
    source = f"**kern\t**text\n=1\t=1\n{comment}\t!\n4c\ttekst\n*-\t*-\n"
    document = HumdrumDocument.from_text(source)

    result = run_strokes(document)

    expected = (
        f"**kern\t**text\n=1\t=1\n4c{suffix}\ttekst\n*-\t*-\n!!!RDF**kern: | = vertical stroke\n"
    )
    assert result.to_text() == expected
    assert document.to_text() == source

    again = run_strokes(result)
    assert again.to_text() == expected


def test_preserves_existing_rdf_without_duplicate():
    source = "**kern\n!LO:TX:t=|\n4c\n*-\n!!!RDF**kern: | = vertical stroke\n"

    result = run_strokes(HumdrumDocument.from_text(source))

    assert "4c|" in result.lines
    assert result.lines.count("!!!RDF**kern: | = vertical stroke") == 1
