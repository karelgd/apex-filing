"""Build the local sidebar sprite from the pinned lucide-static npm archive."""

import argparse
import tarfile
from pathlib import Path
from xml.etree import ElementTree as ET


ICONS = (
    "layout-dashboard", "book-open", "building-2", "users-round", "folders",
    "clipboard-list", "bell", "messages-square", "users", "languages",
    "clipboard-pen-line", "user-round-check", "scale", "landmark",
    "circle-dollar-sign", "file-pen-line", "contact-round", "calendar-days",
    "user-round-plus", "chart-no-axes-combined", "chart-column-increasing",
    "tags", "gavel", "link-2", "shield-check", "file-text",
)
VERSION = "0.468.0"
NS = "http://www.w3.org/2000/svg"


def build(archive_path, output):
    ET.register_namespace("", NS)
    sprite = ET.Element(f"{{{NS}}}svg")
    with tarfile.open(archive_path, "r:gz") as archive:
        for name in ICONS:
            icon = ET.fromstring(archive.extractfile(f"package/icons/{name}.svg").read())
            symbol = ET.SubElement(sprite, f"{{{NS}}}symbol", id=f"icon-{name}", viewBox=icon.attrib["viewBox"])
            symbol.extend(list(icon))
        license_text = archive.extractfile("package/LICENSE").read()
    output.mkdir(parents=True, exist_ok=True)
    ET.indent(sprite, space="  ")
    (output / "sidebar-icons.svg").write_bytes(
        f"<!-- Lucide v{VERSION}; ISC license. See LICENSE. -->\n".encode() + ET.tostring(sprite, encoding="utf-8")
    )
    (output / "LICENSE").write_bytes(license_text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "static/vendor/lucide")
    args = parser.parse_args()
    build(args.archive, args.output)
