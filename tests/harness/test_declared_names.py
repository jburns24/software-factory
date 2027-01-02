"""Which lookups count as undeclared. The cluster tests use a real log."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import asked_names, undeclared_names

LOG = """
[INFO] 10.42.0.5:36473 - 57891 "A IN api.example.com.shop.svc.cluster.local. udp 60 false 512" NXDOMAIN qr,aa,rd 153 0.0001s
[INFO] 10.42.0.5:36473 - 57892 "AAAA IN API.example.com. udp 60 false 512" NOERROR qr,rd,ra 153 0.0001s
[INFO] 10.42.0.5:36473 - 57893 "PTR IN 5.0.42.10.in-addr.arpa. udp 60 false 512" NOERROR qr,rd,ra 153 0.0001s
[INFO] 10.42.0.9:36473 - 57894 "A IN other.example.com. udp 60 false 512" NOERROR qr,rd,ra 153 0.0001s
"""
SUFFIXES = ["shop.svc.cluster.local", "svc.cluster.local", "cluster.local", "machine.example"]


def test_only_lookups_of_these_pods_count():
    assert asked_names(LOG, {"10.42.0.5"}) == {
        "api.example.com",
        "api.example.com.shop.svc.cluster.local",
    }


def test_a_name_is_reported_once_and_without_the_suffixes_that_the_cluster_adds():
    assert undeclared_names(asked_names(LOG, {"10.42.0.5"}), {"web"}, SUFFIXES) == ["api.example.com"]


def test_a_declared_name_covers_its_suffixes_and_no_other_name():
    asked = {"api", "api.shop.svc.cluster.local", "api.machine.example", "api.example.com"}
    assert undeclared_names(asked, {"api"}, SUFFIXES) == ["api.example.com"]


def test_a_service_is_reported_once_however_it_is_written():
    service = "kube-dns.kube-system.svc"
    asked = {service, *(f"{service}.{suffix}" for suffix in SUFFIXES), f"{service}.cluster.local"}
    assert undeclared_names(asked, {"web"}, SUFFIXES) == ["kube-dns.kube-system"]
