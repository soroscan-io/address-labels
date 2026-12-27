import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import build
import check

ACCOUNT = "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"
CONTRACT = "CCW67TSZV3SSS2HXMBQ5JFGCKJNXKZM7UQUWUZPUTHXSTZLEO7SJMI75"
OTHER = "CBQDHNBFBZYE4MKPWBSJOPIYLW4SFSXAXUTSXJN76GNKYVYPCKWC6QUK"
TOKEN = f"USDC-{ACCOUNT}"
COPY = "circle-bonus.example"
TOML = "https://circle.com/.well-known/stellar.toml"
PAGE = "https://circle.com/contracts"
ISSUE = "https://github.com/soroscan-io/address-labels/issues/12"
GOOD = {
  "projects/circle.json": {
    "name": "Circle",
    "kind": "stablecoin",
    "about": "Makes USDC, a token that follows the price of the US dollar.",
    "website": "https://www.circle.com",
    "tokens": [TOKEN],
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
      "tokens": [
        [],
        TOKEN,
        ["USDC"],
        [f"USDC-{CONTRACT}"],
        [f"USDC-{ACCOUNT[:-1]}"],
        [f"US DC-{ACCOUNT}"],
        [TOKEN] * 2,
        [["USDC"]],
      ],
      "addresses": [[], ACCOUNT, None],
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
    wrong = {
      ("projects/circle.json", "addresses"): {
        "address": [ACCOUNT[:-1], "circle.com"],
        "name": ["", "Circle\u202e"],
        "tags": [[], "issuer", ["Issuer"], ["issuer", "issuer"], [["issuer"]], None],
        "source": ["circle.com", "http://circle.com/", "https://circle.com", "javascript:alert(1)"],
      },
      ("reports/12.json", "addresses"): {"address": [CONTRACT + "A", COPY], "note": notes},
      ("reports/12.json", "domains"): {"domain": ["https://example.com", ACCOUNT], "note": notes},
    }
    self.assertEqual(set(wrong["projects/circle.json", "addresses"]), set(check.NAMED))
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

  def test_only_some_fields_can_be_left_out(self):
    for rules, name, take in (
      (check.PROJECT, "projects/circle.json", lambda file: file),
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
    for domain, host, place in (
      ("circle.com", "www.circle.com", "projects/circle.json"),
      ("docs.circle.example", "docs.circle.example", "projects/circle.json"),
      ("git.circle.example", "git.circle.example", "projects/circle.json"),
      ("proofs.circle.example", "proofs.circle.example", "projects/circle.json"),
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

  def test_the_readme_explains_every_word(self):
    readme = (check.ROOT / "README.md").read_text()
    for words in (check.KINDS, check.TAGS):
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
          }
        ],
      },
    )

  def test_a_case_can_have_only_one_of_the_lists(self):
    case = GOOD["reports/12.json"]
    for field, empty in (("addresses", "domains"), ("domains", "reports")):
      built = build.build({"reports/12.json": {field: case[field]}})
      self.assertEqual(built[empty], [])
      self.assertEqual(sum(map(len, built.values())), 1)

  def test_a_project_leads_to_its_logo(self):
    [project] = build.build(GOOD, {"logos/circle.png": png()})["projects"]
    self.assertEqual(project["logo"], "https://soroscan-io.github.io/address-labels/logos/circle.png")
    [project] = build.build(GOOD, {"logos/kraken.png": png()})["projects"]
    self.assertNotIn("logo", project)
    self.assertNotIn("token_logos", project)

  def test_a_token_leads_to_its_own_logo(self):
    [project] = build.build(GOOD, {"logos/circle.png": png(), f"logos/{TOKEN}.png": png()})["projects"]
    self.assertEqual(project["logo"], "https://soroscan-io.github.io/address-labels/logos/circle.png")
    self.assertEqual(
      project["token_logos"], {TOKEN: f"https://soroscan-io.github.io/address-labels/logos/{TOKEN}.png"}
    )

  def test_the_kind_of_a_name(self):
    account, contract = {"address": ACCOUNT}, {"address": CONTRACT}
    self.assertEqual(build.kind_of(account, {"kind": "exchange"}), "exchange")
    self.assertEqual(build.kind_of(account, {"kind": "foundation"}), "foundation")
    self.assertEqual(build.kind_of({**account, "tags": ["issuer"]}, {"kind": "wallet"}), "issuer")
    self.assertEqual(build.kind_of(account, {"kind": "wallet"}), "service")
    self.assertEqual(build.kind_of(contract, {"kind": "defi"}), "protocol")
    self.assertEqual(build.kind_of(contract, {}), "protocol")


if __name__ == "__main__":
  unittest.main()
