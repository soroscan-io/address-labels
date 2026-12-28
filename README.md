# Soroscan directory

Who is behind an address on Stellar, which projects there are, and which addresses and websites were reported for taking people's money or posing as somebody else. [Soroscan](https://soroscan.io) shows these names, projects and warnings, and everybody is free to use them.

The list covers mainnet. Each project has a file of its own in [projects](projects), and each case of reports one in [reports](reports). Programs get everything [in one file](#use-the-list-in-a-program).

## Add something

- [Suggest a name](https://github.com/soroscan-io/directory/issues/new?template=name.yml)
- [Suggest a project](https://github.com/soroscan-io/directory/issues/new?template=project.yml)
- [Report an address or a website](https://github.com/soroscan-io/directory/issues/new?template=report.yml)
- [Correct or remove an entry](https://github.com/soroscan-io/directory/issues/new?template=correction.yml)

Who knows GitHub well can also open a pull request with the file of a project, one project each. It needs no issue: its text says where the proofs are, and the discussion can happen there. Only a report always starts with an issue, because the evidence has to stay where everybody finds it.

## What gets in

A name needs one of these proofs, and its entry links to it:

- A page of the organization shows the address.
- The `stellar.toml` of the organization's domain lists the account, and the account has that domain as its home domain. One without the other proves nothing. A contract has no home domain, so for one the file has to be on the website of the project.
- The deposit screen of an exchange shows the address.
- A page of the organization, or of the company that made the wallet for it, says that the organization made a transaction and shows its hash. The address has to be the one that pays in it.

Only organizations and services are named, never people.

A project is what an organization or a service offers on Stellar. It needs at least one contract or account with such a proof. When none is known, an award of the [Stellar Community Fund](https://communityfund.stellar.org) is enough, and the page of the project at the fund has to show it as awarded. One plain sentence says what it offers, without praise, and the links lead to its own website, documentation and source code. A token is listed when its issuer belongs to the project, and either the `stellar.toml` of the issuer's domain lists the token or a page of the project shows it: its contract, or its code together with its issuer.

A report needs evidence, which others can check, that an address or a website takes people's money or poses as somebody else. For a website it also has to show what the website has to do with Stellar, such as an account that it asks people to pay. A website can change or disappear, so pictures of it help. That it stands in somebody else's list is not evidence.

A name or a project here is not a recommendation, and an address or a website without a report can still be dangerous.

## From a report to a warning

1. Somebody fills in the form, here or through the Report link on the page of an address at Soroscan. The report is public at once, but nobody is warned yet.
2. A maintainer checks the evidence on the network and answers in the issue. When something is missing, the answer says what.
3. When the evidence holds, a pull request adds the address or the website and a sentence about what happened, in a file with the number of the issue. Reports by maintainers go the same way, so every warning has an issue behind it.
4. The merge closes the issue, and Soroscan shows the warning a few minutes later.

When more comes to light later:

- New addresses and websites get an issue and a file of their own, also when the same people are behind them. The issue mentions the earlier one, so GitHub links the two.
- New evidence about an address or a website that is already in the list goes into its issue. Its sentence is updated when that changes what is known.

So an address or a website stands in one file only, and the number of that file always leads to the evidence.

A report that does not hold is closed with the reason. Whoever owns a reported address or website can answer in the issue at any time or ask for a correction, and a warning that turns out to be wrong is removed in the same open way.

Suggested names and projects take the same steps.

## The files

```
projects/blend.json   a project: what it offers, its links, tokens, funding, and addresses with their proofs
logos/blend.png       the logo of that project
reports/1.json        the addresses and websites that issue 1 has the evidence against
network.json          what belongs to the network itself and to no project
tools/check.py        checks the files, and looks up whether the proofs still hold
tools/build.py        puts everything together to the files that programs read
```

### A project

The name of the file is the id of the project. It never changes, because links to the page of the project at Soroscan contain it.

```json
{
  "name": "Blend",
  "kind": "defi",
  "about": "People lend and borrow tokens here, without a bank in between.",
  "website": "https://www.blend.capital/",
  "docs": "https://docs.blend.capital/",
  "source_code": "https://github.com/blend-capital",
  "tokens": [{ "token": "BLND-GDJEHTBE6ZHUXSWFI642DCGLUOECLHPF3KSXHPXTSTJ7E3JF6MQ5EZYY", "name": "Blend Token" }],
  "addresses": [
    {
      "address": "CDSYOAVXFY7SM5S64IZPPPYB4GVGGLMQVFREPSQQEZVIWXX5R23G4QSU",
      "name": "Blend v2 pool factory",
      "tags": ["factory"],
      "source": "https://docs.blend.capital/mainnet-deployments"
    }
  ],
  "funding": [
    { "program": "scf-build", "round": "#44", "source": "https://communityfund.stellar.org/project/NAME" }
  ]
}
```

`website`, `docs`, `source_code`, `tokens`, `tags`, `funding` and `gone` can be left out, and `addresses` only when there is `funding`. The main token and the main address come first. `source` is the page with the proof. When that page shows a transaction and not the address, `transaction` is its hash.

The `name` of a token is what its issuer calls it, in the `stellar.toml` or on a page of the project. When there is no other name than the code, the code is the name. It has at most 30 characters: letters, digits, `. , : / -` and single spaces between words. A longer one is shortened so that people still recognize it, and two tokens of a project never share a name. Wallets want at least 5 characters, so there a shorter name is followed by its project, such as `ICE, Aquarius`, and a shorter name of a project by its website.

A logo is a PNG of 256 x 256 pixels and at most 100 KB in `logos`, with the same name as the file of the project. It comes from the project itself, and has a background of its own, so that it can be seen on light and on dark pages. A project can do without one.

Most tokens bring their own picture through the `stellar.toml` of their issuer. One that cannot do that, and looks different from its project, has it in `logos` too, with the token as its name: `logos/USDT0-GATISXX6BZ6NC7IKQBY37CJD4SOZL3CYZJWXEDG6JVIY4WBS6KXJHN6Q.png`.

`funding` lists the awards that the project got from the Stellar Community Fund. `round` is the number of the round, or the quarter where a program has no numbers, such as `Q4 2026`. It says who paid for the work, not how good it is.

| Program | The award |
|---|---|
| `scf-build` | pays for building a product |
| `scf-legacy` | is one from before the Build Award |
| `scf-liquidity` | brings money into the markets of a project |
| `scf-public-goods` | keeps up what other projects use for free |

`"gone": true` stands in the file of a project that nobody can use anymore: its website does not exist, or belongs to somebody else, or says that the project has closed. A server that is down for a day is no reason. Such a project has no `website`, because its name can end up with a thief, and it keeps its id.

| Kind | The project |
|---|---|
| `app` | is for people and fits none of the others, such as one for work, tickets or learning |
| `bridge` | moves tokens between Stellar and other networks |
| `defi` | lets people swap, lend, borrow or save with contracts in place of a bank |
| `exchange` | is a company where people buy and sell |
| `foundation` | looks after the network or a part of it |
| `game` | is there to play |
| `oracle` | brings prices to the network |
| `payments` | moves money for people and businesses |
| `rwa` | turns funds, bonds and other things from outside into tokens |
| `service` | is a company that works for others, such as one that checks contracts |
| `stablecoin` | makes tokens that follow the price of a currency |
| `tool` | is what other projects build with |
| `wallet` | keeps the keys or the money of its users |

| Tag | The address |
|---|---|
| `bridge` | moves tokens or messages from and to other networks |
| `do-not-use` | is one that the project itself warns about, for example after an attack |
| `factory` | creates other contracts, such as pools |
| `governance` | decides about the settings of a project |
| `issuer` | makes tokens |
| `market` | brings orders to buy and to sell together |
| `memo-required` | needs a memo with each payment |
| `old` | was replaced by a newer one |
| `oracle` | brings prices to the network |
| `pool` | holds tokens of many people, for swaps or loans |
| `router` | finds the way for a swap or an order |
| `staking` | keeps tokens locked, for rewards or votes |
| `strategy` | puts the money of a vault to work |
| `token` | is the contract of a token |
| `treasury` | keeps the money of the project itself |
| `vault` | takes deposits and gives them back with what they earned |

### A case of reports

The name of the file is the number of the issue with the evidence.

```json
{
  "addresses": [
    {
      "address": "the address",
      "note": "What happened, in a sentence or two."
    }
  ],
  "domains": [
    {
      "domain": "example.com",
      "note": "What happened, in a sentence or two."
    }
  ]
}
```

One of the two lists is enough. A domain is written in small letters, without `https://`, `www.` or a path. It stands for everything below it too, so it must not cover a website of a project in this list. Where many people have websites, such as below `github.io`, it has to be the full name of the one.

### Check a change

`python3 tools/check.py` checks all files, and `python3 tools/check.py sources projects/blend.json` also looks up the proofs of one. Neither needs anything besides Python 3.9 or newer.

## Use the list in a program

`https://soroscan-io.github.io/directory/labels.json` holds everything in one file, which is built from the files here after each change. New fields can be added to it, but the ones it has stay as they are.

```json
{
  "names": [
    {
      "address": "CDSYOAVXFY7SM5S64IZPPPYB4GVGGLMQVFREPSQQEZVIWXX5R23G4QSU",
      "name": "Blend v2 pool factory",
      "kind": "protocol",
      "source": "https://docs.blend.capital/mainnet-deployments",
      "project": "blend",
      "tags": ["factory"]
    }
  ],
  "reports": [
    {
      "address": "the address",
      "note": "What happened, in a sentence or two.",
      "source": "https://github.com/soroscan-io/directory/issues/1"
    }
  ],
  "domains": [
    {
      "domain": "example.com",
      "note": "What happened, in a sentence or two.",
      "source": "https://github.com/soroscan-io/directory/issues/1"
    }
  ],
  "projects": [
    {
      "id": "blend",
      "name": "Blend",
      "kind": "defi",
      "about": "People lend and borrow tokens here, without a bank in between.",
      "website": "https://www.blend.capital/",
      "docs": "https://docs.blend.capital/",
      "source_code": "https://github.com/blend-capital",
      "tokens": ["BLND-GDJEHTBE6ZHUXSWFI642DCGLUOECLHPF3KSXHPXTSTJ7E3JF6MQ5EZYY"],
      "logo": "https://soroscan-io.github.io/directory/logos/blend.png",
      "token_names": { "BLND-GDJEHTBE6ZHUXSWFI642DCGLUOECLHPF3KSXHPXTSTJ7E3JF6MQ5EZYY": "Blend Token" }
    }
  ]
}
```

The `kind` of a name is `exchange`, `foundation`, `issuer`, `protocol` (a contract) or `service` (another account). A project with tokens also has `token_names`, which leads from each token to its name. When tokens have logos of their own, `token_logos` leads from such a token to its picture. `funding` and `gone` look as in the file of the project. A project without an address has nothing in `names`.

The build also writes the tokens to `asset-list.json`, in the form that wallets read, a [Stellar Asset List](https://github.com/stellar/stellar-protocol/blob/master/ecosystem/sep-0042.md). A token is not in it when the token itself or its issuer was reported, or has the tag `old` or `do-not-use`.

To find out whether a website was reported, compare its name with each `domain` from the end, by whole parts: `example.com` also means `pay.example.com`, but never `notexample.com`. Do that in small letters, without a dot at the end, and with the `xn--` form of a name that has other letters than a to z.

## Thanks

The open data of [Lumen Loop](https://github.com/lumenloop/stellar-ecosystem-db) (CC BY 4.0) helps to find projects that are missing here. What the list says about them comes from the projects themselves.

## License

[MIT](LICENSE), except for the logos: they belong to the projects and are here only so that people recognize them.
