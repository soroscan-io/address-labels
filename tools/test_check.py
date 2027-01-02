import copy
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.response import addinfourl

import build
import check

ACCOUNT = "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"
CONTRACT = "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75"
OTHER = "CBQDHNBFBZYE4MKPWBSJOPIYLW4SFSXAXUTSXJN76GNKYVYPCKWC6QUK"
TOKEN = f"USDC-{ACCOUNT}"
COPY = "circle-bonus.example"
TOML = "https://circle.com/.well-known/stellar.toml"
PAGE = "https://circle.com/contracts"
ISSUE = "https://github.com/soroscan-io/directory/issues/12"
FUND = "https://communityfund.stellar.org/project/circle-usdc-1ab"
AWARD = {"program": "scf-build", "round": "#44", "source": FUND}
GOOD = {
  "projects/circle.json": {
    "name": "Circle",
    "kind": "stablecoin",
    "about": "Makes USDC, a token that follows the price of the US dollar.",
    "website": "https://www.circle.com",
    "tokens": [{"token": TOKEN, "name": "USD Coin"}],
    "addresses": [
      {"address": ACCOUNT, "name": "Circle", "tags": ["issuer"], "source": TOML},
      {"address": CONTRACT, "name": "USDC token", "tags": ["token"], "source": PAGE},
    ],
  },
  "network.json": {"addresses": [{"address": OTHER, "name": "XLM token", "source": "https://stellar.org/xlm"}]},
  "reports/12.json": {
    "addresses": [{"address": OTHER, "note": "Asked visitors of a copied website to sign away their money."}],
    "domains": [{"domain": COPY, "note": "Copied the website of Circle to take the money of its visitors."}],
  },
}


def problems(files):
  return [(name, problem) for name, content in files.items() for problem in check.problems_in(name, content)]


def damaged(file, /, **changes):
  files = copy.deepcopy(GOOD)
  files[file].update(changes)
  return files


def damaged_entry(file, field, /, **changes):
  files = copy.deepcopy(GOOD)
  files[file][field][0].update(changes)
  return files


def without_address(**changes):
  """A project of which no address is known, only that the fund paid for it."""
  content = {field: GOOD["projects/circle.json"][field] for field in ("name", "kind", "about", "website")}
  return {"projects/circle.json": {**content, "funding": [AWARD], **changes}}


def reported(*domains):
  return {"domains": [{"domain": domain, "note": "Took the money of its visitors."} for domain in domains]}


