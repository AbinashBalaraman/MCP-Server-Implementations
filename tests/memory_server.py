"""Only a test executable: real MCP transport with a new in-memory DB per process."""
import os
import runpy
from pathlib import Path
from unittest.mock import patch

import mongomock


def memory(uri, **kwargs):
    assert uri == os.environ["MONGODB_URI"] == "mongodb://127.0.0.1:1/"
    assert kwargs["connect"] is False
    return mongomock.MongoClient()


class SyntheticResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"results": [{"title": "Synthetic result"}]}


def search(url, *, json, headers, timeout):
    assert url == "https://api.tavily.com/search"
    assert json == {"query": "synthetic"}
    assert headers == {"Authorization": "Bearer synthetic-only"}
    assert timeout > 0
    return SyntheticResponse()


with patch("pymongo.MongoClient", memory), patch("requests.post", search):
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "MongodbMCP/main.py"), run_name="__main__")
