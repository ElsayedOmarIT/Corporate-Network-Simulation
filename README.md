# Corporate Network Simulation

A corporate network design connecting HR, Finance, IT, guest, server, and management networks. It uses VLANs, inter-VLAN routing, DHCP, and access control lists to separate network traffic.

![Network topology](docs/topology.svg)

## What's included

- Cisco IOS configurations for one router and two switches
- VLAN, IP addressing, and physical port assignments
- 41 automated connectivity-policy checks and troubleshooting instructions

## Getting started

Run the configuration checks with Python 3.11 or newer:

```bash
python3 tools/validate_network.py
python3 -m unittest discover -s tests -v
```

See the [network design](docs/network-design.md) and [Packet Tracer setup](docs/packet-tracer.md) to assemble and verify the network in Cisco Packet Tracer.
