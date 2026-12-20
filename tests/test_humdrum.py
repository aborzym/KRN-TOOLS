from pathlib import Path

import pytest

from spineworks.humdrum import HumdrumDocument, HumdrumError

EXCLUSIVE = "**kern\t**fba\t**dynam\t**kern\t**text"


def test_reads_spine_types() -> None:
    document = HumdrumDocument.from_text(
        f"!!!OTL: Test\n{EXCLUSIVE}\n*part2\t*\t*part2\t*part1\t*part1\n"
        "*staff2\t*\t*\t*staff1\t*staff1\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.spine_count == 5
    assert document.spine_types == ["**kern", "**fba", "**dynam", "**kern", "**text"]


def test_propagates_part_and_staff_until_next_kern() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*\t*part2\t*part1\t*part1\n"
        "*staff2\t*\t*\t*staff1\t*\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.propagate_kern_assignments() is True
    assert document.fields(document.header.part_line) == [
        "*part2",
        "*part2",
        "*part2",
        "*part1",
        "*part1",
    ]
    assert document.fields(document.header.staff_line) == [
        "*staff2",
        "*staff2",
        "*staff2",
        "*staff1",
        "*staff1",
    ]


def test_second_propagation_is_noop() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*part2\t*part2\t*part1\t*part1\n"
        "*staff2\t*staff2\t*staff2\t*staff1\t*staff1\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.propagate_kern_assignments() is False


def test_adds_normalized_instrument_code_row_before_abbreviations() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*\t*\t*part1\t*\n"
        "*staff2\t*\t*\t*staff1\t*\n"
        "*I'Org\t*\t*\t*I'Vln\t*\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.set_instrument_codes(["org", "ignored", "*", "Ivioln", "ignored"])
    assert document.instrument_codes() == ["*Iorg", "*", "*", "*Ivioln", "*"]
    assert document.header.instrument_code_line is not None
    assert document.header.instrument_abbr_line is not None
    assert document.header.instrument_code_line == document.header.instrument_abbr_line - 1
    assert document.lines[document.header.instrument_code_line] == "*Iorg\t*\t*\t*Ivioln\t*"


def test_updates_existing_instrument_code_row() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*\t*\t*part1\t*\n"
        "*staff2\t*\t*\t*staff1\t*\n"
        "*Iorg\t*\t*\t*Ivioln\t*\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.set_instrument_codes(["*Iorg", "*", "*", "*Iclars", "*"])
    assert document.instrument_codes()[3] == "*Iclars"


def test_updates_names_with_protected_prefixes() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*\t*\t*part1\t*\n"
        "*staff2\t*\t*\t*staff1\t*\n"
        '*I"Organo.\t*\t*\t*I"Violino.\t*\n'
        "*I'Org\t*\t*\t*I'Vln\t*\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.set_instrument_names(["Organo", "", "", "Clarino", ""])
    assert document.set_instrument_abbreviations(["Org", "", "", "Cl", ""])
    assert document.fields(document.header.instrument_name_line)[3] == '*I"Clarino'
    assert document.fields(document.header.instrument_abbr_line)[3] == "*I'Cl"


def test_adds_instrument_group_before_class_and_code() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\n*ICklav\t*ICvox\n*Iorgan\t*Ibass\n*-\t*-\n"
    )

    assert document.set_instrument_groups(["cont", ""])
    assert document.instrument_groups() == ["*IGcont", "*"]
    assert document.lines[1:4] == [
        "*IGcont\t*",
        "*ICklav\t*ICvox",
        "*Iorgan\t*Ibass",
    ]
    assert document.remove_instrument_groups()
    assert document.instrument_groups() == ["*", "*"]
    assert document.instrument_codes() == ["*Iorgan", "*Ibass"]


def test_creates_missing_staff_row_after_part() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*part2\t*\t*\t*part1\t*part1\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.propagate_kern_assignments() is True
    assert document.header.part_line is not None
    assert document.header.staff_line == document.header.part_line + 1
    assert document.fields(document.header.part_line) == [
        "*part2",
        "*part2",
        "*part2",
        "*part1",
        "*part1",
    ]
    assert document.fields(document.header.staff_line) == [
        "*staff2",
        "*staff2",
        "*staff2",
        "*staff1",
        "*staff1",
    ]


def test_creates_missing_part_row_before_staff() -> None:
    document = HumdrumDocument.from_text(
        f"{EXCLUSIVE}\n*staff2\t*\t*\t*staff1\t*staff1\n=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.propagate_kern_assignments() is True
    assert document.header.part_line is not None
    assert document.header.staff_line == document.header.part_line + 1
    assert document.fields(document.header.part_line) == [
        "*part2",
        "*part2",
        "*part2",
        "*part1",
        "*part1",
    ]
    assert document.fields(document.header.staff_line) == [
        "*staff2",
        "*staff2",
        "*staff2",
        "*staff1",
        "*staff1",
    ]


def test_creates_missing_part_and_staff_rows_after_exclusive_record() -> None:
    document = HumdrumDocument.from_text(f"{EXCLUSIVE}\n=1\t=1\t=1\t=1\t=1\n")

    assert document.propagate_kern_assignments() is True
    assert document.header.part_line == document.header.exclusive_line + 1
    assert document.header.staff_line == document.header.part_line + 1
    assert document.lines[1:3] == [
        "*part2\t*part2\t*part2\t*part1\t*part1",
        "*staff2\t*staff2\t*staff2\t*staff1\t*staff1",
    ]


def test_uploaded_file_has_sixteen_spines() -> None:
    sample = Path(__file__).parents[2] / "upload" / "data.krn"
    if not sample.exists():
        pytest.skip("Załączony plik jest dostępny tylko w środowisku roboczym.")

    document = HumdrumDocument.from_path(sample)

    assert document.spine_count == 16


def test_recalculates_parts_and_staffs_with_keyboard_pairs() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**fing\t**kern\t**text\t**kern\t**kern\n"
        "*part9\t*\t*part8\t*\t*part7\t*part6\n"
        "*staff9\t*\t*staff8\t*\t*staff7\t*staff6\n"
        '*I"Organo\t*\t*I"Organo\t*\t*I"Piano\t*I"Piano\n'
        "*ICklav\t*\t*ICklav\t*\t*ICklav\t*ICklav\n"
        "=1\t=1\t=1\t=1\t=1\t=1\n"
    )

    assert document.propagate_kern_assignments() is True
    assert document.fields(document.header.part_line) == [
        "*part2",
        "*part2",
        "*part2",
        "*part2",
        "*part1",
        "*part1",
    ]
    assert document.fields(document.header.staff_line) == [
        "*staff4",
        "*staff4",
        "*staff3",
        "*staff3",
        "*staff2",
        "*staff1",
    ]