class TheFiles(unittest.TestCase):
  def test_the_list_is_right(self):
    files = check.read()
    self.assertEqual(problems(files), [])
    self.assertEqual(check.problems_between(files), [])

  def test_an_address_needs_a_right_checksum(self):
    for address in (ACCOUNT, CONTRACT):
      self.assertTrue(check.is_address(address))
      # one other letter anywhere is a typo
      for position in range(56):
        other = "A" if address[position] != "A" else "B"
        typo = address[:position] + other + address[position + 1 :]
        self.assertFalse(check.is_address(typo), typo)
    for text in ("", ACCOUNT[:-1], ACCOUNT.lower(), f"{ACCOUNT}\n", "C" + ACCOUNT[1:], None, 7):
      self.assertFalse(check.is_address(text), text)

  def test_every_field_of_a_project_is_checked(self):
    self.assertEqual(problems(GOOD), [])
    wrong = {
      "name": ["", "X", "Circle\u202e", "Circle\n", "<b>Circle</b>", "C" * 41, 7],
      "kind": ["DeFi", "issuer", None, ["defi"]],
      "about": ["USDC.", "Makes USDC, a digital dollar", "makes USDC, a digital dollar.", "A" * 110 + "."],
      "website": ["circle.com", "http://circle.com", "javascript:alert(1)", None],
      "docs": ["https://circle"],
      "source_code": ["https://github.com/circle fin"],
      "tokens": [[], TOKEN, {TOKEN: "USD Coin"}, None],
      "addresses": [[], ACCOUNT, None],
      "funding": [[], "scf-build", AWARD, None],
      "gone": [False, "true", 1, None],
    }
    self.assertEqual(set(wrong), set(check.PROJECT))
    for field, values in wrong.items():
      for value in values:
        with self.subTest(field=field, value=value):
          [(name, problem)] = problems(damaged("projects/circle.json", **{field: value}))
          self.assertEqual(name, "projects/circle.json")
          self.assertTrue(problem.startswith(f"{field} "), problem)

  def test_every_field_of_an_entry_is_checked(self):
    notes = ["Scam.", "It took the money of its visitors", "Took \u20ac5 from every visitor.", "A" * 201 + "."]
    names = ["", " ", " Coin", "Coin ", "USD  Coin", "Coin\n", "S&P 500", "Coin (old)", "Circle's", "A \u2022 B", "<b>", "C" * 31, 7]
    wrong = {
      ("projects/circle.json", "addresses"): {
        "address": [ACCOUNT[:-1], "circle.com"],
        "name": ["", "Circle\u202e"],
        "tags": [[], "issuer", ["Issuer"], ["issuer", "issuer"], [["issuer"]], None],
        "source": ["circle.com", "http://circle.com/", "https://circle.com", "javascript:alert(1)"],
        "transaction": ["", "A" * 64, "a" * 63, None],
      },
      ("projects/circle.json", "tokens"): {
        "token": ["USDC", f"USDC-{CONTRACT}", f"USDC-{ACCOUNT[:-1]}", f"US DC-{ACCOUNT}", ["USDC"], None],
        "name": [*names, None],
      },
      ("reports/12.json", "addresses"): {"address": [CONTRACT + "A", COPY], "note": notes},
      ("reports/12.json", "domains"): {"domain": ["https://example.com", ACCOUNT], "note": notes},
    }
    funding = {
      "program": ["Build", "", None],
      "round": ["44", "#0", "#44 ", "Q5 2026", "Q4 '26", 44],
      "source": ["https://communityfund.stellar.org/", f"{FUND}?a=1", FUND.replace("community", "comunity"), None],
    }
    self.assertEqual(set(funding), set(check.AWARD))
    for field, values in funding.items():
      for value in values:
        with self.subTest(field=field, value=value):
          [(_, problem)] = problems(without_address(funding=[{**AWARD, field: value}]))
          self.assertTrue(problem.startswith(f"funding, entry 1: {field} "), problem)
    self.assertEqual(set(wrong["projects/circle.json", "addresses"]), set(check.NAMED))
    self.assertEqual(set(wrong["projects/circle.json", "tokens"]), set(check.TOKEN))
    self.assertEqual(set(wrong["reports/12.json", "addresses"]), set(check.REPORTED))
    self.assertEqual(set(wrong["reports/12.json", "domains"]), set(check.REPORTED_DOMAIN))
    for (name, place), fields in wrong.items():
      for field, values in fields.items():
        for value in values:
          with self.subTest(name=name, place=place, field=field, value=value):
            [(where, problem)] = problems(damaged_entry(name, place, **{field: value}))
            self.assertEqual(where, name)
            self.assertTrue(problem.startswith(f"{place}, entry 1: {field} "), problem)

  def test_a_domain_is_a_plain_name_in_small_letters(self):
    is_right, _ = check.DOMAIN
    longest = ".".join(["a" * 63] * 3 + ["a" * 57, "com"])
    self.assertEqual(len(longest), 253)
    for domain in (
      "example.com",
      "pay.example.com",
      "1-2.example",
      "xn--bcher-kva.example",
      "example.xn--p1ai",
      "www.com",
      longest,
    ):
      self.assertTrue(is_right(domain), domain)
    for domain in (
      "",
      "example",
      "Example.com",
      "https://example.com",
      "//example.com",
      "example.com/pay",
      "example.com:443",
      "name@example.com",
      "example.com.",
      ".example.com",
      "example..com",
      "*.example.com",
      "www.example.com",
      "-example.com",
      "example-.com",
      "exam_ple.com",
      "exam ple.com",
      "example.com\n",
      "example.c0m",
      "192.0.2.1",
      "b\u00fccher.example",
      "a" * 64 + ".com",
      f"{longest}m",
      None,
      ["example.com"],
    ):
      self.assertFalse(is_right(domain), domain)

  def test_a_case_needs_an_address_or_a_website(self):
    case = GOOD["reports/12.json"]
    for field in case:
      self.assertEqual(check.problems_in("reports/12.json", {field: case[field]}), [])
      self.assertEqual(check.problems_between({**GOOD, "reports/12.json": {field: case[field]}}), [])
      [problem] = check.problems_in("reports/12.json", {**case, field: []})
      self.assertTrue(problem.startswith(f"{field} [] has to be a list with at least one "), problem)
    for content in ({}, [], None, COPY, {**case, "source": ISSUE}):
      self.assertEqual(
        check.problems_in("reports/12.json", content), ["needs addresses, domains or both, and no other field"]
      )

  def test_only_a_case_of_reports_has_websites(self):
    for name in ("projects/circle.json", "network.json"):
      self.assertEqual(len(problems(damaged(name, **reported("example.com")))), 1, name)

  def test_a_project_needs_an_address_or_an_award(self):
    self.assertEqual(problems(without_address()), [])
    self.assertEqual(check.problems_between(without_address()), [])
    self.assertEqual(problems(damaged("projects/circle.json", funding=[AWARD])), [])
    files = without_address()
    del files["projects/circle.json"]["funding"]
    [(_, problem)] = problems(files)
    self.assertTrue(problem.startswith("needs addresses, or the funding "), problem)
    [(_, problem)] = problems(without_address(tokens=GOOD["projects/circle.json"]["tokens"]))
    self.assertIn("is not one of the addresses with the tag issuer", problem)
    self.assertEqual(len(problems(without_address(addresses=[]))), 1)

  def test_a_project_that_is_gone_has_no_website(self):
    files = without_address(gone=True)
    [(_, problem)] = problems(files)
    self.assertTrue(problem.startswith("website: has to be left out "), problem)
    del files["projects/circle.json"]["website"]
    self.assertEqual(problems(files), [])
    [project] = build.build(files)["projects"]
    self.assertIs(project["gone"], True)

  def test_an_award_stands_there_once(self):
    others = [{**AWARD, "round": "#45"}, {**AWARD, "program": "scf-public-goods", "round": "Q4 2026"}]
    self.assertEqual(problems(without_address(funding=[AWARD, *others])), [])
    [(_, problem)] = problems(without_address(funding=[AWARD, {**AWARD, "source": f"{FUND}-2"}]))
    self.assertEqual(problem, "funding: scf-build #44 stands there 2 times")

  def test_only_some_fields_can_be_left_out(self):
    for rules, name, take in (
      (check.PROJECT, "projects/circle.json", lambda file: file),
      (check.TOKEN, "projects/circle.json", lambda file: file["tokens"][0]),
      (check.NAMED, "network.json", lambda file: file["addresses"][0]),
      (check.REPORTED, "reports/12.json", lambda file: file["addresses"][0]),
      (check.REPORTED_DOMAIN, "reports/12.json", lambda file: file["domains"][0]),
    ):
      for field in rules:
        files = copy.deepcopy(GOOD)
        take(files[name]).pop(field, None)
        with self.subTest(name=name, field=field):
          self.assertEqual(len(problems(files)), 0 if field in check.OPTIONAL else 1)

  def test_an_unknown_field_is_a_problem(self):
    self.assertEqual(len(problems(damaged("projects/circle.json", logo="circle.svg"))), 1)
    self.assertEqual(len(problems(damaged("reports/12.json", source="https://example.com/"))), 1)
    self.assertEqual(len(problems(damaged_entry("projects/circle.json", "tokens", decimals=7))), 1)
    self.assertEqual(len(problems(damaged_entry("network.json", "addresses", project="circle"))), 1)
    self.assertEqual(len(problems(damaged_entry("reports/12.json", "domains", source=ISSUE))), 1)
    self.assertEqual(len(check.problems_in("network.json", [ACCOUNT])), 1)
    self.assertEqual(len(check.problems_in("network.json", {"addresses": [ACCOUNT, {}]})), 2)

  def test_a_file_needs_a_right_name(self):
    project, report = GOOD["projects/circle.json"], GOOD["reports/12.json"]
    for name in ("circle", "blend-2", "a1", "c" * 40):
      self.assertEqual(check.problems_in(f"projects/{name}.json", project), [])
    for name in ("c", "Circle", "circle-", "-circle", "cir--cle", "circle/usdc", "circle.txt", "c" * 41, "circle inc"):
      self.assertEqual(len(check.problems_in(f"projects/{name}.json", project)), 1, name)
    for name in ("0", "012", "circle", "-1"):
      self.assertEqual(len(check.problems_in(f"reports/{name}.json", report)), 1, name)
    self.assertEqual(len(check.problems_in("projects/circle.yml", project)), 1)

  def test_a_token_needs_its_issuer(self):
    files = damaged_entry("projects/circle.json", "addresses", tags=["old"])
    self.assertEqual(
      problems(files),
      [("projects/circle.json", f"tokens: the issuer of {TOKEN} is not one of the addresses with the tag issuer")],
    )

  def test_a_token_needs_a_name(self):
    [(_, problem)] = problems(damaged("projects/circle.json", tokens=[TOKEN]))
    self.assertEqual(problem, "tokens, entry 1: needs exactly these fields: token, name")
    for name in ("X", "USDC", "U.S. Dollar", "NVIDIA - Robinhood Token", "1:1 EUR/USD, old", "C" * 30):
      self.assertEqual(problems(damaged_entry("projects/circle.json", "tokens", name=name)), [], name)

  def test_a_token_and_a_name_stand_there_once(self):
    [dollar], euro = GOOD["projects/circle.json"]["tokens"], {"token": f"EURC-{ACCOUNT}", "name": "Euro Coin"}
    self.assertEqual(problems(damaged("projects/circle.json", tokens=[dollar, euro])), [])
    for other, reason in (
      ({**euro, "token": TOKEN}, f"the token {TOKEN} stands there 2 times"),
      ({**euro, "name": "USD Coin"}, "the name USD Coin stands there 2 times"),
    ):
      found = problems(damaged("projects/circle.json", tokens=[dollar, other]))
      self.assertEqual(found, [("projects/circle.json", f"tokens: {reason}")])

  def test_wallets_can_show_the_names_of_a_token_and_its_project(self):
    kale = "https://www.kale.example/farm"
    for name, website, token, shown in (
      ("Circle", kale, "USD Coin", ("USD Coin", "Circle")),
      ("KALE", kale, "Greens", ("Greens", "KALE, kale.example")),
      ("Kales", kale, "KALE", ("KALE, Kales", "Kales")),
    ):
      files = damaged("projects/circle.json", name=name, website=website, tokens=[{"token": TOKEN, "name": token}])
      self.assertEqual(problems(files), [])
      project = files["projects/circle.json"]
      self.assertEqual((check.in_wallets(token, name), check.organization_of(project)), shown)
    for name, website, token, shown in (
      ("A & B Trust", kale, "USD Coin", "A & B Trust"),
      ("C" * 31, kale, "USD Coin", "C" * 31),
      ("KALE", f"https://{'farm.' * 5}example", "Greens", f"KALE, {'farm.' * 5}example"),
      ("C" * 26, kale, "USD", f"USD, {'C' * 26}"),
    ):
      files = damaged("projects/circle.json", name=name, website=website, tokens=[{"token": TOKEN, "name": token}])
      [(_, problem)] = problems(files)
      self.assertTrue(problem.startswith(f"wallets would show {shown!r}, which has to be "), problem)
      del files["projects/circle.json"]["tokens"]
      self.assertEqual(problems(files), [])
    files = damaged("projects/circle.json", name="KALE")
    del files["projects/circle.json"]["website"]
    [(_, problem)] = problems(files)
    self.assertTrue(problem.startswith("wallets would show 'KALE, ', which has to be "), problem)

  def test_an_address_has_one_name_and_one_report(self):
    self.assertEqual(check.problems_between(GOOD), [])
    for name in ("network.json", "reports/12.json"):
      other = {"network.json": "projects/stellar.json", "reports/12.json": "reports/13.json"}[name]
      files = {**GOOD, other: {"addresses": GOOD[name]["addresses"]}}
      self.assertEqual(check.problems_between(files), [(other, f"{OTHER} already stands in {name}")])

  def test_a_website_stands_in_one_case_only(self):
    for domain in (COPY, f"pay.{COPY}", f"a.b.{COPY}"):
      for first, second in ((COPY, domain), (domain, COPY)):
        reason = f"{second}: {first} already stands in reports/13.json, and a domain covers everything below it"
        cases = {"reports/13.json": reported(first), "reports/14.json": reported(second)}
        self.assertEqual(check.problems_between(cases), [("reports/14.json", reason)])
        self.assertEqual(check.problems_between({"reports/13.json": reported(first, second)}), [("reports/13.json", reason)])
    others = reported(f"not{COPY}", f"{COPY}.com", "bonus.example", "a.pay.example", "b.pay.example")
    self.assertEqual(check.problems_between({**GOOD, "reports/13.json": others}), [])

  def test_a_report_does_not_cover_a_website_of_a_project(self):
    links = {
      "website": "https://www.circle.com",
      "docs": "https://docs.circle.example/stellar",
      "source_code": "https://git.circle.example/stellar",
    }
    files = damaged("projects/circle.json", **links)
    files["projects/circle.json"]["addresses"][1]["source"] = "https://proofs.circle.example/"
    files["projects/circle.json"]["funding"] = [AWARD]
    for domain, host, place in (
      ("circle.com", "www.circle.com", "projects/circle.json"),
      ("docs.circle.example", "docs.circle.example", "projects/circle.json"),
      ("git.circle.example", "git.circle.example", "projects/circle.json"),
      ("proofs.circle.example", "proofs.circle.example", "projects/circle.json"),
      ("communityfund.stellar.org", "communityfund.stellar.org", "projects/circle.json"),
      ("stellar.org", "stellar.org", "network.json"),
    ):
      found = check.problems_between({"reports/13.json": reported(domain), **files})
      self.assertIn(("reports/13.json", f"{domain} covers {host}, which stands in {place}"), found)
    others = reported("old.circle.com", "notcircle.com", "circle.com.example", "circle.org")
    self.assertEqual(check.problems_between({**files, "reports/13.json": others}), [])

  def test_a_place_that_many_people_share_needs_the_full_name(self):
    for host in check.SHARED_HOSTS:
      self.assertTrue(check.DOMAIN[0](host), host)
      self.assertEqual(
        check.problems_between({"reports/13.json": reported(host)}),
        [("reports/13.json", f"{host} covers {host}, where many people have websites of their own")],
      )
      self.assertEqual(check.problems_between({"reports/13.json": reported(f"bonus.{host}")}), [])
    [(_, problem)] = check.problems_between({"reports/13.json": reported("google.com")})
    self.assertEqual(problem, "google.com covers sites.google.com, where many people have websites of their own")

  def test_the_files_are_read_in_a_fixed_order(self):
    with tempfile.TemporaryDirectory() as folder:
      for name in ("reports/10.json", "reports/9.json", "network.json", "projects/zeam.json", "projects/aquarius.json"):
        path = Path(folder) / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("{}" if name != "reports/9.json" else "{,}")
      (Path(folder) / "projects/.DS_Store").write_bytes(b"\0")
      files = check.read(Path(folder))
    self.assertEqual(
      list(files),
      ["projects/aquarius.json", "projects/zeam.json", "network.json", "reports/9.json", "reports/10.json"],
    )
    [problem] = check.problems_in("reports/9.json", files["reports/9.json"])
    self.assertIn("is not JSON: ", problem)

  def test_a_wrong_file_fails_the_run(self):
    for files, code in (
      (GOOD, 0),
      (damaged("projects/circle.json", kind="bank"), 1),
      ({**GOOD, "reports/13.json": GOOD["reports/12.json"]}, 1),
      ({**GOOD, "reports/13.json": reported("circle.com")}, 1),
    ):
      with patch.object(check, "read", lambda files=files: files), patch.object(check, "read_logos", dict), patch("builtins.print"):
        self.assertEqual(check.main([]), code)

  def test_a_wrong_file_is_named_also_when_there_are_logos(self):
    for content, reason in (
      (ValueError("no comma"), "is not JSON: no comma"),
      ({**GOOD["projects/circle.json"], "tokens": [TOKEN]}, "tokens, entry 1: needs exactly these fields: token, name"),
    ):
      files = {**GOOD, "projects/circle.json": content}
      with patch.object(check, "read", lambda files=files: files), patch("builtins.print") as printed:
        with patch.object(check, "read_logos", lambda: {"logos/circle.png": png()}):
          self.assertEqual(check.main([]), 1)
      self.assertEqual(printed.call_args_list[0].args, (f"::error file=projects/circle.json::{reason}",))

  def test_the_readme_explains_every_word(self):
    readme = (check.ROOT / "README.md").read_text()
    for words in (check.KINDS, check.TAGS, list(check.PROGRAMS)):
      explained = [word for word in re.findall(r"^\| `([a-z-]+)` \|", readme, re.MULTILINE) if word in words]
      self.assertEqual(sorted(set(explained)), words)


