import logging
import os
import re
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
import mcp.types as types
from mcp.server.fastmcp import FastMCP, Context

# Load environment variables (like API keys if needed later)
load_dotenv()

# Initialize FastMCP server
mcp = FastMCP("SQL-Agent-Server")

# Path to the database you created in setup_db.py
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sample.db"


load_dotenv()

# Resolve DB_PATH: if relative, resolve it relative to the project root (parent of src)
_project_root = Path(__file__).resolve().parent.parent
_env_db_path = os.getenv("DATABASE_PATH", "")
if _env_db_path:
    _db_path = Path(_env_db_path)
    if not _db_path.is_absolute():
        _db_path = _project_root / _db_path
    DB_PATH = str(_db_path)
else:
    DB_PATH = str(_project_root / "data" / "sample.db")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("text2sql-mcp")


#----------MCP Server Instance ---------------------------
mcp = FastMCP("Text2SQL-mcp", log_level="INFO")


# --- Helpers ---

def _get_connection() -> sqlite3.Connection:
    """Return a new SQLite connection. Raises if DB not found."""
    if not Path(DB_PATH).exists():
        raise FileNotFoundError(
            f"Database not found at {DB_PATH}. "
            "Run 'uv run python scripts/setup_db.py' first."
        )
    return sqlite3.connect(DB_PATH)


def _get_tables_list() -> list[str]:
    """Return raw list of table names."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()


def _get_schema_list(table_name: str) -> list[dict]:
    """Return raw column info for a table."""
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", table_name):
        raise ValueError(f"Invalid table name: {table_name!r}")

    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute(f"PRAGMA table_info(`{table_name}`);")
        rows = cur.fetchall()
        if not rows:
            raise ValueError(f"Table '{table_name}' not found in the database.")

        return [
            {
                "name": row[1],
                "type": row[2],
                "nullable": not row[3],
                "primary_key": bool(row[5])
            }
            for row in rows
        ]
    finally:
        conn.close()


# --- TOOL 1: list_tables ---
@mcp.tool(
    name="list_tables",
    description="List all available tables in the SQLite database."
)
def list_tables() -> str:
    logger.info("🔧 list_tables called")
    tables = _get_tables_list()
    if not tables:
        return "No tables found in the database."
    return "Tables in database:\n" + "\n".join(f"- {t}" for t in tables)


# --- TOOL 2: get_table_schema ---
@mcp.tool(
    name="get_table_schema",
    description="Get the schema (columns, types, keys) for a specific table."
)
def get_table_schema(
        table_name: str = Field(description="The exact name of the table to inspect")
) -> str:
    logger.info(f"🔧 get_table_schema called - table_name={table_name!r}")
    columns = _get_schema_list(table_name)
    logger.info(f"  ↳ {len(columns)} columns: {[c['name'] for c in columns]}")

    # Format as readable text
    lines = [f"Schema for table '{table_name}':"]
    for col in columns:
        pk = " (PRIMARY KEY)" if col["primary_key"] else ""
        nullable = " NULL" if col["nullable"] else " NOT NULL"
        lines.append(f" - {col['name']}: {col['type']}{nullable}{pk}")

    return "\n".join(lines)


# --- TOOL 3: execute_sql ---
@mcp.tool(
    name="execute_sql",
    description=(
            "Execute a SQL SELECT query against the database and return results as rows. "
            "ONLY SELECT queries are allowed - no INSERT, UPDATE, DELETE, DROP, or ALTER."
    )
)
def execute_sql(
        query: str = Field(description="A valid SQL SELECT query to execute")
) -> str:
    logger.info(f"🔧 execute_sql called - query={query!r}")

    # Safety: reject anything that isn't a SELECT
    normalized = query.strip().upper()
    forbidden = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"]

    for keyword in forbidden:
        if normalized.startswith(keyword) or f" {keyword} " in f" {normalized} ":
            raise ValueError(
                f"Only SELECT queries are allowed. "
                f"Detected forbidden keyword: {keyword}"
            )

    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute(query)
        columns = [desc[0] for desc in cur.description] if cur.description else []
        rows = cur.fetchall()

        # Format as a readable table string
        if not rows:
            result = "(no rows returned)"
        else:
            header = " | ".join(columns)
            separator = "-+-".join("-" * max(len(col), 8) for col in columns)
            data_rows = [" | ".join(str(val) for val in row) for row in rows]
            result = f"{header}\n{separator}\n" + "\n".join(data_rows)

        logger.info(f"  ↳ returned {len(rows)} rows")
        return result

    except sqlite3.Error as e:
        error_msg = f"SQL Error: {e}"
        logger.error(f"  ↳ {error_msg}")
        return error_msg
    finally:
        conn.close()

# --- MCP RESOURCE - Database info ---------------------------------

@mcp.resource("db://tables", mime_type="application/json")
def resource_list_tables() -> list[str]:
    """Resource: returns the list of table names as JSON."""
    return _get_tables_list()

@mcp.resource("db://schema/{table_name}", mime_type="application/json")
def resource_table_schema(table_name: str) -> list[dict]:
    """Resource: returns column info for a table as JSON."""
    return _get_schema_list(table_name)


# --- MCP PROMPT - Text2SQL analyst prompt -------------------------

@mcp.prompt(
    name="text2sql_analyst",
    description="Generate a system prompt for a Text2SQL analyst given a user question."
)
def text2sql_analyst_prompt(
    question: str = Field(description="The user's natural-language question")
) -> list[types.PromptMessage]:
    prompt_text = f"""You are a Senior SQL Developer and Data Analyst.

INSTRUCTIONS:
You generate and execute SQL queries against a SQLite database.
Follow this workflow for every user question:
1. List all available tables using the list_tables tool.
2. Get the schema (columns) of the relevant table(s) using get_table_schema.
3. Write a syntactically correct SQLite SELECT query.
4. Execute the query using execute_sql and return the results.

RULES:
- ONLY use table and column names confirmed by the schema tool.
- NEVER guess or invent table or column names.
- If the question is unclear, state your assumptions first.
- If a query fails, analyze the error and retry with a corrected query.

OUTPUT FORMAT:
Always respond with:
- The SQL query you generated
- The query result
- A short natural-language summary of the answer

USER QUESTION: {question}"""

    return [
        types.PromptMessage(
            role="user",
            content=types.TextContent(type="text", text=prompt_text)
        )
    ]


# --- Entry point --------------------------------------------------
if __name__ == "__main__":
    logger.info(f"Starting Text2SQL MCP Server (db={DB_PATH})")
    mcp.run(transport="stdio")