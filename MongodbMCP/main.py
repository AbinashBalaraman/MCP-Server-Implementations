"""Local stdio MCP tools. A dedicated process owns each client's selection."""
import json
import os
from pathlib import Path

import requests
from bson import json_util
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
# Mongo is optional at startup: listing tools, the starter tool, and search do
# not require a database. Avoid contacting any DB until a DB tool is invoked.
client = MongoClient(os.getenv("MONGODB_URI") or "mongodb://localhost:27017/",
                     connect=False, serverSelectionTimeoutMS=5000)
current_db = client["car"]
current_collection = current_db["car_data"]
mcp = FastMCP("Mongo")


def wire(value):
    """Represent dates, ObjectId and other BSON-only values as Mongo Extended JSON."""
    return json.loads(json_util.dumps(value))


def bson_document(value):
    return json_util.loads(json.dumps(value)) if value is not None else {}


@mcp.tool()
def add_two_numbers(a: int, b: int) -> int:
    """Add two integers; also works with no configured services."""
    return a + b


@mcp.tool()
def list_databases() -> list[str]:
    """List databases visible to this connection."""
    try:
        return client.list_database_names()
    except PyMongoError:
        raise ValueError("Database unavailable or operation not permitted.") from None


@mcp.tool()
def list_collections(db_name: str) -> list[str]:
    """List collections in the named database."""
    try:
        return client[db_name].list_collection_names()
    except PyMongoError:
        raise ValueError("Database unavailable or operation not permitted.") from None


@mcp.tool()
def set_database(db_name: str) -> str:
    """Select the database, clearing the previous collection."""
    global current_db, current_collection
    current_db = client[db_name]
    current_collection = None
    return f"Current database set to {db_name}"


@mcp.tool()
def set_collection(coll_name: str) -> str:
    """Select the collection within the active database."""
    global current_collection
    current_collection = current_db[coll_name]
    return f"Current collection set to {coll_name} in db {current_db.name}"


@mcp.tool()
def collection_operations(action: str, query: dict | None = None,
                          document: dict | None = None, update: dict | None = None,
                          limit: int = 20):
    """Find, count, distinct, insert, update or delete. Find returns 1–100 documents; BSON uses Extended JSON. Writes require server opt-in and DB privileges."""
    collection = current_collection
    if collection is None:
        raise ValueError("Select a collection with set_collection first.")
    if action in {"insert", "update", "delete"} and os.getenv("MONGODB_ALLOW_WRITES") != "1":
        raise ValueError("Writes disabled. The server operator must explicitly enable writes.")
    try:
        q = bson_document(query)
        if action == "find":
            if not 1 <= limit <= 100:
                raise ValueError("find limit must be between 1 and 100.")
            return wire(list(collection.find(q).limit(limit)))
        if action == "count":
            return collection.count_documents(q)
        if action == "distinct":
            if not isinstance(q.get("field"), str) or not q["field"] or not isinstance(q.get("filter", {}), dict):
                raise ValueError('distinct requires query.field and an optional query.filter object.')
            return wire(collection.distinct(q["field"], q.get("filter", {})))
        if action == "insert" and document:
            return "added successfully with id: " + str(collection.insert_one(bson_document(document)).inserted_id)
        if action == "update" and q and update:
            result = collection.update_many(q, bson_document(update))
            return f"updated successfully with count: {result.modified_count}"
        if action == "delete" and q:
            result = collection.delete_many(q)
            return f"deleted successfully with count: {result.deleted_count}"
        raise ValueError("Unknown action or missing arguments: insert needs document; update needs nonempty query and update; delete needs nonempty query.")
    except PyMongoError:
        raise ValueError("Database unavailable or operation not permitted.") from None


@mcp.tool()
def tavily(params: dict):
    """Search via Tavily only when the server operator configured a key."""
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        raise ValueError("Tavily search is not configured.")
    if not isinstance(params.get("query"), str) or not params["query"].strip():
        raise ValueError("params.query must contain search text.")
    try:
        response = requests.post("https://api.tavily.com/search", json=params,
                                 headers={"Authorization": f"Bearer {key}"}, timeout=15)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        raise ValueError("Tavily request failed; verify server configuration or retry later.") from None


@mcp.prompt()
def prompt_for_tavily(a: str = "") -> str:
    """Describe the search tool and its required input."""
    return "Use tavily with params.query containing search text. A configured key is required. Search topic: " + a


@mcp.prompt()
def mongodbprompt(q: str = "") -> str:
    """Describe database selection and read-only query tools."""
    return ("Select a database and collection. collection_operations supports find, count and distinct; "
            "find results use Mongo Extended JSON. Writes require explicit server opt-in. User question: " + q)


if __name__ == "__main__":
    mcp.run(transport="stdio")