def test_adds_updates_and_removes_system_decoration() -> None:
    document = HumdrumDocument.from_text("!!!COM: Test, Composer\n**kern\n*part1\n*staff1\n*-\n")

    assert document.system_decoration() == ""
    assert document.set_system_decoration("[(s1)]") is True
    assert document.system_decoration() == "[(s1)]"
    assert document.lines[1] == "!!!system-decoration: [(s1)]"
    assert document.set_system_decoration("[(s1,s2)]") is True
    assert document.system_decoration() == "[(s1,s2)]"
    assert document.set_system_decoration("") is True
    assert document.system_decoration() == ""
    assert all(not line.startswith("!!!system-decoration:") for line in document.lines)


def test_adds_segment_as_first_line() -> None:
    document = HumdrumDocument.from_text("!!!COM: Test, Composer\n**kern\n*-\n")

    assert document.set_segment("test.krn") is True
    assert document.lines[0] == "!!!!SEGMENT: test.krn"
    assert document.set_segment("test.krn") is False


def test_updates_moves_and_deduplicates_segment() -> None:
    document = HumdrumDocument.from_text(
        "!!!COM: Test, Composer\n!!!!SEGMENT: old.krn\n!!!!SEGMENT: duplicate.krn\n**kern\n*-\n"
    )

    assert document.set_segment("new.krn") is True
    assert document.lines[0] == "!!!!SEGMENT: new.krn"
    assert sum(line.startswith("!!!!SEGMENT:") for line in document.lines) == 1


def test_marks_text_italics_using_existing_interpretation_records() -> None:
    document = HumdrumDocument.from_text("**text\nKy-\n*\n! komentarz\n/ri-\ne/\n*\nA-\n*-\n")

    assert document.mark_text_italics() == (True, [])
    assert document.lines == [
        "**text",
        "Ky-",
        "*ij",
        "! komentarz",
        "ri-",
        "e",
        "*Xij",
        "A-",
        "*-",
    ]


def test_inserts_text_italics_around_local_comments() -> None:
    document = HumdrumDocument.from_text(
        "**text\nGlo-\n! pierwszy komentarz\n! drugi komentarz\n/ri-a/\nPa-\ntri\n*-\n"
    )

    assert document.mark_text_italics() == (True, [])
    assert document.lines == [
        "**text",
        "Glo-",
        "*ij",
        "! pierwszy komentarz",
        "! drugi komentarz",
        "ri-a",
        "*Xij",
        "Pa-",
        "tri",
        "*-",
    ]


def test_joins_adjacent_text_italic_ranges() -> None:
    document = HumdrumDocument.from_text("**text\n/Do\nmi\nne/\n/De-\nus/\nA-\nmen\n*-\n")

    assert document.mark_text_italics() == (True, [])
    assert document.lines == [
        "**text",
        "*ij",
        "Do",
        "mi",
        "ne",
        "De-",
        "us",
        "*Xij",
        "A-",
        "men",
        "*-",
    ]


