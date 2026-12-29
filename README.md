# MCP Server Implementations

Two local Python **stdio MCP servers** for MCP-capable hosts such as Claude Desktop. Run one process per client; the selected database and collection belong to that process.

| Entry point | Tools and purpose |
| --- | --- |
| `MongodbMCP/main.py` | Select/list Mongo databases and collections, find/count/distinct, optionally insert/update/delete, and optionally search via Tavily. Includes an arithmetic tool for a no-service smoke test. |
| `claudemcp/main.py` | Minimal starter: one integer addition tool, `add`. No database or search credentials needed. |

`claudemcp/mcp-server-basic/main.py` is an ordinary hello-world script, not a third MCP server. The two servers speak MCP over stdin/stdout and wait for the host's initialization request; they are not websites or interactive shells.

## Install and launch

Install Python 3.11+ and [uv](https://docs.astral.sh/uv/). From the repository root:

~~~sh
uv sync --directory MongodbMCP --locked
uv sync --directory claudemcp --locked
~~~

Each project has its own environment and committed lockfile. To start one manually, use either command below (stop with Ctrl+C):

~~~sh
uv run --directory MongodbMCP --locked python main.py
uv run --directory claudemcp --locked python main.py
~~~

For Claude Desktop or another MCP host, use **absolute paths** to the installed interpreters and scripts. Example for macOS/Linux:

~~~json
{
  "mcpServers": {
    "mongo-tools": {
      "command": "/absolute/path/to/MCP-Server-Implementations/MongodbMCP/.venv/bin/python",
      "args": ["/absolute/path/to/MCP-Server-Implementations/MongodbMCP/main.py"]
    },
    "addition-demo": {
      "command": "/absolute/path/to/MCP-Server-Implementations/claudemcp/.venv/bin/python",
      "args": ["/absolute/path/to/MCP-Server-Implementations/claudemcp/main.py"]
    }
  }
}
~~~

On Windows use each project's `.venv/Scripts/python.exe`; forward slashes work in JSON paths. Restart the host after configuration. List tools, then call `add_two_numbers` (or `add` on the starter) with `{"a":2,"b":3}`. The answer is `5`, even without MongoDB or Tavily.

## Configure only the features you need

Set variables in the host's server environment or in an ignored `.env` at the **repository root**. Environment variables take precedence.

* `MONGODB_URI`: defaults to `mongodb://localhost:27017/`. MongoDB is contacted **only when a DB operation is requested**. Connection credentials and their actual MongoDB permissions still apply.
* `MONGODB_ALLOW_WRITES=1`: separately opts this server into modifications. Otherwise writes are rejected before a DB call. Use a dedicated read-only DB user by default. In write mode `update` and `delete` affect **every document matching the filter**. Use a narrow filter, preview with `find`, and grant write privileges only to intended collections. An empty filter is rejected for update/delete.
* `TAVILY_API_KEY`: optional. Only invoking `tavily` calls the provider; an unconfigured key returns an MCP tool error without sending a request. A real search sends the provided query to Tavily and may consume provider credits. Do not commit keys.

## Work with MongoDB

A new session starts at database `car`, collection `car_data`. Call `list_databases` or `list_collections({"db_name":"car"})` to inspect what the account can see. After `set_database({"db_name":"example"})` you must select a collection with `set_collection({"coll_name":"records"})` before using `collection_operations`.

Pass only arguments relevant to the requested action:

| Action | Example arguments for `collection_operations` |
| --- | --- |
| find | `{"action":"find","query":{"kind":"example"},"limit":5}` |
| count | `{"action":"count"}` |
| distinct | `{"action":"distinct","query":{"field":"kind","filter":{"active":true}}}` |
| insert | `{"action":"insert","document":{"kind":"example","active":true}}` |
| update | `{"action":"update","query":{"kind":"example"},"update":{"$set":{"active":false}}}` |
| delete | `{"action":"delete","query":{"kind":"example","active":false}}` |

Find returns at most 20 records by default; choose a limit from 1 through 100. BSON values in result documents, such as an ObjectId represented by `{"$oid":"..."}`, can be passed back unchanged inside a filter. To search instead of querying the DB, call `tavily` with `{"params":{"query":"your search text"}}`. The server also advertises the `mongodbprompt` and `prompt_for_tavily` usage prompts.

## Run the offline protocol checks

After syncing both projects as above, from the repository root:

~~~sh
uv sync --directory MongodbMCP --locked --group test
MongodbMCP/.venv/bin/python -m unittest discover -s tests -v
~~~

The tests use the official MCP client to spawn each real server, initialize a stdio session, discover tools and prompts, and call tools. A second MCP process uses a fresh in-memory Mongo double and fake search response for CRUD, BSON round trips, collection switching and opt-in behavior. The checks need no MongoDB installation and do not use production records or call Tavily. Real authentication, TLS, database permissions, provider availability and desktop-host installation are separate operator checks.
