"""Checks the files of the list.

  python3 tools/check.py                    all of them, without the network
  python3 tools/check.py sources            also whether every proof still holds
  python3 tools/check.py sources FILE ...   the same, only for the proofs in these files
"""

import base64
import binascii
import hashlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).parents[1]
REPO = "https://github.com/soroscan-io/directory"
HORIZON = "https://horizon.stellar.org"
FUND = "https://communityfund.stellar.org/project/"
NETWORK_ID = hashlib.sha256(b"Public Global Stellar Network ; September 2015").digest()

KINDS = [
  "app",
  "bridge",
  "defi",
  "exchange",
  "foundation",
  "game",
  "oracle",
  "payments",
  "rwa",
  "service",
  "stablecoin",
  "tool",
  "wallet",
]
TAGS = [
  "bridge",
  "do-not-use",
  "factory",
  "governance",
  "issuer",
  "market",
  "memo-required",
  "old",
  "oracle",
  "pool",
  "router",
  "staking",
  "strategy",
  "token",
  "treasury",
  "vault",
]

# how the Stellar Community Fund itself writes the kinds of its awards
PROGRAMS = {
  "scf-build": "Build",
  "scf-legacy": "Legacy",
  "scf-liquidity": "Liquidity Award",
  "scf-public-goods": "Public Goods Award",
}

# many people have a website below these names, so a report needs the full name of the one
SHARED_HOSTS = [
  "blogspot.com",
  "carrd.co",
  "firebaseapp.com",
  "framer.app",
  "gitbook.io",
  "github.io",
  "herokuapp.com",
  "netlify.app",
  "notion.site",
  "onrender.com",
  "pages.dev",
  "sites.google.com",
  "vercel.app",
  "web.app",
  "webflow.io",
  "weebly.com",
  "wixsite.com",
  "wordpress.com",
  "workers.dev",
]

VERSION_BYTES = {"G": 6 << 3, "C": 2 << 3}


def is_address(text):
  """True for an account (G...) or a contract (C...) with a right checksum."""
  if not isinstance(text, str) or not re.fullmatch(r"[GC][A-Z2-7]{55}", text):
    return False
  raw = base64.b32decode(text)
  checksum = int.from_bytes(raw[-2:], "little")
  return raw[0] == VERSION_BYTES[text[0]] and binascii.crc_hqx(raw[:-2], 0) == checksum


def is_token(text):
  code, _, issuer = str(text).partition("-")
  return re.fullmatch(r"[A-Za-z0-9]{1,12}", code) is not None and issuer[:1] == "G" and is_address(issuer)


def contract_of(token):
  """The address of the contract that the network keeps for a token."""
  code, _, issuer = token.partition("-")
  kind, size = (1, 4) if len(code) <= 4 else (2, 12)
  asset = bytes([0, 0, 0, kind]) + code.encode().ljust(size, b"\0") + bytes(4) + base64.b32decode(issuer)[1:33]
  digest = hashlib.sha256(b"\0\0\0\x08" + NETWORK_ID + b"\0\0\0\x01" + asset).digest()
  raw = bytes([VERSION_BYTES["C"]]) + digest
  return base64.b32encode(raw + binascii.crc_hqx(raw, 0).to_bytes(2, "little")).decode()


def matches(pattern):
  return lambda value: isinstance(value, str) and re.fullmatch(pattern, value) is not None


def one_of(words):
  return words.__contains__, f"has to be one of: {', '.join(words)}"


def each_once(is_right):
  def is_right_list(value):
    return isinstance(value, list) and value != [] and all(map(is_right, value)) and len(set(value)) == len(value)

  return is_right_list


def is_filled(value):
  return isinstance(value, list) and value != []


