"""The plant's list of tags with descriptions and units."""

from pathlib import Path

from .columns import find_column, find_required, require_names
from .read import read_table
from .types import ImportProblem, ImportReport, TagListImport, TagListRow

TAG = {"tag", "tagname", "tagid", "name", "point", "pointname"}
DESCRIPTION = {"description", "descriptor", "beschreibung"}
UNIT = {"unit", "units", "engunits", "engineeringunits", "uom", "einheit"}


def parse_tag_list(path: Path) -> TagListImport:
    table = read_table(path)
    tag = find_required(table, {"tag": TAG}, "A tag list needs the column tag.")["tag"]
    require_names(table, tag, "tag")
    repeated = table[tag][table[tag].duplicated()]
    if len(repeated):
        raise ImportProblem(f"The tag {repeated.iloc[0]} appears more than once. Keep one row for each tag.")
    description, unit = find_column(table, DESCRIPTION), find_column(table, UNIT)
    rows = [
        TagListRow(
            name, table.at[row, description] if description else "", table.at[row, unit] if unit else ""
        )
        for row, name in table[tag].items()
    ]
    return TagListImport(rows, ImportReport(rows_read=len(table), tags=[row.name for row in rows]))
