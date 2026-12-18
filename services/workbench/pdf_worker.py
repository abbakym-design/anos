"""Merge selected pages in the offline processing namespace."""
from pathlib import Path
import sys
from pypdf import PdfReader, PdfWriter

def merge_pages(inputs, output):
    writer = PdfWriter()
    for name in inputs:
        reader = PdfReader(name, strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 40 or len(writer.pages) + len(reader.pages) > 80:
            raise ValueError("Unsupported PDF")
        for page in reader.pages:
            writer.add_page(page, excluded_keys=["/AA", "/A", "/Annots", "/Metadata", "/PieceInfo"])
    writer.write(output)
    return len(writer.pages)


if __name__ == "__main__":
    print(merge_pages(sys.argv[1:], Path("/job/result.pdf")))
