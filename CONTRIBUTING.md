# Contributing to Cornerstone

Thanks for your interest in improving Cornerstone! Bug reports, feature requests, new
tools, new data providers, and documentation fixes are all welcome.

## Ways to contribute

- **Report a bug** - open an issue with steps to reproduce, the tool name, the arguments
  you passed, and what you expected vs. what actually happened.
- **Request a feature** - open an issue describing the calculation, data source, or
  workflow you want and the real-world use case behind it.
- **Send a pull request** - fix a bug, add a tool, wire up a new provider, or improve docs.

Issues: https://github.com/jsconiers/cornerstone-mcp/issues

## Development setup

Cornerstone is a Python (3.10+) FastMCP server that speaks MCP over STDIO.

```
git clone https://github.com/jsconiers/cornerstone-mcp.git
cd cornerstone-mcp
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"        # runtime deps + pytest / pytest-asyncio
cp .env.example .env           # optional: add API keys you want to test against
```

Run the server directly for a smoke test:

```
python main.py                 # STDIO server (or use the `cornerstone-mcp` console script)
```

The server runs fully offline on the built-in `mock` provider, so you do not need any API
keys to develop against it or to run the tests.

## Running the tests

```
pytest -q
```

All tests should pass (currently 165). Keep the suite green and add tests for new behavior.
Tests build the server in-process and call tools through the FastMCP tool manager, so they
run without a live MCP client.

You can also sanity-check a running build with the built-in tools:

- `doctor` - reports which providers, the geocoder, and which API keys are configured.
- `catalog` - lists every registered tool (supports a substring filter).

## Project layout

```
main.py              build_server(config) -> FastMCP; wires everything together
config.py            load_config() reads .env (REALESTATE_* variables)
context.py           ServerContext: config, provider, data_provider, geocoder, cache, store
models.py, geo.py    data models and geocoding
utils.py, store.py   helpers and the saved-search store
providers/           listing/record backends (mock, rentcast, attom, ...)
tools/               one module per tool group; each exposes register_*_tools(mcp, ctx)
resources/, prompts/ MCP resources and prompt scaffolding
docs/TOOLS.md        generated reference for every tool
```

## Adding a tool

1. Pick (or create) a module in `tools/`. Each module defines
   `def register_X_tools(mcp, ctx): ...` and decorates each tool:

   ```python
   # True if the tool calls the network/an external API; False for pure calculators.
   RO = {"readOnlyHint": True, "destructiveHint": False,
         "idempotentHint": True, "openWorldHint": False}

   @mcp.tool(name="my_tool", annotations={"title": "My Tool", **RO})
   async def my_tool(
       price: Annotated[float, Field(description="List price in USD", gt=0)],
   ) -> str:
       """One-line summary, then details. This docstring becomes the tool description."""
       ...
       return json.dumps(result, indent=2)
   ```

2. Conventions:
   - Parameters use `Annotated[type, Field(description=..., ...)]`.
   - Return a JSON string via `json.dumps(..., indent=2)`.
   - Wrap provider/network errors with `handle_provider_error(e)`.
   - Set `openWorldHint` to `True` for tools that hit external services, `False` for pure
     calculators and reference tools.
   - Write a clear docstring - it is what clients and `docs/TOOLS.md` display.

3. If you created a new module, import and call its `register_*_tools` from
   `tools/__init__.py::register_all_tools`.

4. Add tests and run `pytest -q`.

## Adding a data provider

1. Subclass `RealEstateProvider` in `providers/yourprovider.py` and implement the methods
   you can support (the `mock` provider shows the full surface).
2. Register it in `providers/__init__.py::get_provider()` behind a `REALESTATE_PROVIDER`
   value.
3. Document any new environment variables in `.env.example` and the README.

## Data integrity (important)

Cornerstone never fabricates data. If a data source or API key is missing, a tool should
degrade gracefully - return an authoritative link, a clear "unconfigured" status, or a
documented heuristic labeled as such - rather than inventing numbers. Estimates and
heuristics must say so in their output.

## Secrets and configuration

- Never commit secrets. `.env` is git-ignored; only `.env.example` (with blank/example
  values) is tracked.
- Keep new configuration in the `REALESTATE_*` namespace and read it through `config.py`.

## Style

- Plain ASCII in source, clear names, small focused functions.
- Keep commit messages descriptive. Make sure `pytest -q` passes before opening a PR.

## License

By contributing, you agree that your contributions are licensed under the project's
**MIT License**.
