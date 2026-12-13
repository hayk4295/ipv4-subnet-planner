# IPv4 Subnet Planner

Split an IPv4 block between teams or devices without guessing where subnet boundaries fall. It works offline and has no dependencies beyond Python 3.10+.

```sh
python subnet_planner.py plan 10.40.0.0/24 staff=60 guest=30 printers=8
python subnet_planner.py show 10.40.0.64/27
```

The example gives staff `10.40.0.0/26`, guests `10.40.0.64/27`, and printers `10.40.0.96/28`. The remaining addresses are listed as CIDR blocks, not thousands of individual addresses. To include a default gateway without counting it against each requested host count, add `--reserve-gateway`. Use `--json` if another tool needs to read the result.

The planner places the largest LANs first and reserves each network and broadcast address. The separate `show` command recognizes point-to-point /31s and single-host /32s; `plan` does not produce those prefixes. A plan that cannot fit gives an error and no partial output.

**Try it:** Run a /27 plan first with `lab=14` and then with `--reserve-gateway`. Explain why one more device changes the prefix.

```sh
python -m unittest discover -v
```
