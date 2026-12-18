"""Trusted stage-4 pipeline. Inputs and outputs are isolated from the shell and agent."""

import hashlib
import http.client
import json
import os
from pathlib import Path
from xml.etree import ElementTree
import resource
import subprocess as sp
import sys
import zipfile

from webdav import MAX_FILE, MIB, WorkError, WebDAV, safe_name

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "workbench-tools"
SAFE_FORMATS = {"photos": (".jpg", ".jpeg"), "video": (".mp4",), "pdf": (".pdf",)}


def limits():
    resource.setrlimit(resource.RLIMIT_AS, (768 * MIB, 768 * MIB))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_FILE, MAX_FILE))
    resource.setrlimit(resource.RLIMIT_CPU, (32, 32))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def sandbox_prefix():
    """Снять унаследованные возможности перед bwrap.

    Киоск запускается с AmbientCapabilities=CAP_WAKE_ALARM, и bwrap
    отказывается работать («Unexpected capabilities but not setuid»),
    если процесс сохраняет их. setpriv очищает inheritable и ambient.
    """
    setpriv = "/usr/bin/setpriv"
    if os.path.exists(setpriv):
        return [setpriv, "--inh-caps=-all", "--ambient-caps=-all"]
    return []


def isolated(work, argv, pdf=False, preview=False):
    wrap = str(TOOLS / "bwrap") if (TOOLS / "bwrap").is_file() else "/usr/bin/bwrap"
    ffmpeg = TOOLS / "ffmpeg" if (TOOLS / "ffmpeg").is_file() else Path("/usr/bin/ffmpeg")
    flags = [wrap, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
             "--clearenv", "--setenv", "LANG", "C.UTF-8", "--setenv", "HOME", "/tmp",
             "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(work), "/job", "--chdir", "/job"]
    flags += ["--ro-bind", "/usr/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu", "--dir", "/lib64",
              "--ro-bind", "/lib64/ld-linux-x86-64.so.2", "/lib64/ld-linux-x86-64.so.2",
              "--symlink", "usr/lib", "/lib"]
    # Debian ставит часть библиотек (libblas и др.) через /etc/alternatives:
    # без этого каталога симлинки в песочнице висят и ffmpeg не стартует.
    flags += ["--ro-bind-try", "/etc/alternatives", "/etc/alternatives"]
    if preview:
        packaged = TOOLS / "poppler/usr/bin/pdftoppm"
        renderer = packaged if packaged.is_file() else Path("/usr/bin/pdftoppm")
        flags += ["--ro-bind", str(renderer), "/pdftoppm", "--ro-bind-try", "/etc/fonts", "/etc/fonts",
                  "--ro-bind-try", "/usr/share/fonts", "/usr/share/fonts",
                  "--ro-bind-try", "/usr/share/poppler", "/usr/share/poppler"]
        if packaged.is_file():
            flags += ["--ro-bind", str(TOOLS / "poppler/usr/lib/x86_64-linux-gnu"), "/poppler-lib",
                      "--setenv", "LD_LIBRARY_PATH", "/poppler-lib"]
        command = ["/pdftoppm", "-f", "1", "-l", "1", "-scale-to", "720", "-singlefile", "-png",
                   "result.pdf", "preview"]
    elif pdf:
        flags += ["--ro-bind", "/usr/lib/python3.13", "/usr/lib/python3.13",
                  "--ro-bind", "/usr/bin/python3.13", "/usr/bin/python3.13",
                  "--ro-bind", str(HERE / "pdf_worker.py"), "/pdf_worker.py"]
        # Системный pypdf из Debian живёт в dist-packages: без него pdf_worker
        # не импортируется и обработка падает. Пакетный каталог остаётся
        # приоритетным, если он есть в образе.
        flags += ["--ro-bind-try", "/usr/lib/python3/dist-packages",
                  "/usr/lib/python3/dist-packages"]
        if (TOOLS / "python").is_dir():
            flags += ["--ro-bind", str(TOOLS / "python"), "/packages", "--setenv", "PYTHONPATH", "/packages"]
        command = ["/usr/bin/python3.13", "-B", "/pdf_worker.py", *argv]
    else:
        flags += ["--ro-bind", str(ffmpeg), "/ffmpeg"]
        command = ["/ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-filter_threads", "1",
                   "-threads", "2", "-protocol_whitelist", "file,pipe", *argv]
    try:
        # A malformed input can emit large diagnostics. These never reach the UI or agent.
        result = sp.run(sandbox_prefix() + flags + command,
                        stdout=sp.PIPE if pdf else sp.DEVNULL,
                        stderr=sp.DEVNULL, check=True, timeout=40, preexec_fn=limits)
    except (OSError, sp.SubprocessError) as error:
        raise WorkError("Изолированная обработка файла завершилась ошибкой или по лимиту.") from error
    return result.stdout


def prepare(request, cloud, work):
    kind = request.get("kind")
    names = request.get("names")
    if (kind not in SAFE_FORMATS or not isinstance(names, list) or not 1 <= len(names) <= 8
            or any(not safe_name(name) or Path(name).suffix.lower() not in SAFE_FORMATS[kind] for name in names)
            or len(set(names)) != len(names)):
        raise WorkError("Выберите до восьми файлов одного поддерживаемого типа.")
    expected_magic = {"photos": b"\xff\xd8", "pdf": b"%PDF-"}
    unique = []
    copies = []
    hashes = {}
    transferred = 0
    for name in names:
        data = cloud.get(name)
        transferred += len(data)
        if transferred > 56 * MIB:
            raise WorkError("Общий размер выбранных файлов больше 56 МиБ.")
        valid = data.startswith(expected_magic[kind]) if kind != "video" else data[4:8] == b"ftyp"
        if not valid:
            raise WorkError("Содержимое файла не совпадает с форматом.")
        hash_value = hashlib.sha256(data).digest()
        if kind == "photos" and hash_value in hashes:
            copies.append({"name": name, "duplicateOf": hashes[hash_value]})
            continue
        hashes[hash_value] = name
        file = f"input-{len(unique) + 1}{SAFE_FORMATS[kind][0]}"
        (work / file).write_bytes(data)
        unique.append((name, file))
    if kind == "photos":
        products = []
        for i, (_, file) in enumerate(unique, 1):
            product = work / f"photo-{i}.jpg"
            isolated(work, ["-f", "mjpeg", "-max_pixels", "26000000", "-i", file, "-frames:v", "1",
                            "-vf", "scale=w='min(iw,960)':h='min(ih,960)':force_original_aspect_ratio=decrease",
                            "-map_metadata", "-1", "-c:v", "mjpeg",
                            "-threads", "1", "-f", "image2", product.name])
            products.append(product)
        manifest = {"inputs": names, "kept": [name for name, _ in unique], "byteIdenticalCopies": copies}
        output = work / "result.zip"
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in products:
                archive.write(file, file.name)
            archive.writestr("selection.json", json.dumps(manifest, ensure_ascii=False))
        details = {"photos": len(products), "duplicates": copies}
    elif kind == "video":
        selected = unique[:4]
        if len(selected) != len(unique):
            raise WorkError("Для монтажа выберите до четырёх клипов.")
        for i, (_, file) in enumerate(selected):
            isolated(work, ["-f", "mov", "-enable_drefs", "0", "-max_pixels", "20000000", "-i", file,
                            "-t", "2", "-an", "-map_metadata", "-1", "-vf",
                            "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-threads", "2",
                            f"segment-{i}.mp4"])
        (work / "segments.txt").write_text("".join(f"file 'segment-{i}.mp4'\n" for i in range(len(selected))))
        output = work / "result.mp4"
        isolated(work, ["-f", "concat", "-safe", "1", "-i", "segments.txt", "-c", "copy", "-movflags", "+faststart", output.name])
        details = {"clips": len(selected), "audio": False}
    else:
        output = work / "result.pdf"
        pages = int(isolated(work, [file for _, file in unique], pdf=True))
        details = {"pages": pages}
    size = output.stat().st_size
    if not 0 < size <= MAX_FILE:
        raise WorkError("Итоговый файл превышает лимит.")
    for file in work.iterdir():
        if file != output:
            file.unlink()
    return {"size": size, "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "extension": output.suffix, "files": len(names), **details}


def main():
    request = json.loads(sys.stdin.buffer.read(16384))
    work = Path.cwd()
    if request["operation"] == "preview-pdf":
        file = work / "result.pdf"
        if file.is_symlink() or file.stat().st_size > MAX_FILE:
            raise WorkError("Документ недоступен.")
        if hashlib.sha256(file.read_bytes()).hexdigest() != request.get("sha256"):
            raise WorkError("Документ изменился. Подготовьте его заново.")
        isolated(work, [], preview=True)
        if not 0 < (work / "preview.png").stat().st_size <= 2 * MIB:
            raise WorkError("Не удалось подготовить предпросмотр.")
        return {"ready": True}
    cloud = WebDAV(request["profile"])
    if request["operation"] == "list":
        return {"entries": cloud.entries()}
    if request["operation"] == "trash-list":
        return cloud.trash_page(request.get("offset"))
    if request["operation"] == "trash":
        return cloud.move_to_trash(request.get("files"))
    if request["operation"] == "trash-restore":
        cloud.restore_from_trash(request.get("id"), request.get("name"), request.get("etag"))
        return {"restored": True}
    if request["operation"] == "prepare":
        return prepare(request, cloud, work)
    if request["operation"] == "publish":
        name = request["name"]
        if not safe_name(name) or not name.startswith("ANOS-"):
            raise WorkError("Имя результата недопустимо.")
        file = work / ("result" + Path(name).suffix)
        if file.is_symlink() or file.stat().st_size > MAX_FILE:
            raise WorkError("Результат недоступен.")
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != request.get("sha256"):
            raise WorkError("Результат изменился. Подготовьте его заново.")
        cloud.publish(name, data)
        return {"uploaded": name}
    raise WorkError("Действие недоступно.")


if __name__ == "__main__":
    try:
        result = main()
    except WorkError as error:
        result = {"error": str(error)}
    except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException, ElementTree.ParseError):
        result = {"error": "Не удалось выполнить операцию. Проверьте папку WebDAV и формат файлов."}
    print(json.dumps(result, ensure_ascii=False))
