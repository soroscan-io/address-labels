"""Checks labels.json.

  python3 check.py          the list itself, without the network
  python3 check.py sources  also whether every source still proves its name
"""

import base64
import binascii
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

LIST = Path(__file__).parent / "labels.json"
REPO = "https://github.com/soroscan-io/address-labels"
HORIZON = "https://horizon.stellar.org"

KINDS = ["exchange", "foundation", "issuer", "protocol", "service"]

VERSION_BYTES = {"G": 6 << 3, "C": 2 << 3}


def is_address(text):
  """True for an account (G...) or a contract (C...) with a right checksum."""
  if not isinstance(text, str) or not re.fullmatch(r"[GC][A-Z2-7]{55}", text):
    return False
  raw = base64.b32decode(text)
  checksum = int.from_bytes(raw[-2:], "little")
  return raw[0] == VERSION_BYTES[text[0]] and binascii.crc_hqx(raw[:-2], 0) == checksum


def matches(pattern):
  return lambda value: isinstance(value, str) and re.fullmatch(pattern, value) is not None


ADDRESS = (is_address, "is not a Stellar address, or has a typo in it")

# for each field, what makes it right and what to say when it is not
RULES = {
  "names": {
    "address": ADDRESS,
    "name": (
      matches(r"[A-Za-z0-9][A-Za-z0-9 .,&()+:'/-]{1,39}"),
      "has to be 2 to 40 plain characters",
    ),
    "kind": (KINDS.__contains__, f"has to be one of: {', '.join(KINDS)}"),
    "source": (
      matches(r"https://[a-z0-9.-]+\.[a-z]{2,}/[!-~]*"),
      "has to be an https link to the page that proves the name",
    ),
  },
  "reports": {
    "address": ADDRESS,
    "note": (
      matches(r"[A-Z][ -~]{9,198}\."),
      "has to say what happened in plain words, at most 200 characters, and end with a period",
    ),
    "source": (
      matches(re.escape(REPO) + r"/issues/[1-9][0-9]*"),
      f"has to be the issue with the evidence, such as {REPO}/issues/1",
    ),
  },
}


def problems_in(labels):
  """Everything that is wrong with the list, in words for whoever wrote it."""
  if not isinstance(labels, dict) or list(labels) != list(RULES):
    return [f"the list needs exactly these parts, in this order: {', '.join(RULES)}"]
  problems = []
  for part, rules in RULES.items():
    seen = set()
    for position, entry in enumerate(labels[part], start=1):
      where = f"{part}, entry {position}"
      if not isinstance(entry, dict) or set(entry) != set(rules):
        problems.append(f"{where}: needs exactly these fields: {', '.join(rules)}")
        continue
      problems += [
        f"{where}: {field} {entry[field]!r} {advice}"
        for field, (is_right, advice) in rules.items()
        if not is_right(entry[field])
      ]
      if str(entry["address"]) in seen:
        problems.append(f"{where}: {entry['address']} is in the list twice")
      seen.add(str(entry["address"]))
  return problems


@cache
def fetch(url):
  request = Request(url, headers={"User-Agent": "Mozilla/5.0 (soroscan-io/address-labels)"})
  with urlopen(request, timeout=20) as response:
    return response.read(5_000_000)


def why_unproven(entry, get=fetch):
  """
  What is missing from the proof of a name, or None when it holds. A website
  has to show the address. A stellar.toml can also list somebody else's token,
  so there the account has to name the domain as well.
  """
  address, source = entry["address"], entry["source"]
  try:
    if address.encode() not in get(source):
      return "does not show the address"
    if not source.endswith("/.well-known/stellar.toml"):
      return None
    domain = urlsplit(source).hostname
    named = json.loads(get(f"{HORIZON}/accounts/{address}")).get("home_domain")
    return None if named == domain else f"is not named by the account, {named} is"
  except (OSError, ValueError) as error:
    return f"could not be read: {error}"


def main(arguments):
  labels = json.loads(LIST.read_text())
  problems = problems_in(labels)
  for problem in problems:
    print(f"::error file={LIST.name}::{problem}")
  if problems:
    return 1
  print(", ".join(f"{len(entries)} {part}" for part, entries in labels.items()))
  if arguments == ["sources"]:
    # some websites turn programs away, so an unread page is not an error
    with ThreadPoolExecutor(4) as pool:
      for entry, reason in zip(labels["names"], pool.map(why_unproven, labels["names"])):
        if reason is not None:
          print(f"::warning file={LIST.name}::{entry['name']}: {entry['source']} {reason}")
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