def png(width=256, height=256, color=2, more=b""):
  size = width.to_bytes(4, "big") + height.to_bytes(4, "big")
  return b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x0dIHDR" + size + bytes([8, color, 0, 0, 0]) + more


class TheLogos(unittest.TestCase):
  def test_the_logos_are_right(self):
    files = check.read()
    logos = check.read_logos()
    self.assertEqual({name: check.problems_with_logo(name, data, files) for name, data in logos.items()}, dict.fromkeys(logos, []))

  def test_a_logo_is_a_square_with_a_background(self):
    for data, expected in (
      (png(), []),
      (png(color=3), []),
      (png(width=512), ["has 512 x 256 pixels and not 256 x 256"]),
      (png(color=6), ["has transparent parts and needs a background of its own"]),
      (png(color=3, more=b"\0\0\0\x01tRNS\0"), ["has transparent parts and needs a background of its own"]),
      (png(more=bytes(100_000)), ["has 100029 bytes, more than 100000"]),
      (b"\xff\xd8\xff\xe0", ["is not a PNG"]),
      (b"", ["is not a PNG"]),
    ):
      self.assertEqual(check.problems_with_logo("logos/circle.png", data, GOOD), expected)

  def test_a_logo_belongs_to_a_project(self):
    for name in ("logos/kraken.png", "logos/circle.jpg", "logos/circle"):
      [problem] = check.problems_with_logo(name, png(), GOOD)
      self.assertTrue(problem.startswith("has to be logos/ID.png with the ID of a project"), problem)

  def test_a_token_can_have_a_logo_of_its_own(self):
    self.assertEqual(check.problems_with_logo(f"logos/{TOKEN}.png", png(), GOOD), [])
    for name in (f"logos/EURC-{ACCOUNT}.png", f"logos/{TOKEN}.svg", f"logos/{ACCOUNT}.png"):
      self.assertEqual(len(check.problems_with_logo(name, png(), GOOD)), 1, name)

  def test_a_wrong_logo_fails_the_run(self):
    for data, code in ((png(), 0), (png(color=6), 1)):
      with patch.object(check, "read", lambda: GOOD), patch("builtins.print"):
        with patch.object(check, "read_logos", lambda data=data: {"logos/circle.png": data}):
          self.assertEqual(check.main([]), code)