def test_reports_all_text_italic_errors_with_staff_context() -> None:
    source = (
        "**kern\t**text\t**kern\t**text\n"
        "*staff2\t*staff2\t*staff1\t*staff1\n"
        '*I"Violino\t*\t*I"Violoncello\t*\n'
        "*I'vl\t*\t*\t*\n"
        "4c\t/Ky-\t4C\t-e/\n"
        "*-\t*-\t*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    changed, warnings = document.mark_text_italics()

    assert changed is False
    assert warnings == [
        "Brak zamknięcia kursywy — staff 2 (vl), linia 5: /Ky-",
        "Brak otwarcia kursywy — staff 1 (Violoncello), linia 5: -e/",
    ]
    assert document.to_text() == source


def test_reports_text_italic_spine_split_as_an_error() -> None:
    source = (
        "**kern\t**text\n*staff1\t*staff1\n*I\"Voce\t*\n*I'V\t*\n4c\t/Ky-\n*\t*^\n4d\te/\n*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    changed, warnings = document.mark_text_italics()

    assert changed is False
    assert warnings == ["Błędne rozdwojenie spine’u **text — staff 1 (V), linia 6: *^"]
    assert document.to_text() == source


def test_combines_text_italic_markers_in_shared_records() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**text\t**mod-text\n"
        "*staff1\t*staff1\t*staff1\n"
        '*I"Voce\t*\t*\n'
        "*I'V\t*\t*\n"
        "4c\t/Ky-\t/Glo-\n"
        "4d\te/\tria/\n"
        "*-\t*-\t*-\n"
    )

    assert document.mark_text_italics() == (True, [])
    assert document.lines == [
        "**kern\t**text\t**mod-text",
        "*staff1\t*staff1\t*staff1",
        '*I"Voce\t*\t*',
        "*I'V\t*\t*",
        "*\t*ij\t*ij",
        "4c\tKy-\tGlo-",
        "4d\te\tria",
        "*\t*Xij\t*Xij",
        "*-\t*-\t*-",
    ]


def test_leaves_text_without_italic_markers_unchanged() -> None:
    source = "**text\nKy-\nri-\ne\n*-\n"
    document = HumdrumDocument.from_text(source)

    assert document.mark_text_italics() == (False, [])
    assert document.to_text() == source


def test_does_not_place_text_italics_in_spine_manipulator_records() -> None:
    document = HumdrumDocument.from_text(
        "**text\t**kern\n"
        "Ky-\t4c\n"
        "*\t*^\n"
        "*\t*v\t*v\n"
        "/ri-\t4d\n"
        "e/\t4e\n"
        "*\t*^\n"
        "*\t*v\t*v\n"
        "A-\t4f\n"
        "*-\t*-\n"
    )

    assert document.mark_text_italics() == (True, [])
    assert document.lines == [
        "**text\t**kern",
        "Ky-\t4c",
        "*\t*^",
        "*\t*v\t*v",
        "*ij\t*",
        "ri-\t4d",
        "e\t4e",
        "*Xij\t*",
        "*\t*^",
        "*\t*v\t*v",
        "A-\t4f",
        "*-\t*-",
    ]


def test_marks_valid_italics_and_reports_invalid_fragments() -> None:
    source = (
        "**kern\t**text\t**kern\t**text\n"
        "*staff2\t*staff2\t*staff1\t*staff1\n"
        "*I'vl\t*\t*I'vc\t*\n"
        "4c\t/Ky-\t4C\t/Do-\n"
        "4d\tri-\t4D\tmi\n"
        "4e\te/\t4E\tne\n"
        "4f\tA-\t4F\tmen\n"
        "*-\t*-\t*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    changed, warnings = document.mark_text_italics()

    assert changed is True
    assert warnings == [
        "Brak zamknięcia kursywy — staff 1 (vc), linia 4: /Do-",
    ]
    assert document.lines == [
        "**kern\t**text\t**kern\t**text",
        "*staff2\t*staff2\t*staff1\t*staff1",
        "*I'vl\t*\t*I'vc\t*",
        "*\t*ij\t*\t*",
        "4c\tKy-\t4C\t/Do-",
        "4d\tri-\t4D\tmi",
        "4e\te\t4E\tne",
        "*\t*Xij\t*\t*",
        "4f\tA-\t4F\tmen",
        "*-\t*-\t*-\t*-",
    ]


def test_corrects_custos_comments_before_barline() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\t**kern\n"
        "*staff3\t*staff2\t*staff1\n"
        "!LO:SIC:custos G:v\t"
        "!LO:SIC:custos:G:t=v\t"
        "!LO:TX:t=P:problem&colon;custos:f#:v\n"
        "4c\t4d\t4e\n"
        "! pierwszy komentarz\t!\t! trzeci komentarz\n"
        "=2\t=2\t=2\n"
        "4d\t4e\t4f#\n"
        "*-\t*-\t*-\n"
    )

    assert document.correct_custos() is True
    assert document.lines == [
        "**kern\t**kern\t**kern",
        "*staff3\t*staff2\t*staff1",
        "!\t!\t!",
        "4c\t4d\t4e",
        "*custos:G\t*custos:G\t*custos:f#",
        "! pierwszy komentarz\t!\t! trzeci komentarz",
        "=2\t=2\t=2",
        "4d\t4e\t4f#",
        "*-\t*-\t*-",
    ]


def test_corrects_custos_before_next_note_using_empty_interpretation() -> None:
    document = HumdrumDocument.from_text(
        "**kern\n"
        "*staff1\n"
        "!LO:TX:problem=custos a:v\n"
        "4c\n"
        "*\n"
        "! komentarz przed następną nutą\n"
        "4d\n"
        "*-\n"
    )

    assert document.correct_custos() is True
    assert document.lines == [
        "**kern",
        "*staff1",
        "!",
        "4c",
        "*custos:a",
        "! komentarz przed następną nutą",
        "4d",
        "*-",
    ]


def test_inserts_custos_directly_before_next_note() -> None:
    document = HumdrumDocument.from_text(
        "**kern\n*staff1\n!LO:SIC&colon;custos:cc:t=v\n4c\n4d\n*-\n"
    )

    assert document.correct_custos() is True
    assert document.lines == [
        "**kern",
        "*staff1",
        "!",
        "4c",
        "*custos:cc",
        "4d",
        "*-",
    ]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "!LO:SIC:custos:G:t=v\n4c\n!LO:SIC:custos:A:t=v\n4d\n*-\n",
            "Drugi custos przed następną nutą",
        ),
        (
            "!LO:SIC:custos\n4c\n4d\n*-\n",
            "Brak dźwięku w oznaczeniu custos",
        ),
        (
            "!LO:SIC:custos:G:t=v\n*-\n",
            "Brak nuty opisanej przez custos",
        ),
        (
            "!LO:SIC:custos:G:t=v\n4c\n*^\n4d\n*-\n",
            "Błędne rozdwojenie spine’u **kern",
        ),
    ],
)
def test_reports_custos_errors_without_changing_document(
    body: str,
    message: str,
) -> None:
    source = f"**kern\n*staff1\n*I'vl\n{body}"
    document = HumdrumDocument.from_text(source)
    original_lines = document.lines.copy()

    with pytest.raises(HumdrumError) as caught:
        document.correct_custos()

    assert message in str(caught.value)
    assert document.lines == original_lines


def test_hides_selected_kern_and_dynam_in_inclusive_measure_range() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\t**kern\t**dynam\n"
        "*staff2\t*staff2\t*staff1\t*staff1\n"
        "=1\t=1\t=1\t=1\n"
        "4c\tf\t4e\tp\n"
        "=2\t=2\t=2\t=2\n"
        "(16ccc#\\;LL\tf<\t4e\tpp\n"
        "4d)\t>\t4f\t<\n"
        "=3\t=3\t=3\t=3\n"
        "[yy4eyy\tppyy\t[4g\tmf\n"
        "4e]\t<\t4g]\t>\n"
        "=4\t=4\t=4\t=4\n"
        "4f\t.\t4a\tff\n"
        "*-\t*-\t*-\t*-\n"
    )

    assert (
        document.hide_measure_range(
            start_measure=2,
            end_measure=3,
            kern_columns={0},
            duplicate_existing=True,
        )
        is True
    )
    assert document.lines == [
        "**kern\t**dynam\t**kern\t**dynam",
        "*staff2\t*staff2\t*staff1\t*staff1",
        "=1\t=1\t=1\t=1",
        "4c\tf\t4e\tp",
        "=2\t=2\t=2\t=2",
        "(yy16ccc#\\;LLyy\tf<yy\t4e\tpp",
        "4d)yy\t>yy\t4f\t<",
        "=3\t=3\t=3\t=3",
        "[yyyy4eyyyy\tppyyyy\t[4g\tmf",
        "4e]yy\t<yy\t4g]\t>",
        "=4\t=4\t=4\t=4",
        "4f\t.\t4a\tff",
        "*-\t*-\t*-\t*-",
    ]


