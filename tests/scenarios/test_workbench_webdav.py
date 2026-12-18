import importlib.util
import pathlib
import unittest
from unittest.mock import patch

source = pathlib.Path(__file__).resolve().parents[2] / "services/workbench/webdav.py"
spec = importlib.util.spec_from_file_location("workbench_webdav", source)
webdav = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webdav)


class WorkbenchWebDavTests(unittest.TestCase):
    def test_external_profile_requires_tls_without_embedded_credentials(self):
        for url in [
            "http://example.test/cloud/",
            "https://someone:password@example.test/cloud/",
            "https://example.test/cloud/../user/",
            "https://example.test/cloud/?token=embedded",
        ]:
            with self.subTest(url=url), self.assertRaises(webdav.WorkError):
                webdav.WebDAV({"url": url})
        client = webdav.WebDAV({"url": "https://example.test/cloud"})
        self.assertEqual(client.prefix, "/cloud/")

    def test_list_ignores_outside_links_and_nested_files(self):
        client = webdav.WebDAV({"url": "https://example.test/cloud/"})
        nodes = [
            "/cloud/aurora.jpg", "https://other.test/cloud/secret.jpg",
            "/other/file.pdf", "/cloud/nested/test.pdf", "/cloud/%2E%2E",
        ]
        rows = "".join(
            f"<d:response><d:href>{name}</d:href><d:propstat><d:prop>"
            "<d:getcontentlength>128</d:getcontentlength>"
            "</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
            for name in nodes
        )
        with patch.object(client, "request", return_value=f'<d:multistatus xmlns:d="DAV:">{rows}</d:multistatus>'.encode()):
            self.assertEqual(client.entries(), [{"name": "aurora.jpg", "bytes": 128, "kind": "photos"}])

    def test_publish_sends_no_overwrite_precondition_and_checks_bytes(self):
        client = webdav.WebDAV({"url": "https://example.test/cloud/"})
        with patch.object(client, "request", return_value=b"" ) as request:
            with self.assertRaises(webdav.WorkError):
                client.publish("ANOS-photos-demo.zip", b"fixture")
        self.assertEqual(request.call_args_list[0].kwargs["headers"]["If-None-Match"], "*")
        self.assertEqual(request.call_args_list[1].args[0], "GET")


if __name__ == "__main__":
    unittest.main()
