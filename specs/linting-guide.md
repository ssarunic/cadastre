# Linting and Code Quality Guide

This project uses multiple tools to ensure code quality and consistency:

## Tools Overview

### 1. Ruff (Fast Python Linter)
- **Purpose**: Fast formatting and common error detection
- **Speed**: Extremely fast, written in Rust
- **Use for**: Quick checks, auto-formatting, import sorting

### 2. Mypy (Type Checker)
- **Purpose**: Static type checking, in strict mode, with the Pydantic plugin
- **Use for**: Ensuring type safety and catching type-related bugs
- **Enforced**: by CI (`.github/workflows/typecheck.yml`), together with ruff

### 3. Pylint (Comprehensive Linter)
- **Purpose**: In-depth code quality analysis and best practices
- **Use for**: Detecting code smells, enforcing coding standards, finding bugs

## Type Safety

Strict mypy, Pydantic at the boundaries and a ruff rule that bans `Any` give
the Python code most of what a compiler would, because CI enforces all three.
They are set up once, in two files at the repository root; the projects'
`pyproject.toml` files carry no `[tool.ruff]` or `[tool.mypy]` section, so
both tools find the root files from any directory.

| File | What it enforces |
|------|------------------|
| `mypy.ini` | `strict = True` (every function annotated, no implicit `Any`, no untyped calls, no unused or code-less `type: ignore`), `warn_unreachable`, the `redundant-expr`, `truthy-bool` and `possibly-undefined` checks, and the `pydantic.mypy` plugin (model constructors are checked against the fields, unknown keyword arguments rejected) |
| `ruff.toml` | The `ANN` rules: every function argument and return is annotated, and `ANN401` bans `Any` in a signature |
| `.github/workflows/typecheck.yml` | Runs `ruff check` and `mypy` over `api/src`, `cli/src`, `mcp/src` and `mock-server/src` on every push and pull request |

Scope: the source of the four projects. Tests are not type-checked and are
exempt from the `ANN` rules (`ruff.toml`, `per-file-ignores`), as is
`cadastral_api.tests` (fixture-driven suites shipped inside the package).

### Packages ship their types

`cadastral_api`, `cadastral_cli` and `cadastral_mcp` each contain a
`py.typed` marker (PEP 561, included in the package data). Without it mypy
treats an installed package as untyped, and every value the CLI or the MCP
server receives from the SDK becomes `Any`.

### Pydantic at the boundaries

Data from outside the process is validated into a typed value where it
enters, and code past that point does not handle raw JSON:

- **Server responses**: `CadastralAPIClient._request` returns
  `pydantic.JsonValue`, and every endpoint's `parse` function turns that into
  a model with `model_validate`. A response the models reject is an
  `INVALID_RESPONSE` error, never a half-parsed dict.
- **Input files** (`cli/src/cadastral_cli/input_parsers.py`): CSV rows and JSON
  objects are read through `Mapping[str, object]` and narrowed field by field
  (`_text`, `_lr_unit_from_record`); a wrong type is an input error.
- **Tool arguments** (MCP server): argument models such as `LRUnitRef` and
  `ParcelRef` are Pydantic models that FastMCP validates before the handler runs.

The plain-dict views the SDK hands to the CLI and the MCP server
(`owner_rows`, `share_entry_rows`, `entry_row`, `summary`, share fractions) are
`TypedDict`s (`OwnerRow`, `ShareEntryRow`, `EntryRow`, `LRUnitSummary`,
`FractionDict` in `cadastral_api.models`), so a misspelt key or a wrong value
type is a type error in the consumer.

### Instead of `Any`

| The value is | Annotate with |
|--------------|---------------|
| Anything, only stored, compared or passed on | `object` (callers must narrow with `isinstance` before use) |
| Decoded JSON | `pydantic.JsonValue` |
| A dict with known keys | a `TypedDict` |
| A record from outside the process | a Pydantic model |
| The same type in and out (`def f(x: T) -> T`) | a `TypeVar` |
| A wrapped callable (decorators) | `ParamSpec` and `TypeVar`, see `cadastral_mcp.server._anticipated` |
| Something with the right methods | a `Protocol` |