@pytest.mark.parametrize(
    ("selected_columns", "expected_dynam"),
    [
        ({0}, "f"),
        ({1}, "f"),
        ({0, 1}, "fyy"),
    ],
)
def test_hides_shared_dynam_only_when_all_related_kerns_are_selected(
    selected_columns: set[int],
    expected_dynam: str,
) -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\t**dynam\n"
        "*staff1\t*staff1\t*staff1\n"
        "=2\t=2\t=2\n"
        "4c\t4e\tf\n"
        "=3\t=3\t=3\n"
        "4d\t4f\t.\n"
        "*-\t*-\t*-\n"
    )

    assert (
        document.hide_measure_range(
            start_measure=2,
            end_measure=2,
            kern_columns=selected_columns,
        )
        is True
    )

    expected_first_kern = "4cyy" if 0 in selected_columns else "4c"
    expected_second_kern = "4eyy" if 1 in selected_columns else "4e"
    assert document.lines[3] == (f"{expected_first_kern}\t{expected_second_kern}\t{expected_dynam}")


def test_hides_both_split_branches_and_the_merged_kern() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\n"
        "*staff1\t*staff1\n"
        "=2a\t=2a\n"
        "4c\tf\n"
        "*^\t*\n"
        "(4d\t4e\t<\n"
        "4f\t4g\t.\n"
        "*v\t*v\t*\n"
        "4a\tff\n"
        "=3\t=3\n"
        "4b\tp\n"
        "*-\t*-\n"
    )

    assert (
        document.hide_measure_range(
            start_measure=2,
            end_measure=2,
            kern_columns={0},
        )
        is True
    )
    assert document.lines == [
        "**kern\t**dynam",
        "*staff1\t*staff1",
        "=2a\t=2a",
        "4cyy\tfyy",
        "*^\t*",
        "(yy4dyy\t4eyy\t<yy",
        "4fyy\t4gyy\t.",
        "*v\t*v\t*",
        "4ayy\tffyy",
        "=3\t=3",
        "4b\tp",
        "*-\t*-",
    ]


@pytest.mark.parametrize(
    "manipulator_line",
    [
        "*x\t*x",
        "*+\t*",
    ],
)
def test_rejects_unsupported_manipulators_when_hiding_range(
    manipulator_line: str,
) -> None:
    source = (
        f"**kern\t**kern\n*staff2\t*staff1\n=2\t=2\n4c\t4e\n{manipulator_line}\n4d\t4f\n*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)
    original_lines = document.lines.copy()

    with pytest.raises(HumdrumError, match="Nieobsługiwany manipulator spine’u"):
        document.hide_measure_range(
            start_measure=2,
            end_measure=2,
            kern_columns={0},
        )

    assert document.lines == original_lines


def test_does_not_duplicate_existing_yy_by_default() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\n*staff1\t*staff1\n=2\t=2\n[yy4cyy\tppyy\n4d)yy\t<yy\n*-\t*-\n"
    )
    original_lines = document.lines.copy()

    assert (
        document.hide_measure_range(
            start_measure=2,
            end_measure=2,
            kern_columns={0},
        )
        is False
    )
    assert document.lines == original_lines


def test_caps_existing_yy_at_four() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\n"
        "*staff1\t*staff1\n"
        "=2\t=2\n"
        "[yyyyyy4cyyyyyy\tppyyyyyy\n"
        "4d)yyyyyy\t<yyyyyy\n"
        "*-\t*-\n"
    )

    assert (
        document.hide_measure_range(
            start_measure=2,
            end_measure=2,
            kern_columns={0},
            duplicate_existing=True,
        )
        is True
    )
    assert document.lines == [
        "**kern\t**dynam",
        "*staff1\t*staff1",
        "=2\t=2",
        "[yyyy4cyyyy\tppyyyy",
        "4d)yyyy\t<yyyy",
        "*-\t*-",
    ]


def test_edits_existing_instrument_classes() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**text\t**kern\n*Ivioln\t*\t*Icello\n*ICstr\t*\t*ICstr\n*-\t*-\t*-\n"
    )

    assert document.set_instrument_classes(["vox", "pomijane", "klav"]) is True
    assert document.lines[2] == "*ICvox\t*\t*ICklav"
    assert document.set_instrument_classes(["vox", "", "klav"]) is False


def test_right_aligns_dynamics_in_selected_measure_and_kern() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\t**kern\t**dynam\n"
        "*staff2\t*staff2\t*staff1\t*staff1\n"
        "=1\t=1\t=1\t=1\n"
        "4c\tp\t4e\tpp\n"
        "=2\t=2\t=2\t=2\n"
        "!\t!\t!\t!LO:DY:Y=20\n"
        "4d\tf\t4f\tmf\n"
        "!\t!LO:DY:a:B\t!\t!\n"
        "4e\tsfz\t4g\t>\n"
        "4f\tpp\t4a\t.\n"
        "4g\t<\t4b\tp\n"
        "=3\t=3\t=3\t=3\n"
        "4a\tff\t4c\tp\n"
        "*-\t*-\t*-\t*-\n"
    )

    assert (
        document.right_align_dynamics(
            start_measure=2,
            end_measure=2,
            kern_columns={0},
        )
        == 3
    )
    assert document.lines == [
        "**kern\t**dynam\t**kern\t**dynam",
        "*staff2\t*staff2\t*staff1\t*staff1",
        "=1\t=1\t=1\t=1",
        "4c\tp\t4e\tpp",
        "=2\t=2\t=2\t=2",
        "!\t!LO:DY:rj\t!\t!LO:DY:Y=20",
        "4d\tf\t4f\tmf",
        "!\t!LO:DY:a:B:rj\t!\t!",
        "4e\tsfz\t4g\t>",
        "!\t!LO:DY:rj\t!\t!",
        "4f\tpp\t4a\t.",
        "4g\t<\t4b\tp",
        "=3\t=3\t=3\t=3",
        "4a\tff\t4c\tp",
        "*-\t*-\t*-\t*-",
    ]


