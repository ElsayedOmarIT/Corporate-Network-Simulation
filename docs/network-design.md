# Corporate network design

![Corporate network topology](topology.svg)

The design uses one Cisco 2911 router, two Catalyst 2960-24TT switches, eight desktop endpoints and an application server. Inter-VLAN traffic is routed through 802.1Q subinterfaces. Access ports are separated by department and unused switch ports are assigned to the unrouted parking VLAN and shut down.

## Addressing

| VLAN | Function | Network | Router IP | Assignment |
|---:|---|---|---|---|
| 10 | HR | 10.40.10.0/27 | 10.40.10.1 | DHCP .10–.30 |
| 20 | Finance | 10.40.20.0/27 | 10.40.20.1 | DHCP .10–.30 |
| 30 | IT | 10.40.30.0/27 | 10.40.30.1 | DHCP .10–.30 |
| 40 | Guest | 10.40.40.0/26 | 10.40.40.1 | DHCP .10–.62 |
| 50 | Servers | 10.40.50.0/28 | 10.40.50.1 | Static .10 |
| 99 | Management | 10.40.99.0/28 | 10.40.99.1 | Static .2, .3 |
| 999 | Native / parking | None | None | No endpoints |

Masks: /26 = 255.255.255.192, /27 = 255.255.255.224, /28 = 255.255.255.240. Exact assignments, broadcast addresses and port mapping are in [addressing.csv](../design/addressing.csv), [endpoints.csv](../design/endpoints.csv), and [ports.csv](../design/ports.csv). DHCP endpoint addresses are representative of fresh allocation order; verify the actual leases.

## Policy

- HR, Finance and IT can access APP-01 through HTTP/HTTPS and ICMP. The departments cannot directly access one another.
- IT can ping the management interfaces in VLAN 99. HR, Finance and Guest are denied management access.
- Guests can reach their own gateway and other guests on the same VLAN but are denied routed access to internal resources. There is no WAN uplink or default route.
- The server ingress ACL permits HTTP/HTTPS responses with the TCP established flag and ICMP echo replies to approved department networks. New server-initiated connections to clients are denied.
- Management ingress allows echo replies to IT and echo requests to its own gateway only. Device configuration uses the console; remote VTY access is disabled.
- DHCP requests are allowed for four client VLANs, and routed ingress ACLs end with an explicit deny.
- Trunk native VLANs match. VLAN 999 has no router IP. Host-facing ports use PortFast and BPDU Guard.

ACLs are stateless; the TCP established flag check is not a stateful firewall. Traffic between endpoints in one VLAN is switched locally and does not traverse the router ACL.

## Files and validation

- [R1](../configs/R1.txt), [SW1](../configs/SW1.txt), [SW2](../configs/SW2.txt): IOS configuration commands
- [Packet Tracer setup](packet-tracer.md): assembly and device verification
- [Connectivity cases](../design/connectivity_cases.json): expected allowed/denied connectivity
- [Policy validation](../reports/policy_validation.csv): results produced by the configuration-checking program

Run from the project root with Python 3.11 or later:

    python3 tools/build_configs.py
    python3 tools/validate_network.py
    python3 -m unittest discover -s tests -v

Automated checks parse the supplied IOS interface and ACL text and evaluate request and return packet decisions against 41 cases. They also check overlapping subnets, addresses, DHCP, trunk settings, access ports and parking VLAN configuration. These are configuration and packet-policy checks, not executed Cisco IOS packets. Packet Tracer device-level verification requires assembling and testing the topology in the application. No .pkt file or actual router command output has been recorded in this repository.

## References

- [Cisco: Inter-VLAN routing with an external router](https://www.cisco.com/c/en/us/support/docs/lan-switching/inter-vlan-routing/14976-50.html)
- [Cisco: Catalyst 2960 trunk configuration](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst2960/software/release/15-2_2_e/configuration/guide/b_1522e_2960_2960c_2960s_2960sf_2960p_cg/b_1522e_2960_2960c_2960s_2960sf_2960p_cg_chapter_01101.html)
- [Cisco: IOS DHCP server configuration](https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/ipaddr_dhcp/configuration/xe-2/dhcp-xe-2-book/config-dhcp-server-xe.html)
