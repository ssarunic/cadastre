"""Output formatters for CLI."""

import csv
import json
from collections.abc import Mapping, Sequence
from io import StringIO

from cadastral_api.exceptions import CadastralAPIError, ErrorType
from cadastral_api.i18n import _
from rich.console import Console
from rich.table import Table
from tabulate import tabulate

from cadastral_cli.output_keys import localize_keys

console = Console()


def format_table(
    data: Mapping[str, object] | Sequence[Mapping[str, object]], headers: list[str] | None = None
) -> str:
    """Format data as table using tabulate."""
    if isinstance(data, Mapping):
        # Single item - format as key-value pairs
        table_data = [[k, v] for k, v in data.items()]
        return tabulate(table_data, tablefmt="plain")

    # Multiple items
    if not data:
        return _("No results found.")

    if headers is None:
        headers = list(data[0].keys())

    table_data = [[item.get(h, "") for h in headers] for item in data]
    return tabulate(table_data, headers=headers, tablefmt="grid")


def format_json(data: object, pretty: bool = True) -> str:
    """Format data as JSON."""
    if pretty:
        return json.dumps(data, indent=2, ensure_ascii=False)
    return json.dumps(data, ensure_ascii=False)


def format_csv(data: Sequence[Mapping[str, object]]) -> str:
    """Format data as CSV."""
    if not data:
        return ""

    # Rows may differ in keys (a failed item of a list carries an error
    # message instead of data); the header is the union, in first-seen order.
    fieldnames: list[str] = []
    for row in data:
        fieldnames.extend(key for key in row if key not in fieldnames)
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(data)
    return output.getvalue()


def print_output(data: object, output_format: str = "table", file: str | None = None) -> None:
    """Print output in specified format.

    JSON keys and CSV column names follow the active language (see
    ``output_keys``); tables are built from translated labels by the caller.
    """
    if output_format == "json":
        output = format_json(localize_keys(data))
    elif output_format == "csv":
        output = format_csv([localize_keys(row) for row in _records(data)])
    else:  # table
        output = format_table(data if isinstance(data, Mapping) else _records(data))

    if file:
        with open(file, "w", encoding="utf-8") as f:
            f.write(output)
        console.print(_("✓ Output saved to: {file}").format(file=file), style="green")
    else:
        print(output)


def _records(data: object) -> list[Mapping[str, object]]:
    """``data`` as a list of records: one record, or a list of them."""
    records: list[Mapping[str, object]] = []
    for row in data if isinstance(data, list) else [data]:
        if not isinstance(row, Mapping):
            raise TypeError(f"expected a record (mapping), got {type(row).__name__}")
        records.append(row)
    return records


def print_error(message: str) -> None:
    """Print error message."""
    console.print(_("✗ Error: {message}").format(message=message), style="bold red")


def print_success(message: str) -> None:
    """Print success message."""
    console.print(f"✓ {message}", style="green")


def create_rich_table(title: str, columns: list[str]) -> Table:
    """Create a rich table with styling."""
    table = Table(title=title, show_header=True, header_style="bold magenta")
    for col in columns:
        table.add_column(col)
    return table


def command_help(text: str) -> str:
    """Prepare a translated command description for click.

    Click rewraps paragraphs to the terminal width. Indented blocks (examples,
    file formats) have to keep their layout, so click's ``\b`` no-wrap marker
    is inserted in front of every paragraph that contains an indented line.
    Keeping the marker out of the translatable text keeps the .po entries plain.
    """
    paragraphs = text.strip("\n").split("\n\n")
    prepared = []
    for paragraph in paragraphs:
        if any(line.startswith("  ") for line in paragraph.split("\n")):
            prepared.append("\b\n" + paragraph)
        else:
            prepared.append(paragraph)
    return "\n\n".join(prepared)


def error_type_label(error_type: ErrorType) -> str:
    """Human-readable, translated label for an API error type."""
    labels = {
        ErrorType.CONNECTION: _("Connection error"),
        ErrorType.TIMEOUT: _("Request timed out"),
        ErrorType.RATE_LIMIT: _("Rate limit exceeded"),
        ErrorType.INVALID_RESPONSE: _("Invalid response from server"),
        ErrorType.PARCEL_NOT_FOUND: _("Parcel not found"),
        ErrorType.MUNICIPALITY_NOT_FOUND: _("Municipality not found"),
        ErrorType.LR_UNIT_NOT_FOUND: _("Land registry unit not found"),
        ErrorType.POSSESSION_SHEET_NOT_FOUND: _("Possession sheet not found"),
        ErrorType.SERVER_ERROR: _("Server error"),
        ErrorType.ACCESS_DENIED: _("Access denied"),
        ErrorType.HTTP_ERROR: _("HTTP error"),
    }
    return labels.get(error_type, str(error_type.value))


def describe_error(error: CadastralAPIError) -> str:
    """Translated description of a ``CadastralAPIError`` including its details."""
    parts = [error_type_label(error.error_type)]
    details = ", ".join(
        f"{key}={value}" for key, value in error.details.items() if value is not None
    )
    if details:
        parts.append(f"({details})")
    if error.cause is not None:
        cause = str(error.cause) or type(error.cause).__name__
        parts.append(
            _("- caused by: {cause}").format(cause=f"{type(error.cause).__name__}: {cause}")
        )
    return " ".join(parts)


def error_type_value_label(value: str | None) -> str:
    """Translated label for an error type stored as a string (list results)."""
    if not value:
        return _("unknown")
    if value == "unexpected_error":
        return _("Unexpected error")
    try:
        return error_type_label(ErrorType(value))
    except ValueError:
        return value