def test_right_aligns_dynamics_from_measure_to_end_without_staff_row() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\t**kern\t**dynam\n"
        "=1\t=1\t=1\t=1\n"
        "4c\tp\t4e\tpp\n"
        "=2\t=2\t=2\t=2\n"
        "4d\tf\t4f\tmf\n"
        "=3\t=3\t=3\t=3\n"
        "4e\tff\t4g\tsfz\n"
        "*-\t*-\t*-\t*-\n"
    )

    assert (
        document.right_align_dynamics(
            start_measure=2,
            end_measure=None,
            kern_columns={2},
        )
        == 2
    )
    assert document.lines == [
        "**kern\t**dynam\t**kern\t**dynam",
        "=1\t=1\t=1\t=1",
        "4c\tp\t4e\tpp",
        "=2\t=2\t=2\t=2",
        "!\t!\t!\t!LO:DY:rj",
        "4d\tf\t4f\tmf",
        "=3\t=3\t=3\t=3",
        "!\t!\t!\t!LO:DY:rj",
        "4e\tff\t4g\tsfz",
        "*-\t*-\t*-\t*-",
    ]


def test_does_not_duplicate_right_alignment_or_modify_hairpins() -> None:
    source = (
        "**kern\t**dynam\n"
        "=1\t=1\n"
        "!\t!LO:DY:rj:Y=10\n"
        "4c\tp\n"
        "4d\t<\n"
        "4e\t(\n"
        "4f\t[\n"
        "4g\t>\n"
        "4a\t)\n"
        "4b\t]\n"
        "*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert (
        document.right_align_dynamics(
            start_measure=None,
            end_measure=None,
            kern_columns={0},
        )
        == 0
    )
    assert document.to_text() == source


def test_right_aligns_dynamics_shared_by_selected_kern() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\t**dynam\n*staff1\t*staff1\t*staff1\n=1\t=1\t=1\n4c\t4e\tf\n*-\t*-\t*-\n"
    )

    assert (
        document.right_align_dynamics(
            start_measure=None,
            end_measure=None,
            kern_columns={0},
        )
        == 1
    )
    assert document.lines == [
        "**kern\t**kern\t**dynam",
        "*staff1\t*staff1\t*staff1",
        "=1\t=1\t=1",
        "!\t!\t!LO:DY:rj",
        "4c\t4e\tf",
        "*-\t*-\t*-",
    ]


def test_colors_selected_notation_elements() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\t**kern\t**dynam\n"
        "*staff1\t*staff1\t*staff2\t*staff2\n"
        "*clefG2\t*\t*clefG2\t*\n"
        "=1\t=1\t=1\t=1\n"
        "([4c#'\t<\t4e-^\tf\n"
        "!LO:TX:t=solo\t!\t!\t!\n"
        "*clefF4\t*\t*\t*\n"
        "4d_~\tsfz\t4f\tp\n"
        "=2\t=2\t=2\t=2\n"
        "4e-\tff\t4g#\tpp\n"
        "*-\t*-\t*-\t*-\n"
    )

    assert (
        document.color_notation_elements(
            start_measure=1,
            end_measure=1,
            kern_columns={0},
            color="blue",
            elements={
                "accidentals",
                "articulations",
                "hairpins",
                "dynamics",
                "clefs",
                "ties",
                "slurs",
                "texts",
            },
        )
        == 10
    )
    assert document.lines == [
        "**kern\t**dynam\t**kern\t**dynam",
        "*staff1\t*staff1\t*staff2\t*staff2",
        "*clefG2\t*\t*clefG2\t*",
        "=1\t=1\t=1\t=1",
        "!LO:ACC:color=blue\t!LO:HP:color=blue\t!\t!",
        "!LO:ART:color=blue\t!\t!\t!",
        "!LO:T:color=blue\t!\t!\t!",
        "!LO:S:color=blue\t!\t!\t!",
        "([4c#'\t<\t4e-^\tf",
        "!LO:TX:t=solo:color=blue\t!\t!\t!",
        "!LO:CL:color=blue\t!\t!\t!",
        "*clefF4\t*\t*\t*",
        "!LO:ART:color=blue\t!LO:DY:color=blue\t!\t!",
        "!LO:T:color=blue\t!\t!\t!",
        "4d_~\tsfz\t4f\tp",
        "=2\t=2\t=2\t=2",
        "4e-\tff\t4g#\tpp",
        "*-\t*-\t*-\t*-",
    ]


def test_extends_existing_color_layouts_without_overwriting_color() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\n"
        "*staff1\t*staff1\n"
        "=1\t=1\n"
        "!LO:ACC:X=2\t!LO:HP:color=purple\n"
        "!LO:ART:color=red\t!\n"
        "([4c#'\t<\n"
        "*-\t*-\n"
    )

    assert (
        document.color_notation_elements(
            start_measure=None,
            end_measure=None,
            kern_columns={0},
            color="dodgerblue",
            elements={
                "accidentals",
                "articulations",
                "hairpins",
                "ties",
                "slurs",
            },
        )
        == 3
    )
    assert document.lines == [
        "**kern\t**dynam",
        "*staff1\t*staff1",
        "=1\t=1",
        "!LO:ACC:X=2:color=dodgerblue\t!LO:HP:color=purple",
        "!LO:ART:color=red\t!",
        "!LO:T:color=dodgerblue\t!",
        "!LO:S:color=dodgerblue\t!",
        "([4c#'\t<",
        "*-\t*-",
    ]


