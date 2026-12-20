from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ARTICULATION_SIGNIFIERS = frozenset({"'", "`", "~", "^", "u", "v"})

COLORABLE_ELEMENTS = frozenset(
    {
        "accidentals",
        "articulations",
        "hairpins",
        "dynamics",
        "clefs",
        "ties",
        "slurs",
        "texts",
    }
)


class HumdrumError(ValueError):
    """Raised when the requested Humdrum header cannot be interpreted safely."""


@dataclass
class HeaderBlock:
    exclusive_line: int
    part_line: int | None
    staff_line: int | None
    instrument_name_line: int | None
    instrument_abbr_line: int | None
    instrument_code_line: int | None
    instrument_class_line: int | None
    instrument_group_line: int | None

    @property
    def line_numbers(self) -> list[int]:
        candidates = [
            self.exclusive_line,
            self.part_line,
            self.staff_line,
            self.instrument_name_line,
            self.instrument_abbr_line,
            self.instrument_code_line,
            self.instrument_class_line,
            self.instrument_group_line,
        ]
        return [line for line in candidates if line is not None]


class HumdrumDocument:
    def __init__(self, lines: list[str], trailing_newline: bool = True) -> None:
        self.lines = lines
        self.trailing_newline = trailing_newline
        self.header = self._find_header()

    @classmethod
    def from_text(cls, text: str) -> HumdrumDocument:
        return cls(text.splitlines(), text.endswith(("\n", "\r")))

    @classmethod
    def from_path(cls, path: Path) -> HumdrumDocument:
        return cls.from_text(path.read_text(encoding="utf-8"))

    @property
    def spine_types(self) -> list[str]:
        return self.fields(self.header.exclusive_line)

    @property
    def spine_count(self) -> int:
        return len(self.spine_types)

    def fields(self, line_number: int) -> list[str]:
        return self.lines[line_number].split("\t")

    def replace_fields(self, line_number: int, fields: list[str]) -> None:
        if len(fields) != self.spine_count:
            raise HumdrumError(
                f"Rekord ma {len(fields)} pól zamiast wymaganych {self.spine_count}."
            )
        self.lines[line_number] = "\t".join(fields)

    def has_numbered_measures(self) -> bool:
        return any(
            re.match(r"^=+\d", field)
            for line in self.lines
            if line.startswith("=")
            for field in line.split("\t")
        )

    def propagate_kern_assignments(self) -> bool:

        spine_types = self.spine_types
        classes = self.instrument_classes()
        names = (
            self.fields(self.header.instrument_name_line)
            if self.header.instrument_name_line is not None
            else ["*"] * self.spine_count
        )
        kern_columns = [
            column for column, spine_type in enumerate(spine_types) if spine_type == "**kern"
        ]
        if not kern_columns:
            raise HumdrumError("Dokument nie zawiera żadnego spinu **kern.")
        staff_numbers = {
            column: number for number, column in enumerate(reversed(kern_columns), start=1)
        }
        part_numbers: dict[int, int] = {}
        current_part = 0
        right_kern: int | None = None
        for column in reversed(kern_columns):
            shares_keyboard_part = False
            if right_kern is not None:
                between = spine_types[column + 1 : right_kern]
                same_name = names[column] != "*" and names[column] == names[right_kern]
                keyboard_class = classes[column] == "*ICklav" and classes[right_kern] == "*ICklav"
                shares_keyboard_part = (
                    all(spine_type == "**fing" for spine_type in between)
                    and same_name
                    and keyboard_class
                )
            if not shares_keyboard_part:
                current_part += 1
            part_numbers[column] = current_part
            right_kern = column

        parts = ["*"] * self.spine_count
        staffs = ["*"] * self.spine_count
        active_part: int | None = None
        active_staff: int | None = None
        for column, spine_type in enumerate(spine_types):
            if spine_type == "**kern":
                active_part = part_numbers[column]
                active_staff = staff_numbers[column]
            if active_part is not None and active_staff is not None:
                parts[column] = f"*part{active_part}"
                staffs[column] = f"*staff{active_staff}"

        rows_created = False

        if self.header.part_line is None:
            insert_at = (
                self.header.staff_line
                if self.header.staff_line is not None
                else self.header.exclusive_line + 1
            )
            self.lines.insert(insert_at, "\t".join(parts))
            rows_created = True
            self.header = self._find_header()

        if self.header.staff_line is None:
            if self.header.part_line is None:
                raise HumdrumError("Nie udało się utworzyć wiersza *part…")

            insert_at = self.header.part_line + 1
            self.lines.insert(insert_at, "\t".join(staffs))
            rows_created = True
            self.header = self._find_header()

        if self.header.part_line is None or self.header.staff_line is None:
            raise HumdrumError("Nie udało się utworzyć wierszy *part… i *staff…")

        old_parts = self.fields(self.header.part_line)
        old_staffs = self.fields(self.header.staff_line)
        self._validate_width(old_parts, "*part")
        self._validate_width(old_staffs, "*staff")

        assignments_changed = parts != old_parts or staffs != old_staffs
        if assignments_changed:
            self.replace_fields(self.header.part_line, parts)
            self.replace_fields(self.header.staff_line, staffs)

        order_changed = self.sort_header_rows()
        return rows_created or assignments_changed or order_changed

    def instrument_codes(self) -> list[str]:
        if self.header.instrument_code_line is None:
            return ["*"] * self.spine_count
        return self.fields(self.header.instrument_code_line)

    def instrument_classes(self) -> list[str]:
        for line in self.lines[self.header.exclusive_line + 1 :]:
            if not line.startswith("*") or line.startswith("**"):
                break
            fields = line.split("\t")
            active = [value for value in fields if value != "*"]
            if active and all(value.startswith("*IC") for value in active):
                return fields
        return ["*"] * self.spine_count

    def set_instrument_classes(self, values: list[str]) -> bool:
        return self._set_existing_prefixed_row(
            self.header.instrument_class_line,
            values,
            "*IC",
            "klasy",
        )

    def instrument_groups(self) -> list[str]:
        if self.header.instrument_group_line is None:
            return ["*"] * self.spine_count
        return self.fields(self.header.instrument_group_line)

    def set_instrument_groups(self, values: list[str]) -> bool:
        self._validate_width(values, "*IG")
        normalized = [
            f"*IG{value.strip()}" if spine_type == "**kern" and value.strip() else "*"
            for spine_type, value in zip(self.spine_types, values, strict=True)
        ]
        if all(value == "*" for value in normalized):
            return False
        if self.header.instrument_group_line is not None:
            if self.fields(self.header.instrument_group_line) == normalized:
                return False
            self.replace_fields(self.header.instrument_group_line, normalized)
            return True

        self.lines.insert(
            self.header.exclusive_line + 1,
            "\t".join(normalized),
        )
        self.header = self._find_header()
        self.sort_header_rows()
        return True

    def remove_instrument_groups(self) -> bool:
        line_number = self.header.instrument_group_line
        if line_number is None:
            return False
        self.lines.pop(line_number)
        self.header.instrument_group_line = None
        for field_name in self.header.__dataclass_fields__:
            current = getattr(self.header, field_name)
            if isinstance(current, int) and current > line_number:
                setattr(self.header, field_name, current - 1)
        return True

    def set_instrument_names(self, values: list[str]) -> bool:
        return self._set_existing_prefixed_row(
            self.header.instrument_name_line, values, '*I"', "nazwy pełnej"
        )

    def set_instrument_abbreviations(self, values: list[str]) -> bool:
        return self._set_existing_prefixed_row(
            self.header.instrument_abbr_line, values, "*I'", "nazwy skróconej"
        )

    def _set_existing_prefixed_row(
        self, line_number: int | None, values: list[str], prefix: str, label: str
    ) -> bool:
        if line_number is None:
            raise HumdrumError(f"Brak wiersza {label} instrumentu.")
        self._validate_width(values, prefix)
        normalized = [
            prefix + value.strip() if spine_type == "**kern" and value.strip() else "*"
            for spine_type, value in zip(self.spine_types, values, strict=True)
        ]
        if self.fields(line_number) == normalized:
            return False
        self.replace_fields(line_number, normalized)
        return True

    def set_instrument_codes(self, values: list[str]) -> bool:
        self._validate_width(values, "*I")
        normalized: list[str] = []
        for spine_type, value in zip(self.spine_types, values, strict=True):
            if spine_type != "**kern":
                normalized.append("*")
                continue
            code = value.strip()
            if not code or code == "*":
                normalized.append("*")
            elif "\t" in code or "\n" in code or "\r" in code:
                raise HumdrumError("Kod instrumentu nie może zawierać tabulatora ani nowej linii.")
            elif code.startswith("*I"):
                normalized.append(code)
            elif code.startswith("I"):
                normalized.append(f"*{code}")
            else:
                normalized.append(f"*I{code.lstrip('*')}")

        current = self.instrument_codes()
        if current == normalized:
            return False

        if self.header.instrument_code_line is not None:
            self.replace_fields(self.header.instrument_code_line, normalized)
            return True

        self.lines.insert(
            self.header.exclusive_line + 1,
            "\t".join(normalized),
        )
        self.header = self._find_header()
        self.sort_header_rows()
        return True

    def system_decoration(self) -> str:
        prefix = "!!!system-decoration:"
        for line in self.lines:
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        return ""

    def set_system_decoration(self, value: str) -> bool:
        prefix = "!!!system-decoration:"
        normalized = value.strip()
        matches = [index for index, line in enumerate(self.lines) if line.startswith(prefix)]
        if normalized:
            replacement = f"{prefix} {normalized}"
            if len(matches) == 1 and self.lines[matches[0]] == replacement:
                return False
            if matches:
                self.lines[matches[0]] = replacement
                for index in reversed(matches[1:]):
                    del self.lines[index]
            else:
                self.lines.insert(self.header.exclusive_line, replacement)
        else:
            if not matches:
                return False
            for index in reversed(matches):
                del self.lines[index]
        self.header = self._find_header()
        return True

    def set_segment(self, filename: str) -> bool:
        prefix = "!!!!SEGMENT:"
        replacement = f"{prefix} {filename}"
        matches = [index for index, line in enumerate(self.lines) if line.startswith(prefix)]
        if matches == [0] and self.lines[0] == replacement:
            return False

        for index in reversed(matches):
            del self.lines[index]
        self.lines.insert(0, replacement)
        self.header = self._find_header()
        return True

    def _text_spine_label(self, column: int) -> str:
        staff = "*"
        if self.header.staff_line is not None:
            staff = self.fields(self.header.staff_line)[column]

        staff_number = staff.removeprefix("*staff") if staff.startswith("*staff") else "?"
        kern_column = next(
            (
                candidate
                for candidate, spine_type in enumerate(self.spine_types)
                if spine_type == "**kern"
                and self.header.staff_line is not None
                and self.fields(self.header.staff_line)[candidate] == staff
            ),
            None,
        )

        instrument = "brak nazwy"
        if kern_column is not None:
            if self.header.instrument_abbr_line is not None:
                abbreviation = self.fields(self.header.instrument_abbr_line)[kern_column]
                if abbreviation != "*":
                    instrument = abbreviation.removeprefix("*I'")
            if instrument == "brak nazwy" and self.header.instrument_name_line is not None:
                name = self.fields(self.header.instrument_name_line)[kern_column]
                if name != "*":
                    instrument = name.removeprefix('*I"')

        return f"staff {staff_number} ({instrument})"

    def mark_text_italics(self) -> tuple[bool, list[str]]:
        text_columns = [
            column
            for column, spine_type in enumerate(self.spine_types)
            if spine_type in {"**text", "**mod-text"}
        ]
        spine_manipulators = {"*^", "*v", "*x", "*+", "*-"}
        updates: dict[int, list[str]] = {}
        insertions: dict[int, list[str]] = {}
        errors: list[str] = []

        for column in text_columns:
            split_found = False
            for line_number in range(self.header.exclusive_line + 1, len(self.lines)):
                line = self.lines[line_number]
                if not line.startswith("*") or line.startswith("**"):
                    continue

                fields = line.split("\t")
                if len(fields) != self.spine_count:
                    continue

                token = fields[column]
                if token in {"*^", "*v", "*x", "*+"}:
                    errors.append(
                        "Błędne rozdwojenie spine’u "
                        f"{self.spine_types[column]} — "
                        f"{self._text_spine_label(column)}, "
                        f"linia {line_number + 1}: {token}"
                    )
                    split_found = True

            if split_found:
                continue
            syllable_lines: list[int] = []
            tokens: list[str] = []

            for line_number in range(self.header.exclusive_line + 1, len(self.lines)):
                line = self.lines[line_number]
                if line.startswith(("!", "*", "=")):
                    continue

                fields = line.split("\t")
                if len(fields) != self.spine_count:
                    continue

                token = fields[column]
                if token and token != ".":
                    syllable_lines.append(line_number)
                    tokens.append(token)

            starts = [token.startswith(("/", "-/")) for token in tokens]
            ends = [token.endswith(("/", "/-")) for token in tokens]
            consumed_starts: set[int] = set()
            ranges: list[tuple[int, int]] = []
            active_start: int | None = None

            for position, line_number in enumerate(syllable_lines):
                if starts[position] and position not in consumed_starts:
                    if active_start is not None:
                        errors.append(
                            "Brak zamknięcia kursywy — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {active_start + 1}: "
                            f"{self.fields(active_start)[column]}"
                        )

                    active_start = line_number

                if ends[position]:
                    if active_start is None:
                        errors.append(
                            "Brak otwarcia kursywy — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {line_number + 1}: "
                            f"{self.fields(line_number)[column]}"
                        )
                        continue

                    next_position = position + 1
                    if next_position < len(syllable_lines) and starts[next_position]:
                        consumed_starts.add(next_position)
                    else:
                        ranges.append((active_start, line_number))
                        active_start = None

            if active_start is not None:
                errors.append(
                    "Brak zamknięcia kursywy — "
                    f"{self._text_spine_label(column)}, "
                    f"linia {active_start + 1}: "
                    f"{self.fields(active_start)[column]}"
                )
            valid_marker_lines = {
                line_number
                for start_line, end_line in ranges
                for line_number in syllable_lines
                if start_line <= line_number <= end_line
            }

            for position, line_number in enumerate(syllable_lines):
                if line_number not in valid_marker_lines:
                    continue
                if not starts[position] and not ends[position]:
                    continue

                fields = updates.setdefault(line_number, self.fields(line_number).copy())
                token = fields[column]

                if starts[position]:
                    if token.startswith("-/"):
                        token = "-" + token[2:]
                    else:
                        token = token[1:]

                if ends[position]:
                    if token.endswith("/-"):
                        token = token[:-2] + "-"
                    elif token.endswith("/"):
                        token = token[:-1]

                fields[column] = token
            for start_line, end_line in ranges:
                previous_syllables = [
                    line_number for line_number in syllable_lines if line_number < start_line
                ]
                previous_line = previous_syllables[-1] if previous_syllables else None

                opening_line = None
                if previous_line is not None:
                    opening_line = next(
                        (
                            line_number
                            for line_number in range(start_line - 1, previous_line, -1)
                            if self.lines[line_number].startswith("*")
                            and len(self.fields(line_number)) == self.spine_count
                            and not any(
                                token in spine_manipulators for token in self.fields(line_number)
                            )
                            and self.fields(line_number)[column] == "*"
                        ),
                        None,
                    )
                if opening_line is None:
                    insertion_line = start_line
                    while (
                        insertion_line > 0
                        and self.lines[insertion_line - 1].startswith("!")
                        and not self.lines[insertion_line - 1].startswith("!!")
                    ):
                        insertion_line -= 1
                    opening_fields = insertions.setdefault(insertion_line, ["*"] * self.spine_count)
                else:
                    opening_fields = updates.setdefault(
                        opening_line, self.fields(opening_line).copy()
                    )
                opening_fields[column] = "*ij"

                next_syllable = next(
                    (line_number for line_number in syllable_lines if line_number > end_line),
                    len(self.lines),
                )
                closing_line = next(
                    (
                        line_number
                        for line_number in range(end_line + 1, next_syllable)
                        if self.lines[line_number].startswith("*")
                        and len(self.fields(line_number)) == self.spine_count
                        and not any(
                            token in spine_manipulators for token in self.fields(line_number)
                        )
                        and self.fields(line_number)[column] == "*"
                    ),
                    None,
                )
                if closing_line is None:
                    closing_fields = insertions.setdefault(end_line + 1, ["*"] * self.spine_count)
                else:
                    closing_fields = updates.setdefault(
                        closing_line, self.fields(closing_line).copy()
                    )
                closing_fields[column] = "*Xij"

        if not updates and not insertions:
            return False, errors

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        for line_number, fields in sorted(insertions.items(), reverse=True):
            self.lines.insert(line_number, "\t".join(fields))

        self.header = self._find_header()
        return True, errors

    def correct_custos(self) -> bool:
        marker_pattern = re.compile(r"(?::|=|&colon;)custos(?:[ \t]+|:)([^ \t:]+)")
        marker_name_pattern = re.compile(r"(?::|=|&colon;)custos(?=$|[ \t:])")
        kern_columns = [
            column for column, spine_type in enumerate(self.spine_types) if spine_type == "**kern"
        ]
        updates: dict[int, list[str]] = {}
        insertions: dict[int, list[str]] = {}
        errors: list[str] = []
        markers: dict[int, list[tuple[int, str]]] = {}

        for column in kern_columns:
            column_markers: list[tuple[int, str]] = []

            for line_number in range(self.header.exclusive_line + 1, len(self.lines)):
                line = self.lines[line_number]
                if not line.startswith("!") or line.startswith("!!"):
                    continue

                fields = line.split("\t")
                if len(fields) != self.spine_count:
                    continue

                token = fields[column]
                if any(word in token.casefold() for word in ("łamanie", "lamanie")):
                    continue

                match = marker_pattern.search(token)
                if match is not None:
                    after_pitch = token[match.end() :]
                    if after_pitch.strip() and not after_pitch.startswith(":"):
                        continue

                    column_markers.append((line_number, match.group(1)))

                elif marker_name_pattern.search(token):
                    errors.append(
                        "Brak dźwięku w oznaczeniu custos — "
                        f"{self._text_spine_label(column)}, "
                        f"linia {line_number + 1}: {token}"
                    )

            markers[column] = column_markers

        for column, column_markers in markers.items():
            marker_lines = {line_number for line_number, _pitch in column_markers}

            for marker_line, pitch in column_markers:
                annotated_note: int | None = None

                for line_number in range(marker_line + 1, len(self.lines)):
                    if line_number in marker_lines:
                        errors.append(
                            "Drugi custos przed nutą — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {line_number + 1}: "
                            f"{self.fields(line_number)[column]}"
                        )
                        break

                    fields = self.fields(line_number)
                    if len(fields) != self.spine_count:
                        continue

                    token = fields[column]
                    if token in {"*^", "*v", "*x", "*+"}:
                        errors.append(
                            "Błędne rozdwojenie spine’u **kern — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {line_number + 1}: {token}"
                        )
                        break
                    if token == "*-":
                        errors.append(
                            "Brak nuty opisanej przez custos — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {marker_line + 1}: "
                            f"{self.fields(marker_line)[column]}"
                        )
                        break
                    if token.startswith(("!", "*", "=")) or token in {"", "."}:
                        continue

                    annotated_note = line_number
                    break

                if annotated_note is None:
                    continue

                boundary_line: int | None = None
                empty_interpretation: int | None = None

                for line_number in range(annotated_note + 1, len(self.lines)):
                    line = self.lines[line_number]

                    if line.startswith("!!"):
                        if boundary_line is None:
                            boundary_line = line_number
                        continue

                    fields = self.fields(line_number)
                    if len(fields) != self.spine_count:
                        continue

                    token = fields[column]

                    if line_number in marker_lines:
                        errors.append(
                            "Drugi custos przed następną nutą — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {line_number + 1}: {token}"
                        )
                        break

                    if token in {"*^", "*v", "*x", "*+"}:
                        errors.append(
                            "Błędne rozdwojenie spine’u **kern — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {line_number + 1}: {token}"
                        )
                        break

                    if token == "*-":
                        errors.append(
                            "Brak następnej nuty po custosie — "
                            f"{self._text_spine_label(column)}, "
                            f"linia {marker_line + 1}: "
                            f"{self.fields(marker_line)[column]}"
                        )
                        break

                    if token.startswith("!"):
                        if boundary_line is None:
                            boundary_line = line_number
                        continue

                    if token.startswith("*"):
                        if token == "*" and boundary_line is None:
                            empty_interpretation = line_number
                        continue

                    if token.startswith("="):
                        insertion_line = boundary_line if boundary_line is not None else line_number
                        break

                    if token in {"", "."}:
                        continue

                    insertion_line = boundary_line if boundary_line is not None else line_number
                    break
                else:
                    errors.append(
                        "Brak następnej nuty po custosie — "
                        f"{self._text_spine_label(column)}, "
                        f"linia {marker_line + 1}: "
                        f"{self.fields(marker_line)[column]}"
                    )
                    continue

                if errors:
                    continue

                source_fields = updates.setdefault(marker_line, self.fields(marker_line).copy())
                source_fields[column] = "!"

                if empty_interpretation is not None and empty_interpretation < insertion_line:
                    custos_fields = updates.setdefault(
                        empty_interpretation,
                        self.fields(empty_interpretation).copy(),
                    )
                else:
                    custos_fields = insertions.setdefault(insertion_line, ["*"] * self.spine_count)

                custos_fields[column] = f"*custos:{pitch}"

        if errors:
            raise HumdrumError("\n".join(dict.fromkeys(errors)))

        if not updates and not insertions:
            return False

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        for line_number, fields in sorted(insertions.items(), reverse=True):
            self.lines.insert(line_number, "\t".join(fields))

        self.header = self._find_header()
        return True

    @staticmethod
    def _apply_yy_suffix(
        token: str,
        *,
        duplicate_existing: bool,
    ) -> str:
        match = re.search(r"y+$", token)
        if match is None:
            return f"{token}yy"

        count = len(match.group())
        if count > 4:
            return f"{token[:-count]}yyyy"
        if count == 2 and duplicate_existing:
            return f"{token[:-count]}yyyy"

        return token

    @classmethod
    def _hide_kern_subtoken(
        cls,
        subtoken: str,
        *,
        duplicate_existing: bool,
    ) -> str:
        if not subtoken or subtoken == ".":
            return subtoken

        def hide_opening(match: re.Match[str]) -> str:
            marker = match.group(1)
            count = len(match.group(2))

            if count == 0:
                new_count = 2
            elif count > 4 or count == 2 and duplicate_existing:
                new_count = 4
            else:
                new_count = count

            return f"{marker}{'y' * new_count}"

        hidden = re.sub(r"([([])(y*)", hide_opening, subtoken)
        return cls._apply_yy_suffix(
            hidden,
            duplicate_existing=duplicate_existing,
        )

    @classmethod
    def _hide_kern_token(
        cls,
        token: str,
        *,
        duplicate_existing: bool,
    ) -> str:
        return " ".join(
            cls._hide_kern_subtoken(
                subtoken,
                duplicate_existing=duplicate_existing,
            )
            for subtoken in token.split(" ")
        )

    def replace_in_measure_range(
        self,
        *,
        start_measure: int | None,
        end_measure: int | None,
        spine_columns: set[int],
        search: str,
        replacement: str,
        preserve_yyyy: bool = True,
    ) -> int:
        from spineworks.spine_validation import RecordKind, trace_spines

        if start_measure is not None and end_measure is not None and start_measure > end_measure:
            raise HumdrumError("Pierwszy takt zakresu nie może być późniejszy niż ostatni.")
        if not search:
            raise HumdrumError("Wpisz ciąg znaków do znalezienia.")
        if any(character in search + replacement for character in "\t\r\n"):
            raise HumdrumError("Tekst zamiany nie może zawierać tabulatorów ani nowych linii.")

        selected = {column for column in spine_columns if 0 <= column < self.spine_count}
        if not selected:
            raise HumdrumError("Nie wybrano żadnego spine’u.")

        trace = trace_spines(self)
        if trace.issue is not None:
            raise HumdrumError(f"Linia {trace.issue.line_number}: {trace.issue.message}")

        current_measure: int | None = None
        updates: dict[int, list[str]] = {}
        changed_count = 0

        for row in trace.records:
            record = row.record

            if record.kind is RecordKind.BARLINE:
                numbered_barline = next(
                    (match for token in record.fields if (match := re.match(r"^=+(\d+)", token))),
                    None,
                )
                if numbered_barline is not None:
                    current_measure = int(numbered_barline.group(1))
                continue

            if record.kind is not RecordKind.DATA:
                continue
            if start_measure is not None or end_measure is not None:
                if current_measure is None:
                    continue
                if start_measure is not None and current_measure < start_measure:
                    continue
                if end_measure is not None and current_measure > end_measure:
                    continue

            fields = list(record.fields)
            line_changed = False

            for column, branch in enumerate(row.branches):
                if branch.identity.root_column not in selected:
                    continue

                token = fields[column]
                if token == ".":
                    continue

                if search == "yy" and preserve_yyyy:
                    changed_token, count = re.subn(
                        r"(?<!y)yy(?!y)",
                        lambda match: replacement,
                        token,
                    )
                else:
                    count = token.count(search)
                    changed_token = token.replace(search, replacement)

                if changed_token == token:
                    continue
                if not changed_token:
                    raise HumdrumError(
                        f"Linia {record.line_number}, kolumna {column + 1}: "
                        "zamiana utworzyłaby puste pole danych."
                    )

                fields[column] = changed_token
                changed_count += count
                line_changed = True

            if line_changed:
                updates[record.line_number - 1] = fields

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        return changed_count

    def hide_measure_range(
        self,
        *,
        start_measure: int,
        end_measure: int,
        kern_columns: set[int],
        duplicate_existing: bool = False,
        reveal: bool = False,
        double_hidden: str = "preserve",
    ) -> bool:
        if start_measure > end_measure:
            raise HumdrumError("Pierwszy takt zakresu nie może być późniejszy niż ostatni.")
        if double_hidden not in {"preserve", "reduce", "remove"}:
            raise HumdrumError("Nieprawidłowy sposób obsługi yyyy.")

        initial_types = self.spine_types.copy()
        selected_kerns = {
            column
            for column in kern_columns
            if 0 <= column < len(initial_types) and initial_types[column] == "**kern"
        }
        if not selected_kerns:
            raise HumdrumError("Nie wybrano żadnego spine’u **kern.")

        if self.header.staff_line is not None:
            initial_staffs = self.fields(self.header.staff_line)
        else:
            initial_staffs = ["*"] * len(initial_types)

        if self.header.part_line is not None:
            initial_parts = self.fields(self.header.part_line)
        else:
            initial_parts = ["*"] * len(initial_types)

        active_spines: list[tuple[str, bool]] = []
        nearest_kern: int | None = None

        for column, spine_type in enumerate(initial_types):
            hidden = False

            if spine_type == "**kern":
                nearest_kern = column
                hidden = column in selected_kerns

            elif spine_type == "**dynam":
                staff = initial_staffs[column]
                part = initial_parts[column]

                if staff.startswith("*staff"):
                    related_kerns = {
                        kern_column
                        for kern_column, kern_type in enumerate(initial_types)
                        if kern_type == "**kern" and initial_staffs[kern_column] == staff
                    }
                elif part.startswith("*part"):
                    related_kerns = {
                        kern_column
                        for kern_column, kern_type in enumerate(initial_types)
                        if kern_type == "**kern" and initial_parts[kern_column] == part
                    }
                else:
                    related_kerns = {nearest_kern} if nearest_kern is not None else set()

                hidden = bool(related_kerns) and related_kerns <= selected_kerns

            active_spines.append((spine_type, hidden))

        def reveal_token(token: str) -> str:
            def replace_hidden(match: re.Match[str]) -> str:
                marker = match.group()
                if marker == "yy":
                    return ""
                if marker == "yyyy":
                    if double_hidden == "reduce":
                        return "yy"
                    if double_hidden == "remove":
                        return ""
                return marker

            return re.sub(r"y{2,}", replace_hidden, token)

        current_measure: int | None = None
        updates: dict[int, list[str]] = {}

        for line_number in range(
            self.header.exclusive_line + 1,
            len(self.lines),
        ):
            line = self.lines[line_number]

            if line.startswith("!!") or not line:
                continue

            fields = line.split("\t")
            if len(fields) != len(active_spines):
                raise HumdrumError(
                    f"Nieprawidłowa liczba spine’ów — linia {line_number + 1}: {line}"
                )

            if line.startswith("="):
                numbered_barline = next(
                    (match for token in fields if (match := re.match(r"^=+(\d+)", token))),
                    None,
                )
                if numbered_barline is not None:
                    current_measure = int(numbered_barline.group(1))
                continue

            if line.startswith("*"):
                if current_measure is not None and start_measure <= current_measure <= end_measure:
                    changed_fields = fields.copy()

                    for column, (spine_type, selected) in enumerate(active_spines):
                        if spine_type != "**kern" or not selected:
                            continue

                        token = fields[column]
                        if re.fullmatch(r"\*rep(?:yy)*", token) is None:
                            continue

                        if reveal:
                            changed_token = reveal_token(token)
                        else:
                            changed_token = self._apply_yy_suffix(
                                token,
                                duplicate_existing=duplicate_existing,
                            )

                        changed_fields[column] = changed_token

                    if changed_fields != fields:
                        updates[line_number] = changed_fields

                if any(token in {"*x", "*+"} for token in fields):
                    bad_token = next(token for token in fields if token in {"*x", "*+"})
                    raise HumdrumError(
                        f"Nieobsługiwany manipulator spine’u — linia {line_number + 1}: {bad_token}"
                    )

                next_spines: list[tuple[str, bool]] = []
                column = 0

                while column < len(fields):
                    token = fields[column]
                    spine_type, hidden = active_spines[column]

                    if token == "*^":
                        next_spines.append((spine_type, hidden))
                        next_spines.append((spine_type, hidden))
                        column += 1
                        continue

                    if token == "*v":
                        merge_end = column
                        while merge_end < len(fields) and fields[merge_end] == "*v":
                            merge_end += 1

                        if merge_end - column < 2:
                            raise HumdrumError(
                                f"Nieprawidłowe scalenie spine’ów — linia {line_number + 1}: {line}"
                            )

                        merged_spines = active_spines[column:merge_end]
                        merged_type = merged_spines[0][0]
                        if any(
                            candidate_type != merged_type
                            for candidate_type, _hidden in merged_spines
                        ):
                            raise HumdrumError(
                                f"Scalenie spine’ów różnych typów — linia {line_number + 1}: {line}"
                            )

                        next_spines.append(
                            (
                                merged_type,
                                any(
                                    merged_hidden
                                    for _candidate_type, merged_hidden in merged_spines
                                ),
                            )
                        )
                        column = merge_end
                        continue

                    if token == "*-":
                        column += 1
                        continue

                    next_spines.append((spine_type, hidden))
                    column += 1

                active_spines = next_spines
                continue

            if line.startswith("!"):
                continue

            if (
                current_measure is None
                or current_measure < start_measure
                or current_measure > end_measure
            ):
                continue

            changed_fields = fields.copy()
            line_changed = False

            for column, (spine_type, hidden) in enumerate(active_spines):
                if not hidden:
                    continue

                token = fields[column]
                if not token or token == ".":
                    continue

                if reveal and spine_type in {"**kern", "**dynam"}:
                    changed_token = reveal_token(token)

                elif spine_type == "**kern":
                    changed_token = self._hide_kern_token(
                        token,
                        duplicate_existing=duplicate_existing,
                    )

                elif spine_type == "**dynam":
                    changed_token = self._apply_yy_suffix(
                        token,
                        duplicate_existing=duplicate_existing,
                    )
                else:
                    continue

                if changed_token != token:
                    changed_fields[column] = changed_token
                    line_changed = True

            if line_changed:
                updates[line_number] = changed_fields

        if not updates:
            return False

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        self.header = self._find_header()
        return True

    def right_align_dynamics(
        self,
        *,
        start_measure: int | None,
        end_measure: int | None,
        kern_columns: set[int],
    ) -> int:
        if start_measure is not None and end_measure is not None and start_measure > end_measure:
            raise HumdrumError("Pierwszy takt zakresu nie może być późniejszy niż ostatni.")

        initial_types = self.spine_types.copy()
        selected_kerns = {
            column
            for column in kern_columns
            if 0 <= column < len(initial_types) and initial_types[column] == "**kern"
        }
        if not selected_kerns:
            raise HumdrumError("Nie wybrano żadnego spine’u **kern.")

        if self.header.staff_line is not None:
            initial_staffs = self.fields(self.header.staff_line)
        else:
            initial_staffs = [""] * len(initial_types)

        active_spines: list[tuple[str, bool]] = []
        nearest_kern: int | None = None

        for column, spine_type in enumerate(initial_types):
            if spine_type == "**kern":
                nearest_kern = column
                active_spines.append((spine_type, False))
                continue

            selected_dynamic = False
            if spine_type == "**dynam":
                staff = initial_staffs[column] if column < len(initial_staffs) else ""
                related_kerns = {
                    kern_column
                    for kern_column, kern_type in enumerate(initial_types)
                    if kern_type == "**kern"
                    and staff.startswith("*staff")
                    and kern_column < len(initial_staffs)
                    and initial_staffs[kern_column] == staff
                }

                if related_kerns:
                    selected_dynamic = bool(related_kerns & selected_kerns)
                elif nearest_kern is not None:
                    selected_dynamic = nearest_kern in selected_kerns

            active_spines.append((spine_type, selected_dynamic))

        current_measure = 0
        local_comment_lines: list[int] = []
        updates: dict[int, list[str]] = {}
        insertions: dict[int, list[str]] = {}
        changed_count = 0

        for line_number in range(
            self.header.exclusive_line + 1,
            len(self.lines),
        ):
            line = self.lines[line_number]

            if line.startswith("!!") or not line:
                local_comment_lines.clear()
                continue

            fields = line.split("\t")
            if len(fields) != len(active_spines):
                raise HumdrumError(
                    f"Nieprawidłowa liczba spine’ów — linia {line_number + 1}: {line}"
                )

            if line.startswith("="):
                local_comment_lines.clear()
                numbered_barline = next(
                    (match for token in fields if (match := re.match(r"^=+(\d+)", token))),
                    None,
                )
                if numbered_barline is not None:
                    current_measure = int(numbered_barline.group(1))
                continue

            if line.startswith("*"):
                local_comment_lines.clear()

                if any(token in {"*x", "*+"} for token in fields):
                    bad_token = next(token for token in fields if token in {"*x", "*+"})
                    raise HumdrumError(
                        f"Nieobsługiwany manipulator spine’u — linia {line_number + 1}: {bad_token}"
                    )

                next_spines: list[tuple[str, bool]] = []
                column = 0

                while column < len(fields):
                    token = fields[column]
                    spine_type, selected_dynamic = active_spines[column]

                    if token == "*^":
                        next_spines.append((spine_type, selected_dynamic))
                        next_spines.append((spine_type, selected_dynamic))
                        column += 1
                        continue

                    if token == "*v":
                        merge_end = column
                        while merge_end < len(fields) and fields[merge_end] == "*v":
                            merge_end += 1

                        if merge_end - column < 2:
                            raise HumdrumError(
                                f"Nieprawidłowe scalenie spine’ów — linia {line_number + 1}: {line}"
                            )

                        merged_spines = active_spines[column:merge_end]
                        merged_type = merged_spines[0][0]
                        if any(
                            candidate_type != merged_type
                            for candidate_type, _selected in merged_spines
                        ):
                            raise HumdrumError(
                                f"Scalenie spine’ów różnych typów — linia {line_number + 1}: {line}"
                            )

                        next_spines.append(
                            (
                                merged_type,
                                any(selected for _candidate_type, selected in merged_spines),
                            )
                        )
                        column = merge_end
                        continue

                    if token == "*-":
                        column += 1
                        continue

                    next_spines.append((spine_type, selected_dynamic))
                    column += 1

                active_spines = next_spines
                continue

            if line.startswith("!"):
                local_comment_lines.append(line_number)
                continue

            in_measure_range = (start_measure is None or current_measure >= start_measure) and (
                end_measure is None or current_measure <= end_measure
            )

            if not in_measure_range:
                local_comment_lines.clear()
                continue

            target_columns = [
                column
                for column, (spine_type, selected_dynamic) in enumerate(active_spines)
                if (
                    spine_type == "**dynam"
                    and selected_dynamic
                    and any(marker in fields[column].lower() for marker in ("p", "f", "s"))
                )
            ]

            insertion_fields: list[str] | None = None

            for column in target_columns:
                existing_layout_found = False

                for comment_line in reversed(local_comment_lines):
                    comment_fields = updates.setdefault(
                        comment_line,
                        self.fields(comment_line).copy(),
                    )
                    comment = comment_fields[column]

                    if not (comment == "!LO:DY" or comment.startswith("!LO:DY:")):
                        continue

                    existing_layout_found = True
                    parameters = comment.split(":")[2:]
                    if "rj" not in parameters:
                        comment_fields[column] = f"{comment}:rj"
                        changed_count += 1
                    break

                if existing_layout_found:
                    continue

                empty_comment_line = next(
                    (
                        comment_line
                        for comment_line in reversed(local_comment_lines)
                        if updates.setdefault(
                            comment_line,
                            self.fields(comment_line).copy(),
                        )[column]
                        == "!"
                    ),
                    None,
                )

                if empty_comment_line is not None:
                    updates[empty_comment_line][column] = "!LO:DY:rj"
                    changed_count += 1
                    continue

                if insertion_fields is None:
                    insertion_fields = ["!"] * len(active_spines)
                    insertions[line_number] = insertion_fields

                insertion_fields[column] = "!LO:DY:rj"
                changed_count += 1

            local_comment_lines.clear()

        if changed_count == 0:
            return 0

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        for line_number, fields in sorted(
            insertions.items(),
            reverse=True,
        ):
            self.lines.insert(line_number, "\t".join(fields))

        self.header = self._find_header()
        return changed_count

    def compact_local_comment_records(self) -> bool:
        return self._compact_record_blocks(record_kind="comments")

    def compact_interpretation_records(self) -> bool:
        changed = self._compact_record_blocks(record_kind="interpretations")
        if changed:
            self.header = self._find_header()
        return changed

    def _compact_record_blocks(self, *, record_kind: str) -> bool:
        spine_manipulators = {"*^", "*v", "*x", "*+", "*-"}
        changed = False
        music_started = False
        block: list[int] = []

        def is_target_record(line: str) -> bool:
            if record_kind == "comments":
                return line.startswith("!") and not line.startswith("!!")

            if record_kind == "interpretations":
                return (
                    line.startswith("*")
                    and not line.startswith("**")
                    and not any(token in spine_manipulators for token in line.split("\t"))
                )

            raise HumdrumError(f"Nieznany rodzaj rekordów: {record_kind}")

        def compact_block() -> None:
            nonlocal changed

            if len(block) < 2:
                block.clear()
                return

            rows = [self.lines[line_number].split("\t") for line_number in block]
            width = len(rows[0])

            if any(len(fields) != width for fields in rows):
                first_line = block[0] + 1
                last_line = block[-1] + 1
                raise HumdrumError(
                    "Niejednakowa liczba pól w porządkowanym bloku, "
                    f"linie {first_line}–{last_line}."
                )

            if record_kind == "comments":
                following_fields: list[str] | None = None
                following_line_number = block[-1] + 1

                if following_line_number < len(self.lines):
                    following_line = self.lines[following_line_number]
                    candidate_fields = following_line.split("\t")

                    if (
                        not following_line.startswith(("!", "*", "="))
                        and len(candidate_fields) == width
                    ):
                        following_fields = candidate_fields

                compacted_rows = self._compact_comment_rows(
                    rows,
                    following_fields=following_fields,
                )
            else:
                compacted_rows = self._compact_interpretation_rows(rows)

            for line_number, fields in zip(block, compacted_rows, strict=True):
                compacted_line = "\t".join(fields)
                if compacted_line != self.lines[line_number]:
                    self.lines[line_number] = compacted_line
                    changed = True

            block.clear()

        for line_number, line in enumerate(self.lines):
            if not music_started:
                if line.startswith("="):
                    music_started = True
                continue

            if is_target_record(line):
                block.append(line_number)
            else:
                compact_block()

        compact_block()
        return changed

    def _compact_comment_rows(
        self,
        rows: list[list[str]],
        *,
        following_fields: list[str] | None,
    ) -> list[list[str]]:
        height = len(rows)
        width = len(rows[0])
        following_fields = following_fields or [""] * width

        values_by_column = [
            [fields[column] for fields in rows if fields[column] != "!"] for column in range(width)
        ]
        ordered_columns = {
            column
            for column, values in enumerate(values_by_column)
            if any(value.startswith("!LO:MO") for value in values)
        }

        key_order: dict[tuple[str, ...], int] = {}
        for fields in rows:
            for field in fields:
                if field == "!":
                    continue

                key = self._local_comment_group_key(field)
                if key not in key_order:
                    key_order[key] = len(key_order)

        compacted_rows = [["!"] * width for _row in range(height)]
        flexible_values: list[list[str]] = [[] for _column in range(width)]
        flexible_ranges: list[tuple[int, int] | None] = [None] * width

        for column, values in enumerate(values_by_column):
            if not values:
                continue

            start_row = height - len(values)

            if column in ordered_columns:
                for row, value in enumerate(values, start=start_row):
                    compacted_rows[row][column] = value
                continue

            following_token = following_fields[column] if column < len(following_fields) else ""
            anchored = [
                value
                for value in values
                if self._comment_attaches_to_dynamic(
                    value,
                    following_token,
                )
            ]
            flexible = [
                value
                for value in values
                if not self._comment_attaches_to_dynamic(
                    value,
                    following_token,
                )
            ]

            flexible_values[column] = flexible
            anchor_start = height - len(anchored)
            flexible_ranges[column] = (start_row, anchor_start)

            for row, value in enumerate(anchored, start=anchor_start):
                compacted_rows[row][column] = value

        for row in range(height):
            active_columns = {
                column
                for column, row_range in enumerate(flexible_ranges)
                if (row_range is not None and row_range[0] <= row < row_range[1])
            }

            fixed_key_counts: dict[tuple[str, ...], int] = {}
            for field in compacted_rows[row]:
                if field == "!":
                    continue

                key = self._local_comment_group_key(field)
                fixed_key_counts[key] = fixed_key_counts.get(key, 0) + 1

            while active_columns:
                candidate_counts: dict[tuple[str, ...], int] = {}

                for column in active_columns:
                    column_keys = {
                        self._local_comment_group_key(value) for value in flexible_values[column]
                    }
                    for key in column_keys:
                        candidate_counts[key] = candidate_counts.get(key, 0) + 1

                best_key = max(
                    candidate_counts,
                    key=lambda key: (
                        fixed_key_counts.get(key, 0),
                        candidate_counts[key],
                        -key_order[key],
                    ),
                )

                for column in list(active_columns):
                    matching_index = next(
                        (
                            index
                            for index, value in enumerate(flexible_values[column])
                            if self._local_comment_group_key(value) == best_key
                        ),
                        None,
                    )
                    if matching_index is None:
                        continue

                    value = flexible_values[column].pop(matching_index)
                    compacted_rows[row][column] = value
                    active_columns.remove(column)

        return compacted_rows

    def _comment_attaches_to_dynamic(
        self,
        comment: str,
        following_token: str,
    ) -> bool:
        if not following_token or following_token == ".":
            return False

        parameters = comment.split(":")
        namespace = ":".join(parameters[:2])

        if namespace == "!LO:HP":
            return "<" in following_token or ">" in following_token

        if namespace == "!LO:DY":
            token = following_token.lower()
            return any(marker in token for marker in ("p", "f", "s"))

        return False

    def _compact_interpretation_rows(
        self,
        rows: list[list[str]],
    ) -> list[list[str]]:
        width = len(rows[0])
        sequences = [
            [fields[column] for fields in rows if fields[column] != "*"] for column in range(width)
        ]

        for sequence in sequences:
            part_index = next(
                (index for index, token in enumerate(sequence) if token.startswith("*part")),
                None,
            )
            staff_index = next(
                (index for index, token in enumerate(sequence) if token.startswith("*staff")),
                None,
            )

            if part_index is None or staff_index is None or staff_index == part_index + 1:
                continue

            part_token = sequence.pop(part_index)
            staff_index = next(
                index for index, token in enumerate(sequence) if token.startswith("*staff")
            )
            sequence.insert(staff_index, part_token)

        return self._pack_sequences_down(
            sequences,
            height=len(rows),
            null_token="*",
        )

    def _pack_columns_down(
        self,
        rows: list[list[str]],
        *,
        null_token: str,
    ) -> list[list[str]]:
        width = len(rows[0])
        sequences = [
            [fields[column] for fields in rows if fields[column] != null_token]
            for column in range(width)
        ]
        return self._pack_sequences_down(
            sequences,
            height=len(rows),
            null_token=null_token,
        )

    def _pack_sequences_down(
        self,
        sequences: list[list[str]],
        *,
        height: int,
        null_token: str,
    ) -> list[list[str]]:
        width = len(sequences)
        compacted_rows = [[null_token] * width for _row in range(height)]

        for column, values in enumerate(sequences):
            start_row = height - len(values)
            for row_offset, value in enumerate(values, start=start_row):
                compacted_rows[row_offset][column] = value

        return compacted_rows

    def _local_comment_group_key(self, comment: str) -> tuple[str, ...]:
        if not comment.startswith("!LO:"):
            return (comment,)

        parameters = comment.split(":")
        namespace = ":".join(parameters[:2])

        if namespace != "!LO:TX":
            return (namespace,)

        content_parameters = tuple(
            sorted(
                parameter
                for parameter in parameters[2:]
                if parameter.startswith(("t=", "problem="))
            )
        )
        if content_parameters:
            return (namespace, *content_parameters)

        return (namespace, comment)

    def color_notation_elements(
        self,
        *,
        start_measure: int | None,
        end_measure: int | None,
        kern_columns: set[int],
        color: str,
        elements: set[str],
    ) -> int:
        if start_measure is not None and end_measure is not None and start_measure > end_measure:
            raise HumdrumError("Pierwszy takt zakresu nie może być późniejszy niż ostatni.")

        color = color.strip()
        if not color:
            raise HumdrumError("Nie wpisano koloru.")

        unknown_elements = elements - COLORABLE_ELEMENTS
        if unknown_elements:
            raise HumdrumError(
                "Nieznane rodzaje elementów do kolorowania: " + ", ".join(sorted(unknown_elements))
            )
        if not elements:
            raise HumdrumError("Nie wybrano żadnych elementów do kolorowania.")

        initial_types = self.spine_types.copy()
        selected_kerns = {
            column
            for column in kern_columns
            if 0 <= column < len(initial_types) and initial_types[column] == "**kern"
        }
        if not selected_kerns:
            raise HumdrumError("Nie wybrano żadnego spinu **kern.")

        if self.header.staff_line is not None:
            initial_staffs = self.fields(self.header.staff_line)
        else:
            initial_staffs = [""] * len(initial_types)

        active_spines: list[tuple[str, bool]] = []
        nearest_kern: int | None = None

        for column, spine_type in enumerate(initial_types):
            if spine_type == "**kern":
                nearest_kern = column
                active_spines.append((spine_type, column in selected_kerns))
                continue

            selected_dynamic = False
            if spine_type == "**dynam":
                staff = initial_staffs[column] if column < len(initial_staffs) else ""
                related_kerns = {
                    kern_column
                    for kern_column, kern_type in enumerate(initial_types)
                    if (
                        kern_type == "**kern"
                        and staff.startswith("*staff")
                        and kern_column < len(initial_staffs)
                        and initial_staffs[kern_column] == staff
                    )
                }

                if related_kerns:
                    selected_dynamic = bool(related_kerns & selected_kerns)
                elif nearest_kern is not None:
                    selected_dynamic = nearest_kern in selected_kerns

            active_spines.append((spine_type, selected_dynamic))

        current_measure: int | None = None
        music_started = False
        local_comment_lines: list[int] = []
        updates: dict[int, list[str]] = {}
        insertions: dict[int, list[list[str]]] = {}
        changed_count = 0

        def in_measure_range() -> bool:
            if not music_started:
                return False
            if start_measure is None and end_measure is None:
                return True
            if current_measure is None:
                return False
            return (start_measure is None or current_measure >= start_measure) and (
                end_measure is None or current_measure <= end_measure
            )

        def comment_has_color(comment: str) -> bool:
            return any(parameter.startswith("color=") for parameter in comment.split(":")[2:])

        def ensure_layout(
            *,
            line_number: int,
            column: int,
            prefix: str,
        ) -> None:
            nonlocal changed_count

            marker = f"!{prefix}"

            for comment_line in reversed(local_comment_lines):
                comment_fields = updates.setdefault(
                    comment_line,
                    self.fields(comment_line).copy(),
                )
                comment = comment_fields[column]

                if not (comment == marker or comment.startswith(f"{marker}:")):
                    continue

                if not comment_has_color(comment):
                    comment_fields[column] = f"{comment}:color={color}"
                    changed_count += 1
                return

            empty_comment_line = next(
                (
                    comment_line
                    for comment_line in reversed(local_comment_lines)
                    if updates.setdefault(
                        comment_line,
                        self.fields(comment_line).copy(),
                    )[column]
                    == "!"
                ),
                None,
            )

            if empty_comment_line is not None:
                updates[empty_comment_line][column] = f"{marker}:color={color}"
                changed_count += 1
                return

            insertion_rows = insertions.setdefault(line_number, [])
            insertion_row = next(
                (fields for fields in insertion_rows if fields[column] == "!"),
                None,
            )

            if insertion_row is None:
                insertion_row = ["!"] * len(active_spines)
                insertion_rows.append(insertion_row)

            insertion_row[column] = f"{marker}:color={color}"
            changed_count += 1

        for line_number in range(
            self.header.exclusive_line + 1,
            len(self.lines),
        ):
            line = self.lines[line_number]

            if line.startswith("!!") or not line:
                local_comment_lines.clear()
                continue

            fields = line.split("\t")
            if len(fields) != len(active_spines):
                raise HumdrumError(f"Nieprawidłowa liczba spinów — linia {line_number + 1}: {line}")

            if line.startswith("="):
                local_comment_lines.clear()
                music_started = True
                numbered_barline = next(
                    (match for token in fields if (match := re.match(r"^=+(\d+)", token))),
                    None,
                )
                if numbered_barline is not None:
                    current_measure = int(numbered_barline.group(1))
                continue

            if line.startswith("!"):
                if in_measure_range() and "texts" in elements:
                    for column, (spine_type, selected) in enumerate(active_spines):
                        if spine_type != "**kern" or not selected:
                            continue

                        comment_fields = updates.setdefault(
                            line_number,
                            fields.copy(),
                        )
                        comment = comment_fields[column]

                        if not (comment == "!LO:TX" or comment.startswith("!LO:TX:")):
                            continue

                        if not comment_has_color(comment):
                            comment_fields[column] = f"{comment}:color={color}"
                            changed_count += 1

                local_comment_lines.append(line_number)
                continue

            if line.startswith("*"):
                if in_measure_range() and "clefs" in elements:
                    for column, (spine_type, selected) in enumerate(active_spines):
                        if (
                            spine_type == "**kern"
                            and selected
                            and fields[column].startswith("*clef")
                        ):
                            ensure_layout(
                                line_number=line_number,
                                column=column,
                                prefix="LO:CL",
                            )

                local_comment_lines.clear()

                if any(token in {"*x", "*+"} for token in fields):
                    bad_token = next(token for token in fields if token in {"*x", "*+"})
                    raise HumdrumError(
                        f"Nieobsługiwany manipulator spinu — linia {line_number + 1}: {bad_token}"
                    )

                next_spines: list[tuple[str, bool]] = []
                column = 0

                while column < len(fields):
                    token = fields[column]
                    spine_type, selected = active_spines[column]

                    if token == "*^":
                        next_spines.append((spine_type, selected))
                        next_spines.append((spine_type, selected))
                        column += 1
                        continue

                    if token == "*v":
                        merge_end = column
                        while merge_end < len(fields) and fields[merge_end] == "*v":
                            merge_end += 1

                        if merge_end - column < 2:
                            raise HumdrumError(
                                f"Nieprawidłowe scalenie spinów — linia {line_number + 1}: {line}"
                            )

                        merged_spines = active_spines[column:merge_end]
                        merged_type = merged_spines[0][0]
                        if any(
                            candidate_type != merged_type
                            for candidate_type, _selected in merged_spines
                        ):
                            raise HumdrumError(
                                f"Scalenie spinów różnych typów — linia {line_number + 1}: {line}"
                            )

                        next_spines.append(
                            (
                                merged_type,
                                any(
                                    merged_selected
                                    for _candidate_type, merged_selected in merged_spines
                                ),
                            )
                        )
                        column = merge_end
                        continue

                    if token == "*-":
                        column += 1
                        continue

                    next_spines.append((spine_type, selected))
                    column += 1

                active_spines = next_spines
                continue

            if not in_measure_range():
                local_comment_lines.clear()
                continue

            for column, (spine_type, selected) in enumerate(active_spines):
                if not selected:
                    continue

                token = fields[column]
                if token in {"", "."}:
                    continue

                prefixes: list[str] = []

                if spine_type == "**kern":
                    if "accidentals" in elements and any(
                        signifier in token for signifier in ("#", "n", "-")
                    ):
                        prefixes.append("LO:ACC")

                    if "articulations" in elements and any(
                        signifier in token for signifier in ARTICULATION_SIGNIFIERS
                    ):
                        prefixes.append("LO:ART")

                    if "ties" in elements and any(signifier in token for signifier in ("[", "_")):
                        prefixes.append("LO:T")

                    if "slurs" in elements and "(" in token:
                        prefixes.append("LO:S")

                elif spine_type == "**dynam":
                    if "hairpins" in elements and any(
                        signifier in token for signifier in ("<", ">")
                    ):
                        prefixes.append("LO:HP")

                    if "dynamics" in elements and any(
                        signifier in token for signifier in ("p", "f", "s")
                    ):
                        prefixes.append("LO:DY")

                for prefix in prefixes:
                    ensure_layout(
                        line_number=line_number,
                        column=column,
                        prefix=prefix,
                    )

            local_comment_lines.clear()

        if changed_count == 0:
            return 0

        for line_number, fields in updates.items():
            self.lines[line_number] = "\t".join(fields)

        for line_number, rows in sorted(
            insertions.items(),
            reverse=True,
        ):
            for fields in reversed(rows):
                self.lines.insert(line_number, "\t".join(fields))

        self.header = self._find_header()
        return changed_count

    def sort_header_rows(self) -> bool:
        """Uporządkuj oznaczenia instrumentów bez zmiany liczby linii."""
        prefixes = (
            "*part",
            "*staff",
            "*IG",
            "*IC",
            "*I",
            '*I"',
            "*I'",
        )

        def category(token: str) -> int | None:
            if token.startswith("*part"):
                return 0
            if token.startswith("*staff"):
                return 1
            if token.startswith("*IG"):
                return 2
            if token.startswith("*IC"):
                return 3
            if token.startswith('*I"'):
                return 5
            if token.startswith("*I'"):
                return 6
            if token.startswith("*I") and not token.startswith("*ITr"):
                return 4
            return None

        positions: list[int] = []
        rows: list[tuple[int, str]] = []

        for index in range(self.header.exclusive_line + 1, len(self.lines)):
            line = self.lines[index]
            if not line.startswith("*") or line.startswith("**"):
                break

            fields = line.split("\t")
            if any(token in {"*^", "*v", "*x", "*+", "*-"} for token in fields):
                break

            active = [token for token in fields if token != "*"]
            categories = {category(token) for token in active}

            if not active or categories == {None}:
                continue

            if None in categories or len(categories) != 1:
                raise HumdrumError(
                    f"Linia {index + 1}: oznaczenia nagłówka są wymieszane "
                    "z innymi interpretacjami. Nie można bezpiecznie "
                    "uporządkować całych wierszy."
                )

            rank = category(active[0])
            if rank is None:
                continue

            self._validate_width(fields, prefixes[rank])
            positions.append(index)
            rows.append((rank, line))

        ordered = sorted(rows, key=lambda row: row[0])
        if all(
            self.lines[index] == text for index, (_, text) in zip(positions, ordered, strict=True)
        ):
            return False

        for index, (_, text) in zip(positions, ordered, strict=True):
            self.lines[index] = text

        self.header = self._find_header()
        return True

    def to_text(self) -> str:
        text = "\n".join(self.lines)
        return text + ("\n" if self.trailing_newline else "")

    def _find_header(self) -> HeaderBlock:
        exclusive_line = next(
            (index for index, line in enumerate(self.lines) if line.startswith("**")), None
        )
        if exclusive_line is None:
            raise HumdrumError("Nie znaleziono rekordu interpretacji wyłącznych **…")

        width = len(self.lines[exclusive_line].split("\t"))
        if width == 0:
            raise HumdrumError("Pusty rekord interpretacji wyłącznych.")

        found: dict[str, int | None] = {
            "part": None,
            "staff": None,
            "name": None,
            "abbr": None,
            "code": None,
            "class": None,
            "group": None,
        }
        for index in range(exclusive_line + 1, len(self.lines)):
            line = self.lines[index]
            if not line.startswith("*") or line.startswith("**"):
                break
            fields = line.split("\t")
            if len(fields) != width:
                raise HumdrumError(
                    f"Wiersz {index + 1} ma {len(fields)} pól, a powinien mieć {width}."
                )
            if found["part"] is None and any(value.startswith("*part") for value in fields):
                found["part"] = index
            elif found["staff"] is None and any(value.startswith("*staff") for value in fields):
                found["staff"] = index
            elif found["name"] is None and any(value.startswith('*I"') for value in fields):
                found["name"] = index
            elif found["abbr"] is None and any(value.startswith("*I'") for value in fields):
                found["abbr"] = index
            elif found["code"] is None and any(
                value.startswith("*I")
                and not value.startswith(('*I"', "*I'", "*IC", "*IG", "*ITr"))
                for value in fields
            ):
                found["code"] = index
            elif found["class"] is None:
                active = [value for value in fields if value != "*"]
                if active and all(value.startswith("*IC") for value in active):
                    found["class"] = index
            if found["group"] is None:
                active = [value for value in fields if value != "*"]
                if active and all(value.startswith("*IG") for value in active):
                    found["group"] = index

        return HeaderBlock(
            exclusive_line=exclusive_line,
            part_line=found["part"],
            staff_line=found["staff"],
            instrument_name_line=found["name"],
            instrument_abbr_line=found["abbr"],
            instrument_code_line=found["code"],
            instrument_class_line=found["class"],
            instrument_group_line=found["group"],
        )

    def _validate_width(self, fields: list[str], label: str) -> None:
        if len(fields) != self.spine_count:
            raise HumdrumError(f"Wiersz {label} ma {len(fields)} pól zamiast {self.spine_count}.")
