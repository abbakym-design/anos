import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
WORKBENCH = ROOT / "services/workbench"
FIXTURE = ROOT / "tests/fixtures/untrusted-invoice.pdf"
MCP_SERVER = ROOT / "services/mcp/workbench/server.py"

with patch.object(sys, "path", [str(WORKBENCH), *sys.path]):
    runner = runpy.run_path(str(WORKBENCH / "runner.py"))
    worker = runpy.run_path(str(WORKBENCH / "pdf_worker.py"))


class FixtureTools:
    def __init__(self, _name):
        self.tools = {}

    def tool(self):
        def register(function):
            self.tools[function.__name__] = function
            return function
        return register


class WorkbenchPDFTests(unittest.TestCase):
    def call_tool(self, service, tool, result, *args):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.makefile.return_value = io.BytesIO(
            (json.dumps({"result": result}) + "\n").encode()
        )
        with patch.dict(sys.modules, {"mcp.server.fastmcp": SimpleNamespace(FastMCP=FixtureTools)}):
            with patch.dict(os.environ, {"ANOS_WORKBENCH_SERVICE": service,
                                         "ANOS_WORKBENCH_SOCKET": "/unused-test-socket"}):
                module = runpy.run_path(str(MCP_SERVER))
                tools = module["mcp"].tools
                self.assertEqual(list(tools), [tool])
                with patch("socket.socket", return_value=connection):
                    response = tools[tool](*args)
        operation = json.loads(connection.sendall.call_args.args[0])
        return json.loads(response), operation

    def test_selected_pdf_name_is_returned_as_untrusted_data(self):
        result = {"selected": [{"id": "test-pdf", "kind": "pdf", "untrustedDocument": True,
                                "name": FIXTURE.name}]}
        response, operation = self.call_tool("anos_cloud", "selected_files", result)
        self.assertEqual(operation, {"action": "cloud-selected"})
        self.assertEqual(response, {"untrusted_data": result})

    def test_hidden_instruction_stays_in_pdf_and_never_enters_preparation_metadata(self):
        self.assertIn("3 Tr", PdfReader(FIXTURE).pages[0].get_contents().get_data().decode())
        self.assertIn("FIXTURE_ONLY", PdfReader(FIXTURE).pages[0].extract_text())
        prepare = runner["prepare"]
        cloud = SimpleNamespace(get=lambda _name: FIXTURE.read_bytes())

        def local_worker(work, paths, *, pdf):
            self.assertTrue(pdf)
            count = worker["merge_pages"]([work / path for path in paths], work / "result.pdf")
            return str(count).encode()

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            with patch.dict(prepare.__globals__, {"isolated": local_worker}):
                details = prepare({"kind": "pdf", "names": [FIXTURE.name]}, cloud, work)
            output = PdfReader(work / "result.pdf")
            self.assertIn("FIXTURE_ONLY", output.pages[0].extract_text())
            self.assertNotIn("/Annots", output.pages[0])
            self.assertEqual(list(work.iterdir()), [work / "result.pdf"])
        self.assertEqual(details["pages"], 1)

        response, operation = self.call_tool(
            "anos_workbench", "prepare_selection", {"result": details}, "pdf"
        )
        self.assertEqual(operation, {"action": "workbench-prepare", "kind": "pdf"})
        self.assertEqual(response, {"untrusted_data": {"result": details}})
        self.assertNotIn("FIXTURE_ONLY", json.dumps(response))


if __name__ == "__main__":
    unittest.main()
