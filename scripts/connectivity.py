"""Credential-free, TLS-verified availability checks before authorized data or paper use."""

import argparse
import httpx


def probe(paper=False):
    hosts = ["data.alpaca.markets"]
    if paper:
        hosts.append("paper-api.alpaca.markets")
    for host in hosts:
        try:
            resp = httpx.head("https://" + host + "/", timeout=10, follow_redirects=False)
        except httpx.TransportError:
            raise SystemExit(
                f"{host} connection failed. Stop and check DNS, proxy and TLS."
            ) from None
        print(host, resp.status_code)
        if resp.status_code not in {200, 204, 301, 302, 401, 404, 405}:
            raise SystemExit("Availability unconfirmed. Review service status and access rules.")
    print("Transport reachable. Account permissions remain unverified.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--paper", action="store_true")
    probe(p.parse_args().paper)