`dict[str, Any]` as a container type is not flagged by `ANN401`; it remains in
the MCP server's response dicts, which go straight to the MCP SDK's
serialiser. Narrow it to a `TypedDict` when a consumer starts reading keys
from it.

### Escape hatches

An escape is written next to the code it covers, with the error code and the
reason, so that a reviewer sees it:

- `# type: ignore[<code>]  # <reason>`: mypy rejects a bare `type: ignore`
  (`ignore-without-code`) and an unused one (`warn_unused_ignores`, part of
  `strict`).
- `# noqa: ANN401 - <reason>`: one is in the tree, on the mock server's
  `load_json`, whose files have different shapes.
- `assert x is not None  # checked above`: where an earlier check guarantees
  the narrowing but mypy cannot follow it across branches.

### Web front ends: TypeScript

No web front end exists yet (`specs/web-map-exploration.md` is research). When
one is added it is written in TypeScript under the same rules, configured once
and enforced by CI:

- `tsconfig.json`: `"strict": true`, `"noUncheckedIndexedAccess": true`,
  `"exactOptionalPropertyTypes": true`, `"noImplicitOverride": true`,
  `"noFallthroughCasesInSwitch": true`.
- typescript-eslint with `@typescript-eslint/no-explicit-any`,
  `no-unsafe-assignment`, `no-unsafe-member-access`, `no-unsafe-call`,
  `no-unsafe-return` and `no-unsafe-argument` as errors (the `Any` ban).
- The boundary: response types are generated from the Pydantic models' JSON
  Schema (`Model.model_json_schema()`, or the OpenAPI document of an HTTP
  service), never written by hand, and responses are validated at runtime
  (zod or valibot) where they enter, as the Python side does with Pydantic.
- CI runs `tsc --noEmit` and `eslint` on every push and pull request, in the
  same workflow as mypy.

## Running Linters

### Individual Projects

Each project (api/, cli/, mcp/) can be linted independently:

```bash
# Navigate to project directory
cd api/

# Run all linters
ruff check src/
mypy src/
pylint src/

# Auto-fix ruff issues
ruff check --fix src/

# Format code
ruff format src/
```

### From Repository Root

Run linters across the entire monorepo:

```bash
# Ruff
ruff check api/src/ cli/src/ mcp/src/ mock-server/src/

# Mypy
mypy api/src/ cli/src/ mcp/src/ mock-server/src/

# Pylint
pylint api/src/cadastral_api/
pylint cli/src/cadastral_cli/
pylint mcp/src/cadastral_mcp/
```

### Run All Linters at Once

```bash
# Create a simple script or use this one-liner
ruff check api/src/ cli/src/ mcp/src/ mock-server/src/ && \
mypy api/src/ cli/src/ mcp/src/ mock-server/src/ && \
pylint api/src/cadastral_api/ cli/src/cadastral_cli/ mcp/src/cadastral_mcp/
```

## Pylint Configuration

Pylint is configured in each `pyproject.toml` with sensible defaults:

### Disabled Checks

The following checks are disabled to reduce noise while keeping best practices:

- **missing-*-docstring**: Not requiring docstrings everywhere (optional but recommended)
- **too-few-public-methods**: Allows data classes and simple classes
- **too-many-arguments**: Configured to allow up to 8 arguments
- **too-many-instance-attributes**: Configured to allow up to 12 attributes
- **fixme**: Allows TODO comments in code

### Key Settings

- **Max line length**: 100 characters (matches ruff)
- **Python version**: 3.12
- **Parallel execution**: Uses all available CPU cores
- **Good variable names**: `i`, `j`, `k`, `ex`, `_`, `id`, `ok`, `cli`

## Recommended Workflow

### Before Committing

```bash
# 1. Format code
ruff format .

# 2. Fix auto-fixable issues
ruff check --fix .

# 3. Run type checker
mypy api/src/ cli/src/ mcp/src/ mock-server/src/

# 4. Run comprehensive linting
pylint api/src/cadastral_api/ cli/src/cadastral_cli/ mcp/src/cadastral_mcp/

# 5. Run tests
pytest
```

