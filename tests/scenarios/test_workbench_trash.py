import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree as XML

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services/workbench"))
from webdav import WebDAV, WorkError


ROOT = "/files/"
TRASH = "/files/.anos-trash/"
PHOTO = ROOT + "Снимок #1.jpg"
EXAMPLE = b"synthetic photo bytes"


def version(data):
    return '"' + hashlib.sha256(data).hexdigest() + '"'


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def path_received(self):
        path = unquote(self.path)
        self.server.requests.append((self.command, path, dict(self.headers)))
        return path

    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PROPFIND(self):
        path = self.path_received()
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if path not in self.server.collections:
            self.reply(404, b"missing collection")
            return
        document = XML.Element("{DAV:}multistatus")
        for candidate in sorted(self.server.collections | self.server.files.keys()):
            if not candidate.startswith(path) or "/" in candidate[len(path):].removesuffix("/"):
                continue
            response = XML.SubElement(document, "{DAV:}response")
            XML.SubElement(response, "{DAV:}href").text = quote(candidate, safe="/")
            propstat = XML.SubElement(response, "{DAV:}propstat")
            properties = XML.SubElement(propstat, "{DAV:}prop")
            resource = XML.SubElement(properties, "{DAV:}resourcetype")
            if candidate in self.server.collections:
                XML.SubElement(resource, "{DAV:}collection")
            else:
                payload = self.server.files[candidate]
                XML.SubElement(properties, "{DAV:}getcontentlength").text = str(len(payload))
                XML.SubElement(properties, "{DAV:}getetag").text = version(payload)
            XML.SubElement(propstat, "{DAV:}status").text = "HTTP/1.1 200 OK"
        self.reply(207, XML.tostring(document))

    def do_MKCOL(self):
        path = self.path_received()
        parent = path.removesuffix("/").rsplit("/", 1)[0] + "/"
        if path in self.server.collections:
            self.reply(405)
        elif parent not in self.server.collections:
            self.reply(409)
        else:
            self.server.collections.add(path)
            self.reply(201)

    def do_MOVE(self):
        path = self.path_received()
        destination = urlsplit(self.headers.get("Destination", ""))
        target = unquote(destination.path)
        if (destination.scheme != "http" or destination.netloc != self.headers.get("Host")
                or not target.startswith(ROOT) or self.headers.get("Overwrite") != "F"):
            self.reply(403)
            return
        parent = target.rsplit("/", 1)[0] + "/"
        if path not in self.server.files:
            self.reply(404)
        elif parent not in self.server.collections:
            self.reply(409)
        elif version(self.server.files[path]) != self.headers.get("If-Match") or target in self.server.files:
            self.reply(412)
        else:
            self.server.files[target] = self.server.files.pop(path)
            self.reply(201)

    def do_DELETE(self):
        self.path_received()
        self.reply(405)


class WebDAVTrashTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        self.server.collections = {ROOT}
        self.server.files = {PHOTO: EXAMPLE}
        self.server.requests = []
        self.worker = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.worker.start()
        self.profile = {"url": f"http://127.0.0.1:{self.server.server_port}{ROOT}", "fixture": True}
        self.cloud = WebDAV(self.profile)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join()

    def test_move_restore_after_new_connection_preserves_bytes_and_never_uses_delete(self):
        self.assertEqual(self.cloud.trash_page(0)["files"], [])
        photo = self.cloud.entries()[0]
        # A file moved over 30 days ago is still available in the archive.
        with patch("webdav.time.time_ns", return_value=1700000000000 * 1_000_000):
            self.assertEqual(self.cloud.move_to_trash([photo]), {"moved": [photo["name"]], "failure": None})
        self.assertNotIn(PHOTO, self.server.files)
        self.assertEqual(self.cloud.entries(), [])

        fresh = WebDAV(self.profile)
        saved, = fresh.trash_page(0)["files"]
        expected = f'{TRASH}{saved["id"]}/{photo["name"]}'
        self.assertEqual(saved["name"], photo["name"])
        self.assertEqual(saved["movedAt"], 1700000000000)
        self.assertEqual(self.server.files, {expected: EXAMPLE})
        self.server.files[PHOTO] = b"new file"
        with self.assertRaises(WorkError):
            fresh.restore_from_trash(saved["id"], saved["name"], saved["etag"])
        self.assertEqual(self.server.files, {PHOTO: b"new file", expected: EXAMPLE})
        self.server.files[ROOT + "renamed.jpg"] = self.server.files.pop(PHOTO)
        fresh.restore_from_trash(saved["id"], saved["name"], saved["etag"])
        self.assertEqual(self.server.files[PHOTO], EXAMPLE)
        self.assertEqual(fresh.trash_page(0)["files"], [])
        self.assertEqual({method for method, *_ in self.server.requests}, {"PROPFIND", "MKCOL", "MOVE"})

    def test_stale_selection_keeps_source_file(self):
        photo = self.cloud.entries()[0]
        self.server.files[PHOTO] = b"changed outside ANOS"
        result = self.cloud.move_to_trash([photo])
        self.assertEqual(result["moved"], [])
        self.assertIn("изменилась", result["failure"])
        self.assertEqual(self.server.files, {PHOTO: b"changed outside ANOS"})
        self.assertEqual(self.cloud.trash_page(0)["files"], [])

    def test_invalid_paths_or_weak_etags_cannot_trigger_requests(self):
        for item in ({"name": "../outside.jpg", "etag": '"known"'},
                     {"name": "photo.jpg", "etag": 'W/"weak"'}):
            with self.assertRaises(WorkError):
                self.cloud.move_to_trash([item])
        with self.assertRaises(WorkError):
            self.cloud.restore_from_trash("..", "photo.jpg", '"known"')
        self.assertEqual(self.server.requests, [])


if __name__ == "__main__":
    unittest.main()
