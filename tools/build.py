"""Puts the files of the list together to the ones that programs read.

  python3 tools/build.py FOLDER    writes labels.json, asset-list.json and the logos into this folder
"""

import json
import random
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import urlopen

import check

SITE = "https://soroscan-io.github.io/directory"
ASSET_LIST = "asset-list.json"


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
    for entry in content.get("addresses", []):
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
      token_names = {entry["token"]: entry["name"] for entry in content.get("tokens", [])}
      token_logos = {token: f"{SITE}/logos/{token}.png" for token in token_names if f"logos/{token}.png" in logos}
      fields = {**content, "tokens": list(token_names)} if token_names else content
      projects.append(
        {
          "id": id,
          **{field: value for field, value in fields.items() if field != "addresses"},
          **({"logo": f"{SITE}/{logo}"} if logo in logos else {}),
          **({"token_names": token_names} if token_names else {}),
          **({"token_logos": token_logos} if token_logos else {}),
        }
      )
  return {"names": names, "reports": reports, "domains": domains, "projects": projects}


def assets_in(labels):
  """The tokens as wallets read them, without the reported ones and those that nobody should use any more."""
  sources = {entry["address"]: entry["source"] for entry in labels["names"]}
  left_out = {entry["address"] for entry in labels["reports"]}
  left_out.update(entry["address"] for entry in labels["names"] if {"old", "do-not-use"} & set(entry.get("tags", [])))
  assets = []
  for project in labels["projects"]:
    for token, name in project.get("token_names", {}).items():
      code, _, issuer = token.partition("-")
      contract = check.contract_of(token)
      if left_out & {issuer, contract}:
        continue
      source = urlsplit(sources[issuer])
      domain = source.hostname if source.path == "/.well-known/stellar.toml" else None
      # a wallet finds the picture in the stellar.toml of the domain
      icon = project.get("token_logos", {}).get(token) or (None if domain else project.get("logo"))
      assets.append(
        {
          "code": code,
          "issuer": issuer,
          "contract": contract,
          "name": check.in_wallets(name, project["name"]),
          "org": check.organization_of(project),
          **({"domain": domain} if domain else {}),
          **({"icon": icon} if icon else {}),
          "decimals": 7,
          "comment": f"Who makes it: https://soroscan.io/project/{project['id']}",
        }
      )
  return assets


def published():
  """The asset list that is online, or None before the first one."""
  # the cache in front of the site ignores a query, and only a new spelling of the name gets past it
  name = "".join(random.choice([letter, f"%{ord(letter):02X}"]) for letter in ASSET_LIST)
  asked = time.monotonic()
  try:
    answer = urlopen(f"{SITE}/{name}", timeout=20)
  except HTTPError as error:
    answer = error
  with answer:
    age = int(answer.headers.get("Age", 0))
    if answer.status not in (200, 404) or age > time.monotonic() - asked + 1:
      raise ValueError(f"the answer has the status {answer.status} and was in a cache for {age} seconds")
    return None if answer.status == 404 else json.loads(answer.read(1_000_000))


def version_after(old, new):
  """
  The version of an asset list, from the one before it. The first number counts
  tokens that came or went, the second one other details. The description and
  the comments do not count.
  """
  if old is None:
    return "1.0"
  major, minor = map(int, old["version"].split("."))
  if {asset["contract"] for asset in old["assets"]} != {asset["contract"] for asset in new["assets"]}:
    return f"{major + 1}.0"
  before, after = (
    {**content, "version": None, "description": None, "assets": [{**asset, "comment": None} for asset in content["assets"]]}
    for content in (old, new)
  )
  return f"{major}.{minor}" if before == after else f"{major}.{minor + 1}"


def text_of(content):
  return json.dumps(content, indent=2) + "\n"


def asset_list(labels, read=published):
  """The tokens in the form that wallets read, which is SEP-42 of Stellar."""
  content = {
    "name": "Soroscan token list",
    "provider": "Soroscan",
    "description": "Tokens on Stellar, each with a public proof of who its issuer is. A token in this list is not a recommendation.",
    "version": None,
    "network": "public",
    "feedback": f"{check.REPO}/issues",
    "assets": assets_in(labels),
  }
  try:
    content["version"] = version_after(read(), content)
  except Exception as error:
    sys.exit(f"the {ASSET_LIST} that is online could not be read, and the next version depends on it: {error!r}")
  count, size = len(content["assets"]), len(text_of(content))
  if count > 1000 or size > 200_000:
    sys.exit(f"{ASSET_LIST} would have {count} tokens and {size} bytes, but wallets take at most 1000 and 200000")
  return content


if __name__ == "__main__":
  folder = Path(sys.argv[1])
  logos = check.read_logos()
  labels = build(check.read(), logos)
  texts = {"labels.json": text_of(labels), ASSET_LIST: text_of(asset_list(labels))}
  (folder / "logos").mkdir(parents=True, exist_ok=True)
  for name, data in logos.items():
    (folder / name).write_bytes(data)
  for name, text in texts.items():
    (folder / name).write_text(text)
  (folder / "index.html").write_text(f'<!doctype html><meta http-equiv="refresh" content="0; url={check.REPO}">\n')
