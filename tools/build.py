"""Puts the files of the list together to the one that programs read.

  python3 tools/build.py FOLDER    writes labels.json into this folder
"""

import json
import sys
from pathlib import Path

import check


def kind_of(entry, project):
  """What an address is in one word, for programs that show nothing else about it."""
  if project.get("kind") in ("exchange", "foundation"):
    return project["kind"]
  if "issuer" in entry.get("tags", []):
    return "issuer"
  return "protocol" if entry["address"].startswith("C") else "service"


def build(files):
  names, reports, projects = [], [], []
  for name, content in files.items():
    folder, _, id = name.removesuffix(".json").rpartition("/")
    if folder == "reports":
      reports += [{**entry, "source": check.issue_of(name)} for entry in content["addresses"]]
      continue
    for entry in content["addresses"]:
      belongs = {"project": id} if folder == "projects" else {}
      names.append(
        {
          "address": entry["address"],
          "name": entry["name"],
          "kind": kind_of(entry, content),
          "source": entry["source"],
          **belongs,
          **({"tags": entry["tags"]} if "tags" in entry else {}),
        }
      )
    if folder == "projects":
      projects.append({"id": id, **{field: value for field, value in content.items() if field != "addresses"}})
  return {"names": names, "reports": reports, "projects": projects}


if __name__ == "__main__":
  folder = Path(sys.argv[1])
  folder.mkdir(parents=True, exist_ok=True)
  (folder / "labels.json").write_text(json.dumps(build(check.read()), indent=2) + "\n")
  (folder / "index.html").write_text(f'<!doctype html><meta http-equiv="refresh" content="0; url={check.REPO}">\n')