def fund_page(*awards):
  """A page of the fund, which sends its data in pieces of a text inside of scripts."""
  submissions = [{"awardType": kind, "roundName": round, "status": status} for kind, round, status in awards]
  project = json.dumps({"project": {"id": "rec1", "submissions": submissions}}, separators=(",", ":"))
  text = f'2a:["$",{project}]\n'
  middle = text.index("submissions") + 5
  pieces = [f"<script>self.__next_f.push([1,{json.dumps(piece)}])</script>" for piece in (text[:middle], text[middle:])]
  return f"<html><script>self.__next_f.push([0])</script>{''.join(pieces)}</html>"


class TheProof(unittest.TestCase):
  pages = {
    TOML: f'ACCOUNTS=["{ACCOUNT}"]\n[[CURRENCIES]]\ncode="USDC"\nissuer="{ACCOUNT}"\n',
    PAGE: f"<p>{CONTRACT}</p>",
    f"{check.HORIZON}/accounts/{ACCOUNT}": '{"home_domain": "circle.com"}',
    ISSUE: f"<p>{OTHER} and <code>{COPY}</code></p>",
  }

  def found(self, name="projects/circle.json", files=GOOD, **pages):
    known = {**self.pages, **pages.get("pages", {})}

    def get(url):
      if isinstance(known[url], Exception):
        raise known[url]
      return known[url].encode()

    return [(level, problem) for level, _, problem in check.look_up(name, files[name], get)]

  def test_files_with_their_proofs(self):
    self.assertEqual(self.found(), [])
    self.assertEqual(self.found("reports/12.json"), [])

  def test_a_page_shows_the_address(self):
    [(level, problem)] = self.found(pages={PAGE: "<p>Moved</p>"})
    self.assertEqual((level, problem), ("error", f"USDC token: {PAGE} does not show the address"))

  def test_a_page_can_show_the_address_in_small_letters(self):
    self.assertEqual(self.found(pages={PAGE: f"<p>{CONTRACT.lower()}</p>"}), [])
    [(level, _)] = self.found(pages={PAGE: f"<p>{CONTRACT.lower()[:-1]}</p>"})
    self.assertEqual(level, "error")

  def test_a_page_shows_a_transaction_in_which_the_address_pays(self):
    hash = "ab" * 32
    operations = f"{check.HORIZON}/transactions/{hash}/operations?limit=200"
    [place] = [place for place, entry in enumerate(GOOD["projects/circle.json"]["addresses"]) if entry["source"] == PAGE]
    files = copy.deepcopy(GOOD)
    files["projects/circle.json"]["addresses"][place]["transaction"] = hash

    def found(page=f'<a href="https://example.com/tx/{hash}">', worked=True, **change):
      changes = [{"type": "transfer", "from": CONTRACT, "to": OTHER, **change}]
      operation = {"transaction_successful": worked, "asset_balance_changes": changes}
      answer = json.dumps({"_embedded": {"records": [{"transaction_successful": worked}, operation]}})
      return self.found(files=files, pages={PAGE: page, operations: answer})

    self.assertEqual(found(), [])
    self.assertEqual(found(page=f"<p>{CONTRACT}</p>"), [("error", f"USDC token: {PAGE} does not show the transaction")])
    unpaid = [("error", f"USDC token: the address does not pay in the transaction {hash}")]
    for wrong in ({"from": OTHER, "to": CONTRACT}, {"type": "clawback"}, {"worked": False}):
      self.assertEqual(found(**wrong), unpaid, wrong)

  def test_an_issue_shows_the_reported_address(self):
    [(level, problem)] = self.found("reports/12.json", pages={ISSUE: f"<p>{COPY}</p>"})
    self.assertEqual((level, problem), ("error", f"{OTHER}: {ISSUE} does not show the address"))

  def test_an_issue_shows_the_reported_website_by_its_whole_name(self):
    files = {"reports/12.json": reported("example.com")}
    for text in ("example.com", "https://example.com/pay?to=1", "http://www.example.com", "At Example.com.", "`example.com`, too"):
      self.assertEqual(self.found("reports/12.json", files, pages={ISSUE: f"<p>{text}</p>"}), [], text)
    for text in (
      "Edited",
      "notexample.com",
      "not-example.com",
      "pay.example.com",
      "example.community",
      "example.com-pay.org",
      "example.com.org",
      "examplescom",
    ):
      found = self.found("reports/12.json", files, pages={ISSUE: f"<p>{text}</p>"})
      self.assertEqual(found, [("error", f"example.com: {ISSUE} does not show the website")], text)

  def test_a_page_that_is_gone_is_an_error_and_one_that_turns_programs_away_a_warning(self):
    for code, expected in ((404, "error"), (410, "error"), (403, "warning"), (503, "warning")):
      [(level, problem)] = self.found(pages={PAGE: HTTPError(PAGE, code, "No", {}, None)})
      self.assertEqual(level, expected)
      self.assertIn(f"USDC token: a page could not be read: HTTP Error {code}", problem)
    [(level, _)] = self.found(pages={PAGE: OSError("timed out")})
    self.assertEqual(level, "warning")

  def test_a_domain_and_its_account_name_each_other(self):
    account = f"{check.HORIZON}/accounts/{ACCOUNT}"
    for answer, named in (('{"home_domain": "lobstr.co"}', "lobstr.co"), ("{}", "None")):
      [(level, problem)] = self.found(pages={account: answer})
      self.assertEqual((level, problem), ("error", f"Circle: the account names the domain {named} and not circle.com"))
    [(level, _)] = self.found(pages={account: "<html>"})
    self.assertEqual(level, "warning")

  def test_a_token_has_a_proof_of_its_own(self):
    files = copy.deepcopy(GOOD)
    del files["projects/circle.json"]["addresses"][1]
    self.assertEqual(self.found(files=files), [])
    listed = self.pages[TOML]
    other = listed.replace("USDC", "EURC")
    for toml in (f'ACCOUNTS=["{ACCOUNT}"]\ncode="USDC"', other, listed.replace("USDC", "USDC2")):
      [(level, problem)] = self.found(files=files, pages={TOML: toml})
      self.assertEqual(level, "error")
      self.assertTrue(problem.startswith(f"{TOKEN}: {TOML} does not list it, and "), problem)
    self.assertEqual(self.found(files=files, pages={TOML: other + listed}), [])
    self.assertEqual(self.found(files=files, pages={TOML: listed.replace('"', "'")}), [])

  def test_a_contract_among_the_addresses_proves_its_token(self):
    self.assertEqual(check.contract_of(TOKEN), CONTRACT)
    self.assertEqual(
      check.contract_of("yUSDC-GDGTVWSM4MGS4T7Z6W4RPWOCHE2I6RDFCIFZGS3DOA63LWQTRNZNTTFF"),
      "CDOFW7HNKLUZRLFZST4EW7V3AV4JI5IHMT6BPXXSY2IEFZ4NE5TWU2P4",
    )
    self.assertEqual(self.found(pages={TOML: f'ACCOUNTS=["{ACCOUNT}"]'}), [])

  def test_a_page_that_shows_a_token_with_its_issuer_proves_it(self):
    page = "https://circle.com/usdc"
    files = copy.deepcopy(GOOD)
    files["projects/circle.json"]["addresses"][:] = [
      {"address": ACCOUNT, "name": "Circle", "tags": ["issuer"], "source": page}
    ]
    row = f"<tr>\n  <td>Stellar (<b>USDC</b>)</td>\n  <td><a href='#'>{ACCOUNT}</a></td>\n</tr>"
    for domain in ("{}", '{"home_domain": "circle.com"}'):
      known = {f"{check.HORIZON}/accounts/{ACCOUNT}": domain, TOML: f'ACCOUNTS=["{ACCOUNT}"]'}
      self.assertEqual(self.found(files=files, pages={**known, page: row}), [])
      for other in (
        ACCOUNT,
        row.replace("USDC", "EURC"),
        row.replace("USDC", "USDC2"),
        row.replace("USDC", "yUSDC"),
        f"USDC is made by several banks. Ours is {ACCOUNT}",
        f"{ACCOUNT} USDC",
      ):
        [(level, problem)] = self.found(files=files, pages={**known, page: other})
        self.assertEqual(level, "error", other)
        self.assertIn("neither its contract nor its code with its issuer", problem)

  def test_a_contract_in_a_stellar_toml_needs_one_on_the_website_of_the_project(self):
    listed = f'{self.pages[TOML]}[[CURRENCIES]]\ncode="USDC"\ncontract="{CONTRACT}"\n'
    for source, website, is_right in (
      (TOML, "https://www.circle.com", True),
      (TOML, "https://circle.com/usdc", True),
      ("https://stellar.circle.com/.well-known/stellar.toml", "https://www.circle.com", True),
      ("https://notcircle.com/.well-known/stellar.toml", "https://www.circle.com", False),
      (TOML, "https://app.circle.com", False),
      (TOML, None, False),
    ):
      files = copy.deepcopy(GOOD)
      project = files["projects/circle.json"]
      project["addresses"][1]["source"] = source
      project["website"] = website
      with self.subTest(source=source, website=website):
        found = self.found(files=files, pages={TOML: listed, source: listed})
        expected = [] if is_right else [("error", f"USDC token: {source} is not on the website of the project")]
        self.assertEqual(found, expected)

  def test_the_fund_shows_an_award_as_decided(self):
    for status, is_right in (
      ("Awarded", True),
      ("Awarded (50%)", True),
      ("Not Awarded", False),
      ("Panel Review", False),
      ("Information Collection", False),
    ):
      page = fund_page(("Build", "SCF #43", "Awarded"), ("Build", "SCF #44 ", status))
      expected = [] if is_right else [("error", f"scf-build #44: {FUND} does not show the award")]
      self.assertEqual(self.found(files=without_address(), pages={FUND: page}), expected, status)

  def test_an_award_is_of_its_own_program_and_round(self):
    for kind, name, award in (
      ("Build", "SCF #4", ("scf-build", "#4")),
      ("Legacy v5.0 Community Award", "SCF #23", ("scf-legacy", "#23")),
      ("Public Goods Award", "SCF Public Goods - Q4 '26", ("scf-public-goods", "Q4 2026")),
      ("Base Liquidity Award", "Liquidity Award - '24 Q1", ("scf-liquidity", "Q1 2024")),
    ):
      page = fund_page((kind, name, "Awarded"))
      self.assertEqual(check.awards_on(page), {award})
      self.assertTrue(check.AWARD["round"][0](award[1]))
      found = self.found(files=without_address(), pages={FUND: page})
      self.assertEqual(found, [("error", f"scf-build #44: {FUND} does not show the award")])
    page = fund_page(("Build", None, "Awarded"), ("Other", "SCF #44", "Awarded"))
    self.assertEqual(check.awards_on(page), {("scf-build", None)})

  def test_a_page_of_the_fund_that_cannot_be_read_is_a_warning(self):
    for page in ("<html>Just a moment</html>", OSError("timed out")):
      [(level, problem)] = self.found(files=without_address(), pages={FUND: page})
      self.assertEqual(level, "warning")
      self.assertIn("scf-build #44: a page could not be read: ", problem)
    [(level, _)] = self.found(files=without_address(), pages={FUND: HTTPError(FUND, 404, "No", {}, None)})
    self.assertEqual(level, "error")

  def test_a_missing_proof_fails_the_run(self):
    for page, code in ((f"{ACCOUNT} {CONTRACT} {OTHER} {COPY}", 0), ("Moved", 1)):
      answers = {**self.pages, PAGE: page, "https://stellar.org/xlm": page, ISSUE: page}
      with patch.object(check, "read", lambda: GOOD), patch.object(check, "read_logos", dict), patch("builtins.print"):
        with patch.object(check, "look_up", lambda name, content, look_up=check.look_up: look_up(name, content, lambda url: answers[url].encode())):
          self.assertEqual(check.main(["sources"]), code)
          self.assertEqual(check.main(["sources", "reports/12.json"]), code)
          self.assertEqual(check.main(["sources", "network.json"]), code)