def test_compacts_and_groups_local_comments_after_first_barline() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\n"
        "!LO:TX:t=przed\t!\n"
        "=1\t=1\n"
        "!LO:TX:t=dupasraka\t!LO:TX:t=Allegro\n"
        "!\t!\n"
        "!LO:TX:t=Allegro\t!LO:TX:t=dupasraka\n"
        "!LO:ACC:color=red\t!LO:ACC:color=blue\n"
        "!!LO:TX:t=globalny\n"
        "4c\t4e\n"
        "*-\t*-\n"
    )

    assert document.compact_local_comment_records() is True
    assert document.lines == [
        "**kern\t**kern",
        "!LO:TX:t=przed\t!",
        "=1\t=1",
        "!\t!",
        "!LO:TX:t=dupasraka\t!LO:TX:t=dupasraka",
        "!LO:TX:t=Allegro\t!LO:TX:t=Allegro",
        "!LO:ACC:color=red\t!LO:ACC:color=blue",
        "!!LO:TX:t=globalny",
        "4c\t4e",
        "*-\t*-",
    ]


def test_lo_mo_does_not_block_sorting_in_other_columns() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\n=1\t=1\n!A\t!\n!\t!B\n!LO:MO:n=1\t!\n!\t!C\n!D\t!\n4c\t4e\n*-\t*-\n"
    )

    assert document.compact_local_comment_records() is True
    assert document.lines == [
        "**kern\t**kern",
        "=1\t=1",
        "!\t!",
        "!\t!",
        "!A\t!",
        "!LO:MO:n=1\t!B",
        "!D\t!C",
        "4c\t4e",
        "*-\t*-",
    ]


def test_compacts_interpretations_and_places_part_above_staff() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\n"
        "*before1\t*\n"
        "*\t*before2\n"
        "=1\t=1\n"
        "*staff1\t*\n"
        "*clefF4\t*part2\n"
        '*part1\t*I"Cello\n'
        '*I"Violin\t*staff2\n'
        "*\t*clefF4\n"
        "4c\t4e\n"
        "*-\t*-\n"
    )

    assert document.compact_interpretation_records() is True
    assert document.lines == [
        "**kern\t**kern",
        "*before1\t*",
        "*\t*before2",
        "=1\t=1",
        "*\t*",
        '*part1\t*I"Cello',
        "*staff1\t*part2",
        "*clefF4\t*staff2",
        '*I"Violin\t*clefF4',
        "4c\t4e",
        "*-\t*-",
    ]


def test_places_dynamic_layout_comments_directly_before_tokens() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\t**kern\t**dynam\n"
        "=1\t=1\t=1\t=1\n"
        "!\t!LO:DY:rj\t!LO:TX:t=Andante\t!\n"
        "!LO:TX:t=Allegro\t!\t!\t!LO:HP:color=red\n"
        "4c\tp\t4e\t<\n"
        "*-\t*-\t*-\t*-\n"
    )

    assert document.compact_local_comment_records() is True
    assert document.lines == [
        "**kern\t**dynam\t**kern\t**dynam",
        "=1\t=1\t=1\t=1",
        "!\t!\t!\t!",
        "!LO:TX:t=Allegro\t!LO:DY:rj\t!LO:TX:t=Andante\t!LO:HP:color=red",
        "4c\tp\t4e\t<",
        "*-\t*-\t*-\t*-",
    ]


def test_lo_mo_preserves_only_its_own_column_order() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**dynam\n"
        "=1\t=1\n"
        "!A\t!LO:DY:rj\n"
        "!LO:MO:color=red\t!\n"
        "!B\t!LO:TX:t=forte\n"
        "4c\tf\n"
        "*-\t*-\n"
    )

    assert document.compact_local_comment_records() is True
    assert document.lines == [
        "**kern\t**dynam",
        "=1\t=1",
        "!A\t!",
        "!LO:MO:color=red\t!LO:TX:t=forte",
        "!B\t!LO:DY:rj",
        "4c\tf",
        "*-\t*-",
    ]


def test_compacts_kern_comments_against_tokens_before_aligning_them() -> None:
    document = HumdrumDocument.from_text(
        "**kern\t**kern\t**kern\n"
        "=1\t=1\t=1\n"
        "!LO:ART:a\t!LO:TX:t=Allegro\t!\n"
        "!\t!LO:ART:b\t!LO:TX:t=Allegro\n"
        "!LO:TX:t=Allegro\t!\t!\n"
        "4c\t4e\t4g\n"
        "*-\t*-\t*-\n"
    )

    assert document.compact_local_comment_records() is True
    assert document.lines == [
        "**kern\t**kern\t**kern",
        "=1\t=1\t=1",
        "!\t!\t!",
        "!LO:ART:a\t!LO:ART:b\t!",
        "!LO:TX:t=Allegro\t!LO:TX:t=Allegro\t!LO:TX:t=Allegro",
        "4c\t4e\t4g",
        "*-\t*-\t*-",
    ]


def test_detects_numbered_measures() -> None:
    document = HumdrumDocument.from_text("**kern\t**kern\n=1\t=1\n4c\t4e\n==12\t==12\n*-\t*-\n")

    assert document.has_numbered_measures() is True


def test_reports_no_measure_numbers_for_unnumbered_barlines() -> None:
    document = HumdrumDocument.from_text("**kern\t**kern\n=\t=\n4c\t4e\n==\t==\n*-\t*-\n")

    assert document.has_numbered_measures() is False


def test_sorts_header_rows_and_preserves_other_records() -> None:
    document = HumdrumDocument.from_text(
        "!!!OTL: Test\n"
        "**kern\n"
        "*I'Vln\n"
        "*clefG2\n"
        '*I"Violin\n'
        "*Ivioln\n"
        "*ICstr\n"
        "*IGstrings\n"
        "*staff1\n"
        "*part1\n"
        "*M4/4\n"
        "=1\n"
        "1c\n"
        "*-\n"
    )
    original_count = len(document.lines)

    assert document.sort_header_rows() is True
    assert document.lines == [
        "!!!OTL: Test",
        "**kern",
        "*part1",
        "*clefG2",
        "*staff1",
        "*IGstrings",
        "*ICstr",
        "*Ivioln",
        '*I"Violin',
        "*I'Vln",
        "*M4/4",
        "=1",
        "1c",
        "*-",
    ]
    assert len(document.lines) == original_count
    assert document.header.part_line == 2
    assert document.header.staff_line == 4
    assert document.header.instrument_group_line == 5
    assert document.header.instrument_class_line == 6
    assert document.header.instrument_code_line == 7
    assert document.header.instrument_name_line == 8
    assert document.header.instrument_abbr_line == 9
    assert document.sort_header_rows() is False


