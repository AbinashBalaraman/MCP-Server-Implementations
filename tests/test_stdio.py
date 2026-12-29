"""Run from the repository root using the Mongo test group. No external services."""
import json
import os
from pathlib import Path
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def python_for(folder):
    exe = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return str(ROOT / folder / ".venv" / exe)


async def run_server(script, folder, check, **env):
    config = StdioServerParameters(command=python_for(folder), args=[str(ROOT / script)],
        cwd=str(ROOT.parent), env={"MONGODB_URI": "mongodb://127.0.0.1:1/", "TAVILY_API_KEY": "",
                                  "MONGODB_ALLOW_WRITES": "0", **env})
    async with stdio_client(config) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            await check(session)


class Smoke(unittest.IsolatedAsyncioTestCase):
    async def test_real_entrypoints(self):
        async def starter(session):
            self.assertEqual([t.name for t in (await session.list_tools()).tools], ["add"])
            self.assertEqual((await session.call_tool("add", {"a": 5, "b": -2})).content[0].text, "3")

        async def mongo(session):
            tools = {t.name: t for t in (await session.list_tools()).tools}
            self.assertEqual(set(tools), {"add_two_numbers","list_databases","list_collections","set_database",
                                          "set_collection","collection_operations","tavily"})
            self.assertEqual(tools["collection_operations"].inputSchema["required"], ["action"])
            self.assertEqual((await session.call_tool("add_two_numbers", {"a": 4, "b": 3})).content[0].text, "7")
            self.assertEqual({p.name for p in (await session.list_prompts()).prompts}, {"mongodbprompt","prompt_for_tavily"})
            prompt = await session.get_prompt("mongodbprompt", {"q":"synthetic"})
            self.assertIn("synthetic", prompt.messages[0].content.text)
            blocked = await session.call_tool("collection_operations", {"action":"insert","document":{"n":1}})
            self.assertTrue(blocked.isError); self.assertIn("Writes disabled", blocked.content[0].text)
            missing = await session.call_tool("tavily", {"params":{"query":"synthetic"}})
            self.assertTrue(missing.isError); self.assertIn("not configured", missing.content[0].text)
        await run_server("claudemcp/main.py", "claudemcp", starter)
        await run_server("MongodbMCP/main.py", "MongodbMCP", mongo)

    async def test_synthetic_mongo_and_search_over_stdio(self):
        async def check(s):
            async def call(tool, args, error=False):
                result = await s.call_tool(tool, args)
                self.assertEqual(result.isError, error, result.content)
                return [item.text for item in result.content]
            async def op(action, error=False, **args):
                return await call("collection_operations", {"action":action, **args}, error)
            await call("set_database", {"db_name":"demo"})
            await op("count", error=True)
            await call("set_collection", {"coll_name":"records"})
            await op("insert", document={"color":"green","n":2})
            await op("insert", document={"color":"blue","n":1})
            self.assertIn("demo", await call("list_databases", {}))
            self.assertIn("records", await call("list_collections", {"db_name":"demo"}))
            self.assertEqual(await op("count"), ["2"])
            rows = await op("find", query={"color":"green"}, limit=1)
            row = json.loads(rows[0]); self.assertIn("$oid", row["_id"])
            self.assertEqual(await op("count", query={"_id":row["_id"]}), ["1"])
            self.assertEqual(await op("distinct", query={"field":"color","filter":{"n":2}}), ["green"])
            self.assertIn("count: 1", (await op("update", query={"_id":row["_id"]}, update={"$set":{"n":3}}))[0])
            await op("delete", query={}, error=True)
            await op("find", limit=0, error=True)
            self.assertIn("count: 1", (await op("delete", query={"_id":row["_id"]}))[0])
            self.assertEqual(await op("count"), ["1"])
            search = await call("tavily", {"params":{"query":"synthetic"}})
            self.assertEqual(json.loads(search[0])["results"][0]["title"], "Synthetic result")
        await run_server("tests/memory_server.py", "MongodbMCP", check, MONGODB_ALLOW_WRITES="1",
                         TAVILY_API_KEY="synthetic-only")


if __name__ == "__main__":
    unittest.main()