class ThePublishedFile(unittest.TestCase):
  def test_it_holds_what_the_files_say(self):
    self.assertEqual(
      build.build(GOOD),
      {
        "names": [
          {"address": ACCOUNT, "name": "Circle", "kind": "issuer", "source": TOML, "project": "circle", "tags": ["issuer"]},
          {"address": CONTRACT, "name": "USDC token", "kind": "protocol", "source": PAGE, "project": "circle", "tags": ["token"]},
          {"address": OTHER, "name": "XLM token", "kind": "protocol", "source": "https://stellar.org/xlm"},
        ],
        "reports": [
          {
            "address": OTHER,
            "note": "Asked visitors of a copied website to sign away their money.",
            "source": ISSUE,
          }
        ],
        "domains": [
          {"domain": COPY, "note": "Copied the website of Circle to take the money of its visitors.", "source": ISSUE}
        ],
        "projects": [
          {
            "id": "circle",
            "name": "Circle",
            "kind": "stablecoin",
            "about": "Makes USDC, a token that follows the price of the US dollar.",
            "website": "https://www.circle.com",
            "tokens": [TOKEN],
            "token_names": {TOKEN: "USD Coin"},
          }
        ],
      },
    )

  def test_a_project_without_an_address_keeps_its_funding(self):
    built = build.build(without_address())
    self.assertEqual(built["names"], [])
    self.assertEqual(built["projects"], [{"id": "circle", **without_address()["projects/circle.json"]}])
    self.assertEqual(build.assets_in(built), [])

  def test_a_case_can_have_only_one_of_the_lists(self):
    case = GOOD["reports/12.json"]
    for field, empty in (("addresses", "domains"), ("domains", "reports")):
      built = build.build({"reports/12.json": {field: case[field]}})
      self.assertEqual(built[empty], [])
      self.assertEqual(sum(map(len, built.values())), 1)

  def test_a_project_leads_to_its_logo(self):
    [project] = build.build(GOOD, {"logos/circle.png": png()})["projects"]
    self.assertEqual(project["logo"], "https://soroscan-io.github.io/directory/logos/circle.png")
    [project] = build.build(GOOD, {"logos/kraken.png": png()})["projects"]
    self.assertNotIn("logo", project)
    self.assertNotIn("token_logos", project)

  def test_a_token_leads_to_its_own_logo(self):
    [project] = build.build(GOOD, {"logos/circle.png": png(), f"logos/{TOKEN}.png": png()})["projects"]
    self.assertEqual(project["logo"], "https://soroscan-io.github.io/directory/logos/circle.png")
    self.assertEqual(
      project["token_logos"], {TOKEN: f"https://soroscan-io.github.io/directory/logos/{TOKEN}.png"}
    )

  def test_only_a_project_with_tokens_has_names_of_them(self):
    files = copy.deepcopy(GOOD)
    del files["projects/circle.json"]["tokens"]
    [project] = build.build(files)["projects"]
    self.assertEqual({"tokens", "token_names"} & set(project), set())

  def test_the_kind_of_a_name(self):
    account, contract = {"address": ACCOUNT}, {"address": CONTRACT}
    self.assertEqual(build.kind_of(account, {"kind": "exchange"}), "exchange")
    self.assertEqual(build.kind_of(account, {"kind": "foundation"}), "foundation")
    self.assertEqual(build.kind_of({**account, "tags": ["issuer"]}, {"kind": "wallet"}), "issuer")
    self.assertEqual(build.kind_of(account, {"kind": "wallet"}), "service")
    self.assertEqual(build.kind_of(contract, {"kind": "defi"}), "protocol")
    self.assertEqual(build.kind_of(contract, {}), "protocol")