ADDRESS = (is_address, "is not a Stellar address, or has a typo in it")
ADDRESSES = (is_filled, "has to be a list with at least one address")
DOMAIN = (
  matches(r"(?=.{1,253}$)(?!www\..+\.)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,63}|xn--[a-z0-9-]{0,58}[a-z0-9])"),
  "has to be the plain name of a website in small letters, such as example.com, without https://, www. or a path",
)
DOMAINS = (is_filled, "has to be a list with at least one website")
NAME = (
  matches(r"[A-Za-z0-9][A-Za-z0-9 .,&()+:'/-]{1,39}"),
  "has to be 2 to 40 plain characters",
)
# the lists that wallets read allow no longer names, and no signs such as & or brackets
TOKEN_NAME = (
  matches(r"(?=.{1,30}$)[A-Za-z0-9][A-Za-z0-9.,:/-]*( [A-Za-z0-9.,:/-]+)*"),
  "has to be at most 30 characters: letters, digits, . , : / - and single spaces between words",
)
LINK = (matches(r"https://[a-z0-9.-]+\.[a-z]{2,}(/[!-~]*)?"), "has to be an https link")
NOTE = (
  matches(r"[A-Z][ -~]{9,198}\."),
  "has to say what happened in plain words, at most 200 characters, and end with a period",
)

# for each field, what makes it right and what to say when it is not
PROJECT = {
  "name": NAME,
  "kind": one_of(KINDS),
  "about": (
    matches(r"[A-Z0-9][ -~]{9,108}\."),
    "has to say what it offers in one plain sentence, at most 110 characters, and end with a period",
  ),
  "website": LINK,
  "docs": LINK,
  "source_code": LINK,
  "tokens": (is_filled, "has to be a list with at least one token"),
  "addresses": ADDRESSES,
  "funding": (is_filled, "has to be a list with at least one award"),
  "gone": (lambda value: value is True, "has to be true, or be left out for a project that can be used"),
}
AWARD = {
  "program": one_of(list(PROGRAMS)),
  "round": (matches(r"#[1-9][0-9]*|Q[1-4] 20[0-9]{2}"), "has to be a round such as #44 or Q4 2026"),
  "source": (
    matches(re.escape(FUND) + r"[a-z0-9]+(-[a-z0-9]+)*"),
    f"has to be the page of the project at the fund, {FUND}NAME",
  ),
}
TOKEN = {"token": (is_token, "has to be a token such as USDC-G..."), "name": TOKEN_NAME}
NAMED = {
  "address": ADDRESS,
  "name": NAME,
  "tags": (each_once(TAGS.__contains__), f"has to be a list of these, each one once: {', '.join(TAGS)}"),
  "source": (
    matches(r"https://[a-z0-9.-]+\.[a-z]{2,}/[!-~]*"),
    "has to be an https link to the page that proves the name",
  ),
  "transaction": (matches(r"[0-9a-f]{64}"), "has to be the hash of a transaction, 64 small letters and digits"),
}
CASE = {"addresses": ADDRESSES, "domains": DOMAINS}
REPORTED = {"address": ADDRESS, "note": NOTE}
REPORTED_DOMAIN = {"domain": DOMAIN, "note": NOTE}
OPTIONAL = {"website", "docs", "source_code", "tokens", "tags", "transaction", "funding", "gone"}

# for each file, the fields it has and the fields of the entries in its lists
SHAPES = {
  r"projects/(?=[^/]{2,40}\.json$)[a-z0-9]+(-[a-z0-9]+)*\.json": (
    PROJECT,
    {"tokens": TOKEN, "addresses": NAMED, "funding": AWARD},
  ),
  r"network\.json": ({"addresses": ADDRESSES}, {"addresses": NAMED}),
  r"reports/[1-9][0-9]*\.json": (CASE, {"addresses": REPORTED, "domains": REPORTED_DOMAIN}),
}


def read(folder=ROOT):
  """What stands in each file of the list, or the error of a file that is not JSON."""
  projects = sorted(folder.glob("projects/[!.]*"))
  reports = sorted(folder.glob("reports/[!.]*"), key=lambda path: (len(path.name), path.name))
  files = {}
  for path in [*projects, folder / "network.json", *reports]:
    name = path.relative_to(folder).as_posix()
    try:
      files[name] = json.loads(path.read_text())
    except ValueError as error:
      files[name] = error
  return files


def problems_with(entry, rules):
  """What is wrong with the fields of one entry."""
  needed = [field for field in rules if field not in OPTIONAL]
  if not isinstance(entry, dict) or not set(needed) <= set(entry) <= set(rules):
    more = [field for field in rules if field in OPTIONAL]
    return [f"needs exactly these fields: {', '.join(needed)}{', and can have: ' + ', '.join(more) if more else ''}"]
  return [
    f"{field} {entry[field]!r} {advice}"
    for field, (is_right, advice) in rules.items()
    if field in entry and not is_right(entry[field])
  ]