### IDE Integration

#### VS Code

Install these extensions:
- **Ruff**: charliermarsh.ruff
- **Pylint**: ms-python.pylint
- **Mypy**: matangover.mypy

Add to `.vscode/settings.json`:
```json
{
  "[python]": {
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
      "source.fixAll.ruff": true,
      "source.organizeImports.ruff": true
    }
  },
  "python.linting.enabled": true,
  "python.linting.pylintEnabled": true,
  "python.linting.mypyEnabled": true,
  "python.linting.ruffEnabled": true
}
```

#### PyCharm

- Ruff: Install the Ruff plugin from marketplace
- Pylint: Configure in Settings → Tools → External Tools
- Mypy: Built-in support, enable in Settings → Editor → Inspections → Python → Type Checker

## Interpreting Results

### Ruff Output

```text
api/src/cadastral_api/client.py:45:10: F401 [*] `httpx.HTTPError` imported but unused
```

- `F401`: Error code (F = pyflakes)
- `[*]`: Auto-fixable with `--fix`

### Mypy Output

```text
api/src/cadastral_api/models.py:23: error: Argument 1 to "get" has incompatible type "str | None"; expected "str"
```

- Clear type mismatch errors with line numbers

### Pylint Output

```text
************* Module cadastral_api.client
api/src/cadastral_api/client.py:67:0: C0116: Missing function or method docstring (missing-function-docstring)
api/src/cadastral_api/client.py:89:8: W0612: Unused variable 'response' (unused-variable)
```
- Letter codes: C = convention, R = refactor, W = warning, E = error, F = fatal
- Detailed messages with suggestions

### Pylint Score

Pylint provides a score out of 10. Aim for:
- **9.0+**: Excellent
- **8.0-9.0**: Good
- **7.0-8.0**: Acceptable
- **<7.0**: Needs improvement

## Common Issues and Fixes

### Import Order (Ruff I001)
```python
# Bad
import click
from pathlib import Path
import httpx

# Good (standard lib, third-party, local)
from pathlib import Path

import click
import httpx

from cadastral_api import CadastralAPIClient
```

### Unused Imports (Ruff F401, Pylint W0611)
```python
# Bad
from typing import Optional, List  # List is unused

# Good
from typing import Optional
```

### Type Errors (Mypy)
```python
# Bad
def get_parcel(parcel_id: str | None) -> Parcel:
    return fetch_parcel(parcel_id)  # Error: parcel_id could be None

# Good
def get_parcel(parcel_id: str | None) -> Parcel:
    if parcel_id is None:
        raise ValueError("parcel_id cannot be None")
    return fetch_parcel(parcel_id)
```

### Line Length (Ruff E501, Pylint C0301)
```python
# Bad (>100 chars)
result = some_very_long_function_name(argument1, argument2, argument3, argument4, argument5, argument6)

# Good
result = some_very_long_function_name(
    argument1, argument2, argument3,
    argument4, argument5, argument6
)
```

## Customizing Configuration

To adjust pylint settings for your needs, edit `pyproject.toml`:

```toml
[tool.pylint.messages_control]
disable = [
    "missing-module-docstring",
    # Add more checks to disable
]

enable = [
    # Re-enable specific checks if needed
]

[tool.pylint.design]
max-attributes = 15  # Increase if needed
max-args = 10        # Increase if needed
```

## Pre-commit Hooks (Recommended)

Consider setting up pre-commit hooks to run these checks automatically:

```bash
pip install pre-commit
```

Create `.pre-commit-config.yaml`:
```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.1.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.0.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic>=2.0.0, httpx>=0.25.0]

  - repo: local
    hooks:
      - id: pylint
        name: pylint
        entry: pylint
        language: system
        types: [python]
```

Then:
```bash
pre-commit install
```

## Resources

- [Ruff Documentation](https://docs.astral.sh/ruff/)
- [Mypy Documentation](https://mypy.readthedocs.io/)
- [Pylint Documentation](https://pylint.readthedocs.io/)
- [PEP 8 Style Guide](https://peps.python.org/pep-0008/)