def first_list(files=GOOD, logos=()):
  return build.asset_list(build.build(files, logos), lambda: None)


def with_tokens(count):
  tokens = [{"token": f"T{number}-{ACCOUNT}", "name": f"Token {number}"} for number in range(count)]
  return damaged("projects/circle.json", tokens=tokens)


class TheListForWallets(unittest.TestCase):
  # what the schema of SEP-42 allows
  limits = {
    "code": r"[A-Za-z0-9]{1,12}",
    "issuer": r"G[A-Z0-9]{55}",
    "contract": r"C[A-Z0-9]{55}",
    "name": r"[A-Za-z0-9_ .,-@]{5,30}",
    "org": r"[A-Za-z0-9_ .,-@]{5,30}",
    "domain": r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9][a-z0-9-]{0,61}[a-z0-9]",
    "icon": r"https://[!-~]+",
    "comment": r"[ -~]{1,150}",
  }

  def test_it_holds_what_the_files_say(self):
    self.assertEqual(
      first_list(),
      {
        "name": "Soroscan token list",
        "provider": "Soroscan",
        "description": "Tokens on Stellar, each with a public proof of who its issuer is. A token in this list is not a recommendation.",
        "version": "1.0",
        "network": "public",
        "feedback": "https://github.com/soroscan-io/directory/issues",
        "assets": [
          {
            "code": "USDC",
            "issuer": ACCOUNT,
            "contract": CONTRACT,
            "name": "USD Coin",
            "org": "Circle",
            "domain": "circle.com",
            "decimals": 7,
            "comment": "Who makes it: https://soroscan.io/project/circle",
          }
        ],
      },
    )

  def test_the_tokens_of_all_files_fit(self):
    files = check.read()
    content = first_list(files, check.read_logos())
    self.assertLessEqual(len(content["description"]), 150)
    tokens = [entry["token"] for project in files.values() for entry in project.get("tokens", [])]
    listed = [f"{asset['code']}-{asset['issuer']}" for asset in content["assets"]]
    self.assertEqual(listed, [token for token in tokens if token in listed])
    for asset in content["assets"]:
      self.assertEqual(asset.pop("decimals"), 7)
      self.assertLessEqual({"code", "issuer", "contract", "name", "org", "comment"}, set(asset))
      for field, value in asset.items():
        self.assertIsNotNone(re.fullmatch(self.limits[field], value), f"{field} {value}")

  def test_a_short_name_is_followed_by_whose_it_is(self):
    token = {"token": TOKEN, "name": "USDC"}
    [asset] = first_list(damaged("projects/circle.json", name="CIRC", tokens=[token]))["assets"]
    self.assertEqual((asset["name"], asset["org"]), ("USDC, CIRC", "CIRC, circle.com"))

  def test_the_domain_and_the_picture(self):
    project, own = "logos/circle.png", f"logos/{TOKEN}.png"
    for source, logos, domain, icon in (
      (TOML, [project], "circle.com", None),
      (TOML, [project, own], "circle.com", own),
      (PAGE, [project], None, project),
      (PAGE, [project, own], None, own),
      (PAGE, [], None, None),
    ):
      with self.subTest(source=source, logos=logos):
        [asset] = first_list(damaged_entry("projects/circle.json", "addresses", source=source), logos)["assets"]
        self.assertEqual(asset.get("domain"), domain)
        self.assertEqual(asset.get("icon"), icon and f"https://soroscan-io.github.io/directory/{icon}")

  def test_a_token_that_nobody_should_take_is_not_in_it(self):
    self.assertEqual(len(first_list()["assets"]), 1)
    for position, tag in ((0, "issuer"), (1, "token")):
      for more, count in (("old", 0), ("do-not-use", 0), ("treasury", 1)):
        files = copy.deepcopy(GOOD)
        files["projects/circle.json"]["addresses"][position]["tags"] = [tag, more]
        self.assertEqual(len(first_list(files)["assets"]), count, (tag, more))
    for address in (ACCOUNT, CONTRACT):
      files = damaged_entry("reports/12.json", "addresses", address=address)
      self.assertEqual(first_list(files)["assets"], [], address)

  def test_a_list_that_wallets_would_not_take_stops_the_build(self):
    self.assertEqual(len(first_list(with_tokens(400))["assets"]), 400)
    with self.assertRaisesRegex(SystemExit, "would have 600 tokens and [0-9]+ bytes"):
      first_list(with_tokens(600))
    with patch.object(build, "text_of", lambda content: ""):
      self.assertEqual(len(first_list(with_tokens(1000))["assets"]), 1000)
      with self.assertRaisesRegex(SystemExit, "would have 1001 tokens"):
        first_list(with_tokens(1001))

  def test_the_version_tells_what_changed(self):
    dollar, euro = {"token": TOKEN, "name": "USD Coin"}, {"token": f"EURC-{ACCOUNT}", "name": "Euro Coin"}
    files = damaged("projects/circle.json", tokens=[dollar, euro])
    old = {**first_list(files), "version": "3.9"}

    def version(files, logos=(), **changes):
      return build.asset_list(build.build(files, logos), lambda: {**old, **changes})["version"]

    def tokens(*entries):
      return damaged("projects/circle.json", tokens=list(entries))

    comments = [{**asset, "comment": "Another one"} for asset in old["assets"]]
    contracts = [{**asset, "contract": OTHER} for asset in old["assets"]]
    for expected, found in {
      "nothing": ("3.9", version(files)),
      "the description": ("3.9", version(files, description="Another one")),
      "the comments": ("3.9", version(files, assets=comments)),
      "a token came": ("4.0", version(tokens(dollar, euro, {"token": f"GBPC-{ACCOUNT}", "name": "Pound Coin"}))),
      "a token went": ("4.0", version(tokens(dollar))),
      "one went for another": ("4.0", version(tokens(dollar, {**euro, "token": f"EUROC-{ACCOUNT}"}))),
      "a contract": ("4.0", version(files, assets=contracts)),
      "a name": ("3.10", version(tokens(dollar, {**euro, "name": "EURC"}))),
      "a picture": ("3.10", version(files, [f"logos/{TOKEN}.png"])),
      "the order": ("3.10", version(tokens(euro, dollar))),
      "the page for reports": ("3.10", version(files, feedback="https://example.com/")),
    }.items():
      self.assertEqual(*found, expected)

  def test_the_same_files_give_the_same_bytes(self):
    first = first_list(with_tokens(5))
    again = build.asset_list(build.build(with_tokens(5)), lambda: json.loads(build.text_of(first)))
    self.assertEqual(build.text_of(again), build.text_of(first))


