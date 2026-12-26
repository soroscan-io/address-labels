# Address labels

Who is behind an address on Stellar, and which addresses were reported for taking people's money or posing as somebody else. [Soroscan](https://soroscan.io) shows these names and warnings, and everybody is free to use them.

The list is one file, [labels.json](labels.json), and covers mainnet. Programs read it from `https://soroscan-io.github.io/address-labels/labels.json`.

## Add something

- [Suggest a name](https://github.com/soroscan-io/address-labels/issues/new?template=name.yml)
- [Report an address](https://github.com/soroscan-io/address-labels/issues/new?template=report.yml)
- [Correct or remove an entry](https://github.com/soroscan-io/address-labels/issues/new?template=correction.yml)

## What gets in

A name needs one of these proofs, and its entry links to it:

- A page of the organization shows the address.
- The `stellar.toml` of the organization's domain lists the account, and the account has that domain as its home domain. One without the other proves nothing.
- The deposit screen of an exchange shows the address.

Only organizations and services are named, never people.

A report needs evidence, which others can check, that the address takes people's money or poses as somebody else.

A name is not a recommendation, and an address without a report can still be dangerous.

## From a report to a warning

1. Somebody fills in the form, here or through the Report link on the page of an address at Soroscan. The report is public at once, but nobody is warned yet.
2. A maintainer checks the evidence on the network and answers in the issue. When something is missing, the answer says what.
3. When the evidence holds, a pull request adds the address, a sentence about what happened and a link to the issue. Reports by maintainers go the same way, so every warning has an issue behind it.
4. The merge closes the issue, and Soroscan shows the warning a few minutes later.

A report that does not hold is closed with the reason. Whoever owns a reported address can answer in the issue at any time or ask for a correction, and a warning that turns out to be wrong is removed in the same open way.

Suggested names take the same steps.

## Entries

```json
{
  "names": [
    {
      "address": "GA5XIGA5C7QTPTWXQHY6MCJRMTRZDOSHR6EFIBNDQTCQHG262N4GGKTM",
      "name": "Kraken",
      "kind": "exchange",
      "source": "https://support.kraken.com/articles/360000184543-memo-for-stellar-lumens-xlm-deposits"
    }
  ],
  "reports": [
    {
      "address": "the address",
      "note": "What happened, in a sentence or two.",
      "source": "https://github.com/soroscan-io/address-labels/issues/1"
    }
  ]
}
```

The kinds are `exchange`, `foundation`, `issuer`, `protocol` and `service`.

`python3 check.py` checks the list, and `python3 check.py sources` also looks up the proof of every name. Neither needs anything besides Python 3.9 or newer.

## License

[MIT](LICENSE)