def test_reveal_measure_range_preserves_double_hidden_and_range():
    source = (
        "**kern\t**dynam\t**kern\n"
        "*staff1\t*staff1\t*staff2\n"
        "=1\t=1\t=1\n"
        "4cyy 4eyyyy\tpyy\t4gyy\n"
        "=2\t=2\t=2\n"
        "4ryy\t<yy\t4ryy\n"
        "=3\t=3\t=3\n"
        "4dyy\tfyy\t4ayy\n"
        "*-\t*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    changed = document.hide_measure_range(
        start_measure=1,
        end_measure=2,
        kern_columns={0},
        reveal=True,
    )

    assert changed
    assert document.to_text() == (
        "**kern\t**dynam\t**kern\n"
        "*staff1\t*staff1\t*staff2\n"
        "=1\t=1\t=1\n"
        "4c 4eyyyy\tp\t4gyy\n"
        "=2\t=2\t=2\n"
        "4r\t<\t4ryy\n"
        "=3\t=3\t=3\n"
        "4dyy\tfyy\t4ayy\n"
        "*-\t*-\t*-\n"
    )
    assert not document.hide_measure_range(
        start_measure=1,
        end_measure=2,
        kern_columns={0},
        reveal=True,
    )


def test_reveal_measure_range_reduces_double_hidden_once():
    document = HumdrumDocument.from_text("**kern\n=1\n4cyyyy 4eyy\n4ryyyy\n*-\n")

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        reveal=True,
        double_hidden="reduce",
    )
    assert document.to_text() == "**kern\n=1\n4cyy 4e\n4ryy\n*-\n"


def test_reveal_measure_range_removes_double_hidden():
    document = HumdrumDocument.from_text("**kern\n=1\n4cyyyy 4eyy\n4ryyyy\n*-\n")

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        reveal=True,
        double_hidden="remove",
    )
    assert document.to_text() == "**kern\n=1\n4c 4e\n4r\n*-\n"


def test_hide_and_reveal_rep_in_selected_range():
    source = (
        "**kern\t**kern\n"
        "=1\t=1\n"
        "*rep\t*rep\n"
        "4c\t4e\n"
        "=2\t=2\n"
        "*rep\t*rep\n"
        "4d\t4f\n"
        "*Xrep\t*Xrep\n"
        "=3\t=3\n"
        "*rep\t*rep\n"
        "4e\t4g\n"
        "*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert document.hide_measure_range(
        start_measure=2,
        end_measure=2,
        kern_columns={0},
    )
    assert document.to_text() == source.replace(
        "=2\t=2\n*rep\t*rep\n4d\t4f",
        "=2\t=2\n*repyy\t*rep\n4dyy\t4f",
    )

    assert document.hide_measure_range(
        start_measure=2,
        end_measure=2,
        kern_columns={0},
        reveal=True,
    )
    assert document.to_text() == source


def test_rep_double_hidden_options():
    document = HumdrumDocument.from_text("**kern\n=1\n*repyy\n4c\n*Xrep\n*-\n")

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        duplicate_existing=True,
    )
    assert "*repyyyy\n" in document.to_text()
    assert "*Xrep\n" in document.to_text()

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        reveal=True,
    )
    assert "*repyyyy\n" in document.to_text()

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        reveal=True,
        double_hidden="reduce",
    )
    assert "*repyy\n" in document.to_text()

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns={0},
        reveal=True,
        double_hidden="remove",
    )
    assert "*rep\n" in document.to_text()
    assert "*Xrep\n" in document.to_text()


def test_coloring_includes_both_range_boundaries_only() -> None:
    source = (
        "**kern\t**dynam\t**kern\n"
        "*staff1\t*staff1\t*staff2\n"
        "=1\t=1\t=1\n"
        "4c#\tp\t4g#\n"
        "=2\t=2\t=2\n"
        "4d#\tf\t4a#\n"
        "=3\t=3\t=3\n"
        "4e-\t<\t4b-\n"
        "=4\t=4\t=4\n"
        "4f#\t>\t4cc#\n"
        "*-\t*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert (
        document.color_notation_elements(
            start_measure=2,
            end_measure=3,
            kern_columns={0},
            color="blue",
            elements={"accidentals", "dynamics", "hairpins"},
        )
        == 4
    )

    assert document.to_text() == (
        "**kern\t**dynam\t**kern\n"
        "*staff1\t*staff1\t*staff2\n"
        "=1\t=1\t=1\n"
        "4c#\tp\t4g#\n"
        "=2\t=2\t=2\n"
        "!LO:ACC:color=blue\t!LO:DY:color=blue\t!\n"
        "4d#\tf\t4a#\n"
        "=3\t=3\t=3\n"
        "!LO:ACC:color=blue\t!LO:HP:color=blue\t!\n"
        "4e-\t<\t4b-\n"
        "=4\t=4\t=4\n"
        "4f#\t>\t4cc#\n"
        "*-\t*-\t*-\n"
    )


@pytest.mark.parametrize(
    "comment",
    [
        "!LO:TX:t=P:problem=custos jako łamanie pięciolinii",
        "!LO:TX:t=P:problem=custos: jako lamanie pieciolinii",
        "!LO:SIC:custos:G jako łamanie pięciolinii",
        "!LO:SIC:custos G jako LAMANIE pieciolinii",
        "!LO:SIC:custos:G dowolny opis",
        "!LO:SIC:custos G dowolny opis:v",
    ],
)
def test_preserves_descriptive_custos_comments(comment: str) -> None:
    source = f"**kern\n*staff1\n{comment}\n4c\n=2\n4d\n*-\n"
    document = HumdrumDocument.from_text(source)

    assert document.correct_custos() is False
    assert document.to_text() == source


