import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check

ACCOUNT = "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"
CONTRACT = "CBQDHNBFBZYE4MKPWBSJOPIYLW4SFSXAXUTSXJN76GNKYVYPCKWC6QUK"
TOML = "https://circle.com/.well-known/stellar.toml"
GOOD = {
  "names": [{"address": ACCOUNT, "name": "Circle", "kind": "issuer", "source": TOML}],
  "reports": [
    {
      "address": CONTRACT,
      "note": "Asked visitors of a copied website to sign away their money.",
      "source": f"{check.REPO}/issues/12",
    }
  ],
}


def damaged(part, **changes):
  labels = copy.deepcopy(GOOD)
  labels[part][0].update(changes)
  return labels


class TheList(unittest.TestCase):
  def test_the_published_list_is_right(self):
    self.assertEqual(check.problems_in(json.loads(check.LIST.read_text())), [])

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

  def test_every_field_is_checked(self):
    self.assertEqual(check.problems_in(GOOD), [])
    wrong = {
      "names": {
        "address": [ACCOUNT[:-1], "circle.com"],
        "name": ["", "X", "Circle\u202e", "Circle\n", "<b>Circle</b>", "C" * 41, 7],
        "kind": ["Exchange", "bank", None, ["issuer"]],
        "source": ["circle.com", "http://circle.com/", "https://circle.com", "javascript:alert(1)"],
      },
      "reports": {
        "address": [CONTRACT + "A"],
        "note": ["Scam.", "It took the money of its visitors", "Took \u20ac5 from every visitor.", "A" * 201 + "."],
        "source": [f"{check.REPO}/issues/", f"{check.REPO}/issues/new", "https://example.com/issues/1"],
      },
    }
    for part, fields in wrong.items():
      for field, values in fields.items():
        for value in values:
          with self.subTest(part=part, field=field, value=value):
            [problem] = check.problems_in(damaged(part, **{field: value}))
            self.assertIn(f"{part}, entry 1: {field} ", problem)

  def test_the_shape_is_checked(self):
    twice = {**GOOD, "names": GOOD["names"] * 2}
    self.assertEqual(check.problems_in(twice), [f"names, entry 2: {ACCOUNT} is in the list twice"])
    self.assertEqual(len(check.problems_in(damaged("names", note="A bank."))), 1)
    self.assertEqual(len(check.problems_in({**GOOD, "names": [ACCOUNT, {}]})), 2)
    for labels in ([], {}, {"names": []}, {**GOOD, "more": []}):
      self.assertEqual(len(check.problems_in(labels)), 1)

  def test_a_wrong_list_fails_the_run(self):
    with tempfile.TemporaryDirectory() as folder, patch("builtins.print"):
      for labels, code in ((GOOD, 0), (damaged("names", kind="bank"), 1)):
        path = Path(folder) / "labels.json"
        path.write_text(json.dumps(labels))
        with patch.object(check, "LIST", path):
          self.assertEqual(check.main([]), code)


class TheProof(unittest.TestCase):
  def reason(self, pages, **changes):
    def get(url):
      if url not in pages:
        raise OSError("no such page")
      return pages[url].encode()

    return check.why_unproven({**GOOD["names"][0], **changes}, get)

  def test_a_website_shows_the_address(self):
    page = "https://circle.com/contracts"
    self.assertIsNone(self.reason({page: f"<p>{ACCOUNT}</p>"}, source=page))
    self.assertEqual(self.reason({page: "<p>Moved</p>"}, source=page), "does not show the address")
    self.assertIn("could not be read", self.reason({}, source=page))

  def test_a_domain_and_its_account_name_each_other(self):
    account = f"{check.HORIZON}/accounts/{ACCOUNT}"
    listed = f'ACCOUNTS=["{ACCOUNT}"]'
    self.assertIsNone(self.reason({TOML: listed, account: '{"home_domain": "circle.com"}'}))
    self.assertIn("lobstr.co", self.reason({TOML: listed, account: '{"home_domain": "lobstr.co"}'}))
    self.assertIn("None", self.reason({TOML: listed, account: "{}"}))
    self.assertIn("could not be read", self.reason({TOML: listed}))
    self.assertIn("could not be read", self.reason({TOML: listed, account: "<html>"}))


if __name__ == "__main__":
  unittest.main()
