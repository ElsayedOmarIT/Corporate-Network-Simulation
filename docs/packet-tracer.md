# Packet Tracer setup and device verification

Use Cisco Packet Tracer from Cisco Networking Academy. The network is isolated; no real interfaces or credentials are required. Use a version supporting the specified devices.

## Assembly

1. Start a blank workspace. Add one **2911 router** (R1), two **2960-24TT switches** (SW1, SW2), eight **PC-PT** devices and one **Server-PT** (APP-01).
2. Connect R1 GigabitEthernet0/0 to SW1 GigabitEthernet0/1. Connect SW1 GigabitEthernet0/2 to SW2 GigabitEthernet0/1. Use Automatically Choose Connection Type for these links.
3. Attach endpoints with copper straight-through cables, using their FastEthernet0 ports. On SW1: HR-01 Fa0/1, HR-02 Fa0/2, FIN-01 Fa0/3, FIN-02 Fa0/4, APP-01 Fa0/5. On SW2: IT-01 Fa0/1, IT-02 Fa0/2, GUEST-01 Fa0/3, GUEST-02 Fa0/4.
4. Open R1 CLI, answer **no** to the initial configuration dialog if prompted, then paste the commands in [R1.txt](../configs/R1.txt). On each switch, paste its configuration from [SW1.txt](../configs/SW1.txt) or [SW2.txt](../configs/SW2.txt). Paste in sections if the CLI buffers commands. If a command is rejected, inspect the current configuration mode and device interface names. Do not ignore syntax errors. Disable all available VTY lines; if a line range differs, check show line.
5. On APP-01, Desktop → IP Configuration: IP 10.40.50.10, mask 255.255.255.240, gateway 10.40.50.1. Open Services → HTTP and enable HTTP and HTTPS if the version provides both. Use IP-based access; DNS is not required.
6. On each PC, Desktop → IP Configuration → DHCP. Wait until a valid lease arrives and verify its subnet. The switches' management addresses are set by the IOS files.
7. Save the project as corporate-network.pkt after Packet Tracer has created it.

## Verification commands

On R1 (privileged EXEC):

    show ip interface brief
    show ip route
    show ip dhcp pool
    show ip dhcp binding
    show access-lists
    show running-config

On SW1 and SW2:

    show vlan brief
    show interfaces trunk
    show ip interface brief
    show spanning-tree
    show running-config

Confirm six routed VLAN interfaces are enabled, six connected subnets exist, DHCP bindings match client VLANs, native VLAN is 999 on every trunk, and unused access ports are shutdown. No default route is expected. The native subinterface has no IP address intentionally.

## Connectivity procedure

Use each PC's Command Prompt for ipconfig and ping; use the Web Browser for http://10.40.50.10 and, if available, https://10.40.50.10. Use actual DHCP addresses shown by ipconfig for endpoint destinations. Repeat the first ping if ARP resolution causes an initial timeout.

| Test | Expected observation |
|---|---|
| Each PC obtains DHCP | Correct subnet and gateway |
| HR, Finance, IT and Guest ping own gateway | Reply |
| Two endpoints in the same VLAN ping one another | Reply |
| HR and Finance ping each other | No reply |
| HR, Finance and IT reach APP-01 by HTTP | Page loads |
| HTTPS to APP-01 | Page loads if service is enabled and supported |
| Guest accesses APP-01 or staff VLAN | Blocked |
| IT pings SW1 10.40.99.2 and SW2 10.40.99.3 | Reply |
| HR, Finance or Guest pings management interfaces | Blocked |
| Guest routes to external destination | No route |

Check show access-lists counters after tests, and use Packet Tracer Simulation mode to inspect the packet route. Record actual observations separately from the policy validation CSV. The included automated report is not a record of Packet Tracer activity.

## Troubleshooting

| Symptom | Inspect | Correction |
|---|---|---|
| DHCP fails | Router subinterface, inbound ACL, DHCP pool, trunk allowed VLAN | Restore client VLAN, matching gateway and DHCP permit |
| Same-VLAN ping fails | Switch link, VLAN membership, access port, endpoint masks | Correct cabling and access VLAN |
| Inter-VLAN server access fails | Routing table, subinterfaces, ACL counters, server default gateway | Correct 802.1Q and request/return policy or server gateway |
| Allowed ping fails on first attempt | ARP table and link state | Retry after ARP and spanning-tree convergence |
| IT cannot ping management | Management SVI, VLAN 99 trunk, switch gateway, return ACL | Restore VLAN 99 connectivity and echo-reply permit |
| Guest accesses internal service | ACL attachment and order on Guest subinterface | Restore inbound GUEST-IN ACL; verify explicit deny |
| Native VLAN mismatch | Show interfaces trunk on both ends | Set native 999 consistently |
| HTTP works but HTTPS fails | Server service settings | Enable HTTPS where supported; distinguish service from ACL policy |
