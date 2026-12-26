#!/usr/bin/env python3
"""Build IOS configuration text and addressing tables from the network inventory."""
import csv
import ipaddress
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def load_design():
    return json.loads((ROOT/"design/network.json").read_text())

def subnet(vlan):
    return ipaddress.ip_network(vlan["subnet"])

def network_spec(vlan):
    net=subnet(vlan)
    return f"{net.network_address} {net.hostmask}"

def write_csv(path, columns, rows):
    with path.open("w",encoding="utf-8",newline="") as handle:
        writer=csv.writer(handle,lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)

def acl_lines(vlan, vlans, server):
    vid=vlan["id"]
    source=network_spec(vlan)
    lines=[f"ip access-list extended {vlan['acl']}"]
    if vlan["dhcp"]:
        lines += [" permit udp any eq 68 any eq 67"]
    lines += [f" permit icmp {source} host {vlan['gateway']} echo"]
    if vid in (10,20,30):
        lines += [f" permit tcp {source} host {server} eq 80",
                  f" permit tcp {source} host {server} eq 443",
                  f" permit icmp {source} host {server} echo"]
    if vid==30:
        lines.append(f" permit icmp {source} {network_spec(vlans[99])} echo")
    if vid==50:
        for client_id in (10,20,30):
            target=network_spec(vlans[client_id])
            lines += [f" permit tcp host {server} eq 80 {target} established",
                      f" permit tcp host {server} eq 443 {target} established",
                      f" permit icmp host {server} {target} echo-reply"]
    if vid==99:
        lines.append(f" permit icmp {source} {network_spec(vlans[30])} echo-reply")
    lines += [" deny ip any any"," exit","!"]
    return lines

def router_config(design):
    vlans={v["id"]:v for v in design["vlans"]}
    server=next(h["ip"] for h in design["hosts"] if h["name"]=="APP-01")
    trunk=design["router"]["trunk"]
    lines=["enable","configure terminal","hostname R1","no ip domain-lookup","!"]
    for vlan in vlans.values():
        lines.extend(acl_lines(vlan,vlans,server))
    for vlan in vlans.values():
        net=subnet(vlan)
        if vlan["dhcp"]:
            lines += [f"ip dhcp excluded-address {net.network_address+1} {net.network_address+9}",
                      f"ip dhcp pool {vlan['name']}",
                      f" network {net.network_address} {net.netmask}",
                      f" default-router {vlan['gateway']}"," exit","!"]
    lines += [f"interface {trunk}"," description 802.1Q trunk to SW1"," no ip address"," no shutdown"," exit","!"]
    for vlan in vlans.values():
        lines += [f"interface {trunk}.{vlan['id']}", f" description {vlan['name']}",
                  f" encapsulation dot1Q {vlan['id']}",f" ip address {vlan['gateway']} {subnet(vlan).netmask}",
                  f" ip access-group {vlan['acl']} in"," exit","!"]
    lines += [f"interface {trunk}.{design['native_vlan']}",f" encapsulation dot1Q {design['native_vlan']} native",
              " no ip address"," exit","!","interface GigabitEthernet0/1"," shutdown"," exit",
              "interface GigabitEthernet0/2"," shutdown"," exit","!","line vty 0 4"," transport input none"," exit",
              "line vty 5 15"," transport input none"," exit","end","write memory"]
    return "\n".join(lines)+"\n"

def switch_config(design,switch):
    vlan_ids=[v["id"] for v in design["vlans"]]+[design["native_vlan"]]
    allowed=",".join(map(str,vlan_ids))
    name=switch["name"]
    lines=["enable","configure terminal",f"hostname {name}","no ip domain-lookup","!"]
    for vlan in design["vlans"]+[{"id":design["native_vlan"],"name":"PARKING"}]:
        lines += [f"vlan {vlan['id']}",f" name {vlan['name']}"," exit","!"]
    for port in switch["trunks"]:
        lines += [f"interface {port}"," switchport mode trunk",
                  f" switchport trunk native vlan {design['native_vlan']}",f" switchport trunk allowed vlan {allowed}",
                  " no shutdown"," exit","!"]
    hosts=[h for h in design["hosts"] if h["switch"]==name]
    used={h["port"] for h in hosts}|set(switch["trunks"])
    for host in hosts:
        lines += [f"interface {host['port']}",f" description {host['name']}"," switchport mode access",
                  f" switchport access vlan {host['vlan']}"," spanning-tree portfast"," spanning-tree bpduguard enable",
                  " no shutdown"," exit","!"]
    # Disable each unused port explicitly so the config is easy to audit.
    for port in [f"FastEthernet0/{i}" for i in range(1,25)]+["GigabitEthernet0/1","GigabitEthernet0/2"]:
        if port not in used:
            lines += [f"interface {port}"," switchport mode access",
                      f" switchport access vlan {design['native_vlan']}"," shutdown"," exit","!"]
    management=next(v for v in design["vlans"] if v["id"]==99)
    lines += ["interface Vlan1"," no ip address"," shutdown"," exit","!",
              "interface Vlan99",f" ip address {switch['management_ip']} {subnet(management).netmask}",
              " no shutdown"," exit",f"ip default-gateway {management['gateway']}","!",
              "line vty 0 15"," transport input none"," exit","end","write memory"]
    return "\n".join(lines)+"\n"

def build():
    design=load_design(); by_id={v["id"]:v for v in design["vlans"]}
    (ROOT/"configs/R1.txt").write_text(router_config(design))
    for switch in design["switches"]:
        (ROOT/f"configs/{switch['name']}.txt").write_text(switch_config(design,switch))
    rows=[]
    for v in design["vlans"]:
        net=subnet(v)
        rows.append((v["id"],v["name"],v["subnet"],str(net.netmask),str(net.broadcast_address),v["gateway"],
                     str(net.network_address+10) if v["dhcp"] else "",str(net.broadcast_address-1) if v["dhcp"] else ""))
    write_csv(ROOT/"design/addressing.csv",("vlan","name","subnet","mask","broadcast","gateway","dhcp_start","dhcp_end"),rows)
    write_csv(ROOT/"design/ports.csv",("device","interface","peer","peer_interface","mode","vlan"),
              [(t["a"],t["a_port"],t["b"],t["b_port"],"trunk","all listed") for t in design["trunks"]]+
              [(h["switch"],h["port"],h["name"],"FastEthernet0","access",h["vlan"]) for h in design["hosts"]])
    write_csv(ROOT/"design/endpoints.csv",("device","vlan","address","mask","gateway","method"),
              [(h["name"],h["vlan"],h["ip"],str(subnet(by_id[h["vlan"]]).netmask),by_id[h["vlan"]]["gateway"],h["method"]) for h in design["hosts"]]+
              [(s["name"],99,s["management_ip"],str(subnet(by_id[99]).netmask),by_id[99]["gateway"],"Static") for s in design["switches"]])
if __name__=="__main__":
    build()