class TheListBefore(unittest.TestCase):
  def setUp(self):
    self.asked = []
    self.old = build.text_of({**first_list(), "version": "2.7"}).encode()

  def next_version(self, content, status=200, **headers):
    """The version after what the site answers, which can also be an error of the network."""

    def urlopen(url, timeout):
      self.asked.append(url)
      if isinstance(content, Exception):
        raise content
      if status != 200:
        raise HTTPError(url, status, "No", headers, io.BytesIO(content))
      return addinfourl(io.BytesIO(content), headers, url, status)

    with patch.object(build, "urlopen", urlopen):
      return build.asset_list(build.build(GOOD))["version"]

  def test_the_version_follows_the_one_that_is_online(self):
    self.assertEqual(self.next_version(self.old), "2.7")
    self.assertEqual(self.next_version(self.old, Age="1"), "2.7")
    self.assertEqual(self.next_version(self.old.replace(b"USD Coin", b"Dollar Coin"), Age="0"), "2.8")

  def test_the_first_list_has_none_before_it(self):
    self.assertEqual(self.next_version(b"<!doctype html>", 404, Age="0"), "1.0")

  def test_a_list_that_cannot_be_read_stops_the_build(self):
    for content, status in (
      (OSError("timed out"), None),
      (self.old, 403),
      (self.old, 503),
      (b"<!doctype html>", 200),
      (self.old[:-9], 200),
      (b"[]", 200),
      (b"{}", 200),
      (self.old.replace(b'"2.7"', b"2.7"), 200),
      (self.old.replace(b'"2.7"', b'"2"'), 200),
      (self.old.replace(b'"contract"', b'"address"'), 200),
    ):
      with self.assertRaisesRegex(SystemExit, "the asset-list.json that is online could not be read"):
        self.next_version(content, status)

  def test_an_old_copy_from_a_cache_stops_the_build(self):
    for content, status in ((self.old, 200), (b"<!doctype html>", 404)):
      with self.assertRaisesRegex(SystemExit, f"the answer has the status {status} and was in a cache for 260 seconds"):
        self.next_version(content, status, Age="260")

  def test_each_build_spells_the_name_of_the_file_in_another_way(self):
    for _ in range(20):
      self.next_version(self.old)
    self.assertEqual({unquote(url) for url in self.asked}, {"https://soroscan-io.github.io/directory/asset-list.json"})
    self.assertGreater(len(set(self.asked)), 10)


if __name__ == "__main__":
  unittest.main()
