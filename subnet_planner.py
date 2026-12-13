"""Offline IPv4 address and variable-length subnet planner."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import ipaddress
import json
import re
import sys

Network = ipaddress.IPv4Network
Address = ipaddress.IPv4Address


def parse_network(text: str) -> Network:
    net = ipaddress.ip_network(text, strict=True)
    if net.version != 4 or "/" not in text:
        raise ValueError("use an IPv4 network with a prefix, such as 10.40.0.0/24")
    return net


@dataclass(frozen=True)
class Subnet:
    cidr: str
    first_usable: str
    last_usable: str
    broadcast: str | None
    total: int
    usable: int


def describe(net: Network) -> Subnet:
    if net.prefixlen >= 31:
        # A point-to-point /31 uses both addresses; /32 represents a single host.
        first, last = net.network_address, net.broadcast_address
        return Subnet(str(net), str(first), str(last), None, net.num_addresses, net.num_addresses)
    return Subnet(
        str(net), str(net.network_address + 1), str(net.broadcast_address - 1),
        str(net.broadcast_address), net.num_addresses, net.num_addresses - 2,
    )


def parse_requirement(value: str) -> tuple[str, int]:
    name, sep, count = value.partition("=")
    if not sep or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", name):
        raise ValueError(f"invalid requirement {value!r}; use NAME=HOSTS")
    if not re.fullmatch(r"[0-9]{1,10}", count) or int(count) == 0:
        raise ValueError(f"{name} needs a positive host count")
    hosts = int(count)
    if hosts > (1 << 32) - 2:
        raise ValueError(f"{name} exceeds the entire IPv4 host space")
    return name, hosts


@dataclass(frozen=True)
class Allocation:
    name: str
    requested_hosts: int
    reserved_gateway: str | None
    subnet: Subnet


def plan(base: Network, requests: list[tuple[str, int]], reserve_gateway: bool = False):
    seen = set()
    for name, _ in requests:
        if name.casefold() in seen:
            raise ValueError(f"duplicate network name: {name}")
        seen.add(name.casefold())
    ranked = []
    for name, hosts in requests:
        # This planner allocates conventional LANs: network + broadcast are reserved.
        minimum = hosts + int(reserve_gateway) + 2
        size = 1 << ((minimum - 1).bit_length())
        ranked.append((size, name, hosts))
    ranked.sort(key=lambda row: -row[0])
    cursor, end = int(base.network_address), int(base.broadcast_address)
    result = []
    for size, name, hosts in ranked:
        if cursor + size - 1 > end:
            raise ValueError(f"{name} needs {size} addresses but only {end + 1 - cursor} remain in {base}")
        subnet = Network((cursor, 32 - (size.bit_length() - 1)))
        desc = describe(subnet)
        result.append(Allocation(name, hosts, desc.first_usable if reserve_gateway else None, desc))
        cursor += size
    free = list(ipaddress.summarize_address_range(Address(cursor), Address(end))) if cursor <= end else []
    return result, [str(item) for item in free]


def render_plan(base: Network, allocations: list[Allocation], free: list[str]) -> None:
    print(f"Base network: {base}")
    for item in allocations:
        net = item.subnet
        gateway = f"; gateway {item.reserved_gateway}" if item.reserved_gateway else ""
        print(f"{item.name:>12}  {net.cidr:<18} {item.requested_hosts} requested, {net.usable} usable{gateway}")
    print("Unallocated: " + (", ".join(free) if free else "none"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    summary = commands.add_parser("show", help="explain one IPv4 network")
    summary.add_argument("network")
    summary.add_argument("--json", action="store_true")
    allocate = commands.add_parser("plan", help="allocate LAN subnets largest first")
    allocate.add_argument("network")
    allocate.add_argument("requirements", nargs="+", metavar="NAME=HOSTS")
    allocate.add_argument("--reserve-gateway", action="store_true", help="reserve one usable address per LAN")
    allocate.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        network = parse_network(args.network)
        if args.command == "show":
            information = asdict(describe(network))
            if args.json:
                print(json.dumps(information))
            else:
                for key, value in information.items():
                    print(f"{key.replace('_', ' ').capitalize()}: {value if value is not None else 'not applicable'}")
        else:
            result, free = plan(network, [parse_requirement(item) for item in args.requirements], args.reserve_gateway)
            if args.json:
                print(json.dumps({"base": str(network), "allocations": [asdict(item) for item in result], "unallocated": free}))
            else:
                render_plan(network, result, free)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