def test_replace_in_range_changes_only_selected_data():
    source = (
        "**kern\t**kern\n"
        "=1\t=1\n"
        "4cyy\t4eyy\n"
        "=2\t=2\n"
        "!opis yy\t!opis yy\n"
        "*repyy\t*repyy\n"
        "4cyy 4eyyyy 4gyy\t4byy\n"
        "=3\t=3\n"
        "4ryy\t4ryy\n"
        "=4\t=4\n"
        "4dyy\t4fyy\n"
        "*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert (
        document.replace_in_measure_range(
            start_measure=2,
            end_measure=3,
            spine_columns={0},
            search="yy",
            replacement="yyyy",
        )
        == 3
    )

    expected = source.replace(
        "4cyy 4eyyyy 4gyy\t4byy",
        "4cyyyy 4eyyyy 4gyyyy\t4byy",
    ).replace("4ryy\t4ryy", "4ryyyy\t4ryy")
    assert document.to_text() == expected

    assert (
        document.replace_in_measure_range(
            start_measure=2,
            end_measure=3,
            spine_columns={0},
            search="yy",
            replacement="yyyy",
        )
        == 0
    )
    assert document.to_text() == expected


def test_replace_in_range_can_include_existing_yyyy():
    document = HumdrumDocument.from_text("**kern\n=1\n4cyy 4eyyyy\n*-\n")

    assert (
        document.replace_in_measure_range(
            start_measure=1,
            end_measure=1,
            spine_columns={0},
            search="yy",
            replacement="yyyy",
            preserve_yyyy=False,
        )
        == 3
    )
    assert document.to_text() == "**kern\n=1\n4cyyyy 4eyyyyyyyy\n*-\n"


def test_replace_in_range_is_case_sensitive_and_allows_deletion():
    document = HumdrumDocument.from_text("**text\n=1\nAbA\n.\n*-\n")

    assert (
        document.replace_in_measure_range(
            start_measure=1,
            end_measure=1,
            spine_columns={0},
            search="A",
            replacement="",
        )
        == 2
    )
    assert document.to_text() == "**text\n=1\nb\n.\n*-\n"


def test_replace_in_range_tracks_split_branches():
    source = "**kern\t**kern\n=1\t=1\n*^\t*\n4cyy\t4eyy\t4gyy\n*v\t*v\t*\n4dyy\t4fyy\n*-\t*-\n"
    document = HumdrumDocument.from_text(source)

    assert (
        document.replace_in_measure_range(
            start_measure=1,
            end_measure=1,
            spine_columns={0},
            search="yy",
            replacement="yyyy",
        )
        == 3
    )
    assert document.to_text() == (
        source.replace("4cyy", "4cyyyy").replace("4eyy", "4eyyyy").replace("4dyy", "4dyyyy")
    )


def test_replace_in_range_error_leaves_document_unchanged():
    source = "**text\n=1\nabc\nab\n*-\n"
    document = HumdrumDocument.from_text(source)

    with pytest.raises(HumdrumError):
        document.replace_in_measure_range(
            start_measure=1,
            end_measure=1,
            spine_columns={0},
            search="ab",
            replacement="",
        )

    assert document.to_text() == source


def test_replace_in_whole_file_includes_data_before_first_barline():
    source = (
        "**kern\t**kern\n"
        "!yy\t!yy\n"
        "*repyy\t*repyy\n"
        "4cyy\t4eyy\n"
        "=\t=\n"
        "4dyy\t4fyy\n"
        "=10\t=10\n"
        "4eyy\t4gyy\n"
        "*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert (
        document.replace_in_measure_range(
            start_measure=None,
            end_measure=None,
            spine_columns={0},
            search="yy",
            replacement="yyyy",
        )
        == 3
    )

    assert document.to_text() == (
        source.replace("4cyy", "4cyyyy")
        .replace("4dyy", "4dyyyy")
        .replace("4eyy\t4gyy", "4eyyyy\t4gyy")
    )


@pytest.mark.parametrize(
    ("header", "selected", "first_dynamic", "second_dynamic"),
    [
        ("", {0}, "fyy", "p"),
        (
            "*part2\t*part2\t*part1\t*part1\n",
            {0},
            "fyy",
            "p",
        ),
        (
            "*part1\t*part1\t*part1\t*part1\n",
            {0},
            "f",
            "p",
        ),
        (
            "*part1\t*part1\t*part1\t*part1\n",
            {0, 2},
            "fyy",
            "pyy",
        ),
        (
            "*staff1\t*staff1\t*staff1\t*staff1\n",
            {0},
            "f",
            "p",
        ),
        (
            "*part2\t*part2\t*part1\t*part1\n*staff2\t*staff1\t*staff1\t*staff2\n",
            {0},
            "f",
            "pyy",
        ),
        (
            "*staff2\t*staff99\t*staff1\t*staff1\n",
            {0},
            "f",
            "p",
        ),
    ],
)
def test_range_dynamics_assignment_and_reveal(header, selected, first_dynamic, second_dynamic):
    source = (
        "**kern\t**dynam\t**kern\t**dynam\n"
        f"{header}"
        "=1\t=1\t=1\t=1\n"
        "! komentarz\t!\t!\t!\n"
        "4c\tf\t4e\tp\n"
        "=2\t=2\t=2\t=2\n"
        "4d\tmf\t4f\tpp\n"
        "*-\t*-\t*-\t*-\n"
    )
    document = HumdrumDocument.from_text(source)

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns=selected,
    )

    first_note = "4cyy" if 0 in selected else "4c"
    second_note = "4eyy" if 2 in selected else "4e"
    expected_row = f"{first_note}\t{first_dynamic}\t{second_note}\t{second_dynamic}"
    assert document.to_text() == source.replace("4c\tf\t4e\tp", expected_row)

    assert document.hide_measure_range(
        start_measure=1,
        end_measure=1,
        kern_columns=selected,
        reveal=True,
    )
    assert document.to_text() == source
