import ipaddress
import json
from pathlib import Path
import subprocess
import sys
import unittest

from subnet_planner import describe, parse_network, plan

CLI = Path(__file__).with_name("subnet_planner.py")


class PlannerTests(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True)

    def test_sorted_plan_allocates_disjoint_networks_and_exact_free_space(self):
        run = self.invoke("plan", "10.40.0.0/24", "printers=8", "staff=60", "guest=30", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        nets = [ipaddress.ip_network(x["subnet"]["cidr"]) for x in result["allocations"]]
        self.assertEqual([str(n) for n in nets], ["10.40.0.0/26", "10.40.0.64/27", "10.40.0.96/28"])
        full_map = nets + [ipaddress.ip_network(x) for x in result["unallocated"]]
        self.assertEqual(list(ipaddress.collapse_addresses(full_map)), [parse_network("10.40.0.0/24")])
        self.assertTrue(all(not a.overlaps(b) for i, a in enumerate(full_map) for b in full_map[i+1:]))
        self.assertEqual(sum(x.num_addresses for x in full_map), 256)

    def test_gateway_can_change_required_prefix(self):
        base = parse_network("192.0.2.0/27")
        normal, _ = plan(base, [("office", 14)])
        with_gateway, _ = plan(base, [("office", 14)], reserve_gateway=True)
        self.assertEqual(normal[0].subnet.cidr, "192.0.2.0/28")
        self.assertEqual(with_gateway[0].subnet.cidr, "192.0.2.0/27")
        self.assertEqual(with_gateway[0].reserved_gateway, "192.0.2.1")

    def test_failure_produces_no_partial_plan(self):
        run = self.invoke("plan", "192.0.2.0/28", "a=12", "b=3", "--json")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertIn("remain", run.stderr)

    def test_small_prefixes_and_full_v4_do_not_enumerate_addresses(self):
        self.assertEqual(describe(parse_network("192.0.2.0/31")).usable, 2)
        self.assertEqual(describe(parse_network("192.0.2.4/32")).first_usable, "192.0.2.4")
        self.assertEqual(describe(parse_network("0.0.0.0/0")).total, 2**32)
        allocations, free = plan(parse_network("0.0.0.0/0"), [("lan", 1)])
        self.assertEqual(allocations[0].subnet.total, 4)
        self.assertLess(len(free), 33)

    def test_rejects_host_bits_bad_counts_ipv6_and_duplicate_names(self):
        for args in [
            ("show", "192.0.2.12/24"),
            ("show", "2001:db8::/48"),
            ("plan", "192.0.2.0/24", "a=0"),
            ("plan", "192.0.2.0/24", "Lab=2", "lab=2"),
        ]:
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