def in_wallets(name, owner):
  """A name as wallets take it: one below 5 characters is followed by whose it is."""
  return name if len(name) >= 5 else f"{name}, {owner}"


def organization_of(project):
  """The name of a project as wallets take it."""
  website = urlsplit(project.get("website", "")).hostname or ""
  return in_wallets(project["name"], website.removeprefix("www."))


def problems_with_tokens(project):
  """What is wrong with the tokens of a project together, and with the names that wallets would show."""
  tokens = project["tokens"]
  issuers = {entry["address"] for entry in project.get("addresses", []) if "issuer" in entry.get("tags", [])}
  problems = [
    f"tokens: the issuer of {entry['token']} is not one of the addresses with the tag issuer"
    for entry in tokens
    if entry["token"].partition("-")[2] not in issuers
  ]
  for field in TOKEN:
    times = Counter(entry[field] for entry in tokens)
    problems += [f"tokens: the {field} {value} stands there {count} times" for value, count in times.items() if count > 1]
  is_right, advice = TOKEN_NAME
  shown = [organization_of(project), *(in_wallets(entry["name"], project["name"]) for entry in tokens)]
  return problems + [
    f"wallets would show {name!r}, which {advice}; one below 5 characters is followed by its project or its website"
    for name in shown
    if not is_right(name)
  ]


def problems_in(name, content):
  """Everything that is wrong with one file, in words for whoever wrote it."""
  shape = next((shape for pattern, shape in SHAPES.items() if re.fullmatch(pattern, name)), None)
  if shape is None:
    return ["has to be projects/ID.json with small letters, digits and single hyphens, or reports/ISSUE.json"]
  if isinstance(content, ValueError):
    return [f"is not JSON: {content}"]
  rules, lists = shape
  if rules is CASE:
    given = set(content) if isinstance(content, dict) else set()
    if not given or not given <= set(CASE):
      return ["needs addresses, domains or both, and no other field"]
    rules = {field: rule for field, rule in CASE.items() if field in given}
  if rules is PROJECT and isinstance(content, dict) and "addresses" not in content:
    if "funding" not in content:
      return ["needs addresses, or the funding that shows it is real when none is known"]
    rules = {field: rule for field, rule in PROJECT.items() if field != "addresses"}
  problems = problems_with(content, rules)
  if problems:
    return problems
  for field, rules_of_entry in lists.items():
    for position, entry in enumerate(content.get(field, []), start=1):
      problems += [f"{field}, entry {position}: {problem}" for problem in problems_with(entry, rules_of_entry)]
  if problems:
    return problems
  if "gone" in content and "website" in content:
    problems.append("website: has to be left out for a project that is gone, because its name can end up with a thief")
  awards = Counter((award["program"], award["round"]) for award in content.get("funding", []))
  problems += [f"funding: {' '.join(award)} stands there {count} times" for award, count in awards.items() if count > 1]
  return problems + (problems_with_tokens(content) if "tokens" in content else [])


def read_logos(folder=ROOT):
  return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.glob("logos/[!.]*"))}


def problems_with_logo(name, data, files):
  """
  Everything that is wrong with one logo. All have the same size and no
  transparent parts, so that they stand in a row and can be seen on any page.
  """
  owner, dot, form = name.removeprefix("logos/").rpartition(".")
  tokens = [entry["token"] for content in files.values() for entry in content.get("tokens", [])]
  if form != "png" or (f"projects/{owner}.json" not in files and owner not in tokens):
    return ["has to be logos/ID.png with the ID of a project, or logos/TOKEN.png with one of its tokens"]
  if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
    return ["is not a PNG"]
  problems = []
  width, height, color = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"), data[25]
  if (width, height) != (256, 256):
    problems.append(f"has {width} x {height} pixels and not 256 x 256")
  if color in (4, 6) or b"tRNS" in data:
    problems.append("has transparent parts and needs a background of its own")
  if len(data) > 100_000:
    problems.append(f"has {len(data)} bytes, more than 100000")
  return problems


def covers(domain, host):
  """A domain stands for itself and for everything below it."""
  return f".{host}".endswith(f".{domain}")


