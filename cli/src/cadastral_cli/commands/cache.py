"""Cache management commands for CLI."""

import click
from cadastral_api import CadastralAPIClient
from cadastral_api.i18n import _
from rich.console import Console
from rich.table import Table

from cadastral_cli.formatters import command_help, print_error, print_success
from cadastral_cli.localized import LocalizedGroup

from .search import _resolve_municipality

console = Console()


_CACHE_GROUP_HELP = command_help(_("""Cache management commands.

Examples:
  cadastral cache list
  cadastral cache clear --municipality 334979
  cadastral cache clear --all"""))


@click.group("cache", cls=LocalizedGroup, help=_CACHE_GROUP_HELP)
def cache_group() -> None:
    """Cache management commands."""


_CACHE_LIST_HELP = command_help(_("""List cached municipalities.

Example:
  cadastral cache list"""))


@cache_group.command("list", help=_CACHE_LIST_HELP)
@click.pass_context
def cache_list(ctx: click.Context) -> None:
    """List cached municipalities."""
    try:

        with CadastralAPIClient() as client:
            cache_dir = client.gis_cache.cache_dir

            if not cache_dir.exists():
                console.print(_("Cache directory does not exist yet"), style="yellow")
                return

            # Find cached municipalities
            entries = client.gis_cache.cached_municipalities()
            total_size = sum(entry.size_bytes for entry in entries)
            # Sorted by municipality code
            cached = sorted(entries, key=lambda entry: entry.municipality_reg_num)

            if not cached:
                console.print(_("Cache is empty"), style="yellow")
                console.print(
                    _("\nDownload GIS data: cadastral download-gis <municipality> -o ./output"),
                    style="dim",
                )
                return

            console.print(_("\nCached GIS Data ({count} municipalities):\n").format(
                count=len(cached)
            ), style="green")

            table = Table(show_header=True, box=None, padding=(0, 2))
            table.add_column(_("Municipality"), style="bold")
            table.add_column(_("Size"), justify="right")
            table.add_column(_("Last Modified"))

            for entry in cached:
                size_kb = entry.size_bytes / 1024
                table.add_row(
                    entry.municipality_reg_num,
                    f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb/1024:.1f} MB",
                    (
                        entry.downloaded_at.strftime("%Y-%m-%d %H:%M")
                        if entry.downloaded_at
                        else _("N/A")
                    ),
                )

            console.print(table)
            console.print(_("\nTotal Cache Size: {size} MB").format(
                size=f"{total_size / 1024 / 1024:.1f}"
            ), style="bold")
            console.print(_("Cache Location: {cache_dir}").format(
                cache_dir=cache_dir
            ), style="dim")

    except Exception as e:
        print_error(_("Error listing cache: {error}").format(error=str(e)))
        raise SystemExit(1) from e


_CACHE_CLEAR_HELP = command_help(_("""Clear cached GIS data.

Examples:
  cadastral cache clear --municipality 334979
  cadastral cache clear --all
  cadastral cache clear -m SAVAR --force"""))


@cache_group.command("clear", help=_CACHE_CLEAR_HELP)
@click.option("--municipality", "-m", help=_("Clear specific municipality"))
@click.option("--all", "-a", "clear_all", is_flag=True, help=_("Clear all cache"))
@click.option("--force", "-f", is_flag=True, help=_("Skip confirmation"))
@click.pass_context
def cache_clear(ctx: click.Context, municipality: str | None, clear_all: bool, force: bool) -> None:
    """Clear cached GIS data."""
    if not municipality and not clear_all:
        print_error(_("Either --municipality or --all is required"))
        console.print(_("\nTry: cadastral cache clear --help"), style="yellow")
        raise SystemExit(1)

    try:
        with CadastralAPIClient() as client:
            if clear_all:
                # Confirm deletion
                if not force:
                    console.print(_("This will delete ALL cached GIS data."), style="yellow bold")
                    if not click.confirm(_("Are you sure?")):
                        console.print(_("Cancelled."), style="yellow")
                        return

                cache_dir = client.gis_cache.cache_dir
                if not cache_dir.exists():
                    console.print(_("Cache is already empty"), style="yellow")
                    return

                # Calculate size before clearing
                total_size = client.gis_cache.size_bytes()

                with console.status(_("Clearing all cache...")):
                    client.gis_cache.clear_all()

                print_success(_("Cleared all cache ({size} MB freed)").format(
                    size=f"{total_size / 1024 / 1024:.1f}"
                ))

            elif municipality:
                # Clear specific municipality
                municipality_code = _resolve_municipality(client, municipality)

                # Check if cached
                if not client.gis_cache.is_cached(municipality_code):
                    console.print(_("Municipality {municipality_code} is not cached").format(
                        municipality_code=municipality_code
                    ), style="yellow")
                    return

                # Get size
                dir_size = client.gis_cache.size_bytes(municipality_code)

                status_text = _("Clearing cache for municipality {municipality_code}...").format(
                    municipality_code=municipality_code
                )
                with console.status(status_text):
                    client.gis_cache.clear_municipality(municipality_code)

                print_success(
                    _("Cleared municipality {municipality_code} ({size} KB freed)").format(
                        municipality_code=municipality_code,
                        size=f"{dir_size / 1024:.1f}",
                    )
                )

    except Exception as e:
        print_error(_("Error clearing cache: {error}").format(error=str(e)))
        raise SystemExit(1) from e


_CACHE_INFO_HELP = command_help(_("""Show detailed cache information.

Example:
  cadastral cache info"""))


@cache_group.command("info", help=_CACHE_INFO_HELP)
@click.pass_context
def cache_info(ctx: click.Context) -> None:
    """Show detailed cache information."""
    try:
        with CadastralAPIClient() as client:
            cache_dir = client.gis_cache.cache_dir

            header = _("CACHE INFORMATION")
            console.print(f"\n{header}", style="bold cyan")
            console.print("=" * len(header), style="bold cyan")
            console.print(_("Location: {cache_dir}").format(cache_dir=cache_dir))

            if not cache_dir.exists():
                console.print(_("Status: Empty (directory does not exist)"), style="yellow")
                return

            # Count files and calculate sizes
            total_size = 0
            zip_count = 0
            gml_count = 0

            for item in cache_dir.rglob('*'):
                if item.is_file():
                    size = item.stat().st_size
                    total_size += size

                    if item.suffix == '.zip':
                        zip_count += 1
                    elif item.suffix == '.gml':
                        gml_count += 1

            muni_count = len(client.gis_cache.cached_municipalities())

            console.print(_("Status: Active"), style="green")
            console.print(_("Total Size: {size} MB").format(
                size=f"{total_size / 1024 / 1024:.2f}"
            ))
            console.print(_("Municipalities: {count}").format(count=muni_count))
            console.print(_("ZIP Files: {count}").format(count=zip_count))
            console.print(_("GML Files: {count}").format(count=gml_count))

            console.print(_("\nTo list cached municipalities: cadastral cache list"), style="dim")
            console.print(_("To clear cache: cadastral cache clear --all"), style="dim")

    except Exception as e:
        print_error(_("Error getting cache info: {error}").format(error=str(e)))
        raise SystemExit(1) from e
