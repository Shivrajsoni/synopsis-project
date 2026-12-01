"""Start the signed-in pilot with an explicit proxy trust boundary."""

import ipaddress
import os

import uvicorn

from src import llm, pilot


def main():
    proxy_networks = [
        network.strip() for network in os.getenv("PU_TRUSTED_PROXIES", "").split(",")
        if network.strip()
    ]
    for network in proxy_networks:
        if ipaddress.ip_network(network, strict=False).prefixlen == 0:
            raise SystemExit("Trusted proxies must name specific addresses or subnets.")
    if not pilot.enabled() or not llm.configured():
        raise SystemExit("Set PU_PILOT_MODE=1 and configure the model provider before starting the pilot.")
    pilot.validate_settings()
    uvicorn.run(
        "src.server:app", host=os.getenv("PU_PILOT_HOST", "127.0.0.1"),
        port=int(os.getenv("PU_PILOT_PORT", "8000")),
        proxy_headers=bool(proxy_networks), forwarded_allow_ips=",".join(proxy_networks),
    )


if __name__ == "__main__":
    main()