def hosts_in(content):
  """The websites that a file of names leads to."""
  links = [content[field] for field in ("website", "docs", "source_code") if field in content]
  links += [entry["source"] for field in ("addresses", "funding") for entry in content.get(field, [])]
  return [urlsplit(link).hostname for link in links]


def problems_with_domains(files):
  """The reported domains that stand in two places, or that would warn about a website nobody reported."""
  spared = {host: "where many people have websites of their own" for host in SHARED_HOSTS}
  for name, content in files.items():
    if not name.startswith("reports/"):
      spared.update((host, f"which stands in {name}") for host in hosts_in(content))
  seen = {}
  problems = []
  for name, content in files.items():
    for domain in [entry["domain"] for entry in content.get("domains", [])]:
      problems += [(name, f"{domain} covers {host}, {reason}") for host, reason in spared.items() if covers(domain, host)]
      problems += [
        (name, f"{domain}: {other} already stands in {place}, and a domain covers everything below it")
        for other, place in seen.items()
        if covers(domain, other) or covers(other, domain)
      ]
      seen[domain] = name
  return problems


def problems_between(files):
  """What is wrong with the files together: an entry stands in two places, or a report covers too much."""
  seen = {}
  problems = []
  for name, content in files.items():
    for entry in content.get("addresses", []):
      place = (name.startswith("reports/"), entry["address"])
      if place in seen:
        problems.append((name, f"{entry['address']} already stands in {seen[place]}"))
      seen[place] = name
  return problems + problems_with_domains(files)


def issue_of(name):
  """The page with the evidence for a file of reports."""
  return f"{REPO}/issues/{Path(name).stem}"


@cache
def fetch(url):
  request = Request(url, headers={"User-Agent": "Mozilla/5.0 (soroscan-io/directory)"})
  with urlopen(request, timeout=20) as response:
    return response.read(5_000_000)


def why_unproven(entry, website=None, get=fetch):
  """
  What is missing from the proof of a name, or None when it holds. A website
  has to show the address. A stellar.toml can also list somebody else's token,
  so there the account has to name the domain as well. A contract can name
  none, so for one the file has to lie on the website of the project. A page
  can show a transaction instead, in which the address pays.
  """
  address, source = entry["address"], entry["source"]
  if "transaction" in entry:
    return why_not_paid(address, entry["transaction"], source, get)
  # an address has no small letters, so a page that writes it in them still shows this one
  if address.encode() not in get(source).upper():
    return f"{source} does not show the address"
  if not source.endswith("/.well-known/stellar.toml"):
    return None
  domain = urlsplit(source).hostname
  if address.startswith("C"):
    own = urlsplit(website or "").hostname
    is_own = own is not None and covers(own.removeprefix("www."), domain)
    return None if is_own else f"{source} is not on the website of the project"
  named = json.loads(get(f"{HORIZON}/accounts/{address}")).get("home_domain")
  return None if named == domain else f"the account names the domain {named} and not {domain}"


def why_not_paid(address, transaction, source, get=fetch):
  """What is missing when a page should show a transaction in which an address pays, or None when nothing is."""
  if transaction.encode() not in get(source):
    return f"{source} does not show the transaction"
  operations = json.loads(get(f"{HORIZON}/transactions/{transaction}/operations?limit=200"))["_embedded"]["records"]
  # tokens leave an address only after it agreed
  payers = {
    change.get("from")
    for operation in operations
    if operation["transaction_successful"]
    for change in operation.get("asset_balance_changes") or []
    if change["type"] == "transfer"
  }
  return None if address in payers else f"the address does not pay in the transaction {transaction}"


def why_unshown(domain, source, get=fetch):
  """What is missing when a page does not show a website by its whole name, or None when it does."""
  name = rf"(?<![\w.-])(www\.)?{re.escape(domain)}(?![\w-]|\.\w)"
  is_there = re.search(name, get(source).decode(errors="replace"), re.IGNORECASE)
  return None if is_there else f"{source} does not show the website"


def is_shown(token, page):
  """Whether a page shows the code of a token right before its issuer, which no other token has together."""
  code, _, issuer = token.partition("-")
  text = " ".join(re.sub(r"<[^>]*>", " ", page).split())
  return re.search(rf"\b{code}\b\W{{0,20}}{issuer}", text) is not None


