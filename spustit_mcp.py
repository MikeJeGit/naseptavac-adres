"""Spuštění MCP serveru z nainstalovaného balíčku (`uvx`, viz pyproject.toml). Z naklonovaného repa stačí mcp_server.py."""
import sys
from pathlib import Path


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # moduly se mezi sebou importují přímo, ne jako balíček
    import mcp_server

    mcp_server.main()
