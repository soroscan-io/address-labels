"""Puts the files of the list together to the one that programs read.

  python3 tools/build.py FOLDER    writes labels.json and the logos into this folder
"""

import json
import sys
from pathlib import Path

import check

SITE = "https://soroscan-io.github.io/address-labels"


def kind_of(entry, project):
  """What an address is in one word, for programs that show nothing else about it."""
  if project.get("kind") in ("exchange", "foundation"):
    return project["kind"]
  if "issuer" in entry.get("tags", []):
    return "issuer"
  return "protocol" if entry["address"].startswith("C") else "service"


def build(files, logos=()):
  names, reports, domains, projects = [], [], [], []
  for name, content in files.items():
    folder, _, id = name.removesuffix(".json").rpartition("/")
    if folder == "reports":
      reports += [{**entry, "source": check.issue_of(name)} for entry in content.get("addresses", [])]
      domains += [{**entry, "source": check.issue_of(name)} for entry in content.get("domains", [])]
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
      logo = f"logos/{id}.png"
      token_logos = {token: f"{SITE}/logos/{token}.png" for token in content.get("tokens", []) if f"logos/{token}.png" in logos}
      projects.append(
        {
          "id": id,
          **{field: value for field, value in content.items() if field != "addresses"},
          **({"logo": f"{SITE}/{logo}"} if logo in logos else {}),
          **({"token_logos": token_logos} if token_logos else {}),
        }
      )
  return {"names": names, "reports": reports, "domains": domains, "projects": projects}


if __name__ == "__main__":
  folder = Path(sys.argv[1])
  (folder / "logos").mkdir(parents=True, exist_ok=True)
  logos = check.read_logos()
  for name, data in logos.items():
    (folder / name).write_bytes(data)
  (folder / "labels.json").write_text(json.dumps(build(check.read(), logos), indent=2) + "\n")
  (folder / "index.html").write_text(f'<!doctype html><meta http-equiv="refresh" content="0; url={check.REPO}">\n')