def why_not_listed(token, sources, get=fetch):
  """
  Why a token is not proven to be one of the project, or None when it is. Its
  contract is one of the proven addresses, the domain of its issuer lists it,
  or the page that proves the issuer shows its code there.
  """
  if contract_of(token) in sources:
    return None
  code, _, issuer = token.partition("-")
  domain = json.loads(get(f"{HORIZON}/accounts/{issuer}")).get("home_domain")
  reason = "its issuer names no domain that could list it"
  if domain is not None:
    page = f"https://{domain}/.well-known/stellar.toml"
    listed = get(page).decode(errors="replace").split("[[CURRENCIES]]")[1:]
    if any(issuer in entry and re.search(rf"""["']{code}["']""", entry) for entry in listed):
      return None
    reason = f"{page} does not list it"
  if is_shown(token, get(sources[issuer]).decode(errors="replace")):
    return None
  return f"{reason}, and the project shows neither its contract nor its code with its issuer"


def round_of(name):
  """The round of an award in one form: the fund writes #44, Q4 '26 and '24 Q1."""
  number, quarter, year = (re.search(pattern, name) for pattern in (r"#[0-9]+", r"Q[1-4]", r"(?<=')[0-9]{2}"))
  if number:
    return number[0]
  return f"{quarter[0]} 20{year[0]}" if quarter and year else None


def awards_on(page):
  """The awards that the page of a project at the fund shows as decided, each as its program and round."""
  parts = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page)
  text = "".join(map(json.loads, parts))
  start = text.find('{"project":{"id":')
  if start == -1:
    raise ValueError("the page has no project in it")
  project = json.JSONDecoder().raw_decode(text, start)[0]["project"]
  return {
    (program, round_of(award["roundName"] or ""))
    for award in project["submissions"]
    for program, words in PROGRAMS.items()
    if words in award["awardType"] and award["status"].startswith("Awarded")
  }


def why_not_awarded(award, get=fetch):
  """What is missing when a page of the fund should show an award, or None when nothing is."""
  is_there = (award["program"], award["round"]) in awards_on(get(award["source"]).decode(errors="replace"))
  return None if is_there else f"{award['source']} does not show the award"


def look_up(name, content, get=fetch):
  """
  What the network says about the proofs of a file: an error when one is gone,
  a warning when it could not be read, because some websites turn programs away.
  """
  entries = content.get("addresses", [])
  if name.startswith("reports/"):
    entries = [{"name": entry["address"], "address": entry["address"], "source": issue_of(name)} for entry in entries]
  sources = {entry["address"]: entry["source"] for entry in entries}
  claims = [(entry["name"], why_unproven, (entry, content.get("website"))) for entry in entries]
  claims += [(entry["token"], why_not_listed, (entry["token"], sources)) for entry in content.get("tokens", [])]
  claims += [(entry["domain"], why_unshown, (entry["domain"], issue_of(name))) for entry in content.get("domains", [])]
  claims += [(f"{award['program']} {award['round']}", why_not_awarded, (award,)) for award in content.get("funding", [])]
  for claim, why_wrong, facts in claims:
    try:
      reason = why_wrong(*facts, get)
    except (OSError, ValueError) as error:
      is_gone = isinstance(error, HTTPError) and error.code in (404, 410)
      yield "error" if is_gone else "warning", name, f"{claim}: a page could not be read: {error}"
      continue
    if reason is not None:
      yield "error", name, f"{claim}: {reason}"


def main(arguments):
  files = read()
  problems = [(name, problem) for name, content in files.items() for problem in problems_in(name, content)]
  # a logo is compared with the files, so they have to be right first
  if not problems:
    problems = [(name, problem) for name, data in read_logos().items() for problem in problems_with_logo(name, data, files)]
  problems = [("error", *problem) for problem in problems or problems_between(files)]
  if not problems and arguments[:1] == ["sources"]:
    chosen = [name for name in files if name in (arguments[1:] or files)]
    with ThreadPoolExecutor(8) as pool:
      found = pool.map(lambda name: list(look_up(name, files[name])), chosen)
      problems = [problem for problems in found for problem in problems]
  for level, name, problem in problems:
    print(f"::{level} file={name}::{problem}")
  counted = Counter(name.partition("/")[0] for name in files)
  print(f"{counted['projects']} files of projects, {counted['reports']} of reports")
  return 1 if any(level == "error" for level, *_ in problems) else 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
