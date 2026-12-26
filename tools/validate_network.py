#!/usr/bin/env python3
"""Validate addressing, interface assignments and packet decisions from IOS configuration."""
import csv
import ipaddress
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def design_from_disk():
    return json.loads((ROOT/"design/network.json").read_text())

def interface_blocks(text):
    blocks={}
    current=None
    for line in text.splitlines():
        if line.startswith("interface "):
            current=line.split(maxsplit=1)[1]; blocks[current]=[]
        elif current is not None and line.startswith(" "):
            blocks[current].append(line.strip())
        else:
            current=None
    return blocks

def acl_blocks(text):
    blocks={}
    current=None
    for line in text.splitlines():
        if line.startswith("ip access-list extended "):
            current=line.split()[-1];blocks[current]=[]
        elif current is not None and line.startswith((" permit "," deny ")):
            blocks[current].append(line.strip())
        else:
            current=None
    return blocks

@dataclass(frozen=True)
class Packet:
    source: str
    destination: str
    protocol: str
    source_port: int|None=None
    destination_port: int|None=None
    icmp_type: str|None=None
    established: bool=False

def address_match(tokens, index, address):
    token=tokens[index]
    addr=int(ipaddress.IPv4Address(address))
    if token=="any":
        return True,index+1
    if token=="host":
        return addr==int(ipaddress.IPv4Address(tokens[index+1])),index+2
    base=int(ipaddress.IPv4Address(token))
    wild=int(ipaddress.IPv4Address(tokens[index+1]))
    return (addr & (0xffffffff ^ wild))==(base & (0xffffffff ^ wild)),index+2

def rule_matches(rule,packet):
    tokens=rule.split()
    _,protocol=tokens[:2]
    if protocol not in ("ip",packet.protocol):
        return False
    match,index=address_match(tokens,2,packet.source)
    if not match:
        return False
    if index<len(tokens) and tokens[index]=="eq":
        if packet.source_port!=int(tokens[index+1]):
            return False
        index+=2
    match,index=address_match(tokens,index,packet.destination)
    if not match:
        return False
    if index<len(tokens) and tokens[index]=="eq":
        if packet.destination_port!=int(tokens[index+1]):
            return False
        index+=2
    for option in tokens[index:]:
        if option=="established" and not packet.established:
            return False
        if option in ("echo","echo-reply") and packet.icmp_type!=option:
            return False
        if option not in ("established","echo","echo-reply"):
            raise ValueError(f"Unsupported ACL option: {option}")
    return True

def permitted(rules,packet):
    for rule in rules:
        if rule_matches(rule,packet):
            return rule.startswith("permit ")
    return False

class Network:
    def __init__(self,design=None,router=None,switches=None):
        self.design=design or design_from_disk()
        self.router=router if router is not None else (ROOT/"configs/R1.txt").read_text()
        self.switches=switches if switches is not None else {s["name"]:(ROOT/f"configs/{s['name']}.txt").read_text() for s in self.design["switches"]}
        self.vlans={v["id"]:v for v in self.design["vlans"]}
        self.acls=acl_blocks(self.router)
        self.interfaces=interface_blocks(self.router)
        self.endpoints={h["name"]:(h["ip"],h["vlan"]) for h in self.design["hosts"]}
        self.endpoints.update({s["name"]:(s["management_ip"],99) for s in self.design["switches"]})
        self.endpoints.update({f"GW-{v['id']}":(v["gateway"],v["id"]) for v in self.vlans.values()})
    def validate(self):
        issues=[]
        def check(condition,message):
            if not condition: issues.append(message)
        nets={vid:ipaddress.ip_network(v["subnet"]) for vid,v in self.vlans.items()}
        for a,net in nets.items():
            for b,other in nets.items():
                if a<b:check(not net.overlaps(other),f"Overlapping VLANs {a}/{b}")
        addresses=set()
        for name,(address,vid) in self.endpoints.items():
            ip=ipaddress.ip_address(address);net=nets[vid]
            check(ip in net and ip not in (net.network_address,net.broadcast_address),f"Invalid host address: {name}")
            check(address not in addresses,f"Duplicate address: {address}")
            addresses.add(address)
        ports=set()
        for host in self.design["hosts"]:
            key=(host["switch"],host["port"])
            check(key not in ports,f"Duplicate port assignment: {key}");ports.add(key)
        trunk=self.design["router"]["trunk"]
        check("no shutdown" in self.interfaces.get(trunk,[]),"Router trunk not enabled")
        native=self.design["native_vlan"]
        check(f"encapsulation dot1Q {native} native" in self.interfaces.get(f"{trunk}.{native}",[]),"Incorrect router native VLAN")
        check("no ip address" in self.interfaces.get(f"{trunk}.{native}",[]),"Native VLAN must not be routed")
        for vid,vlan in self.vlans.items():
            body=self.interfaces.get(f"{trunk}.{vid}",[])
            check(f"encapsulation dot1Q {vid}" in body,f"Wrong router encapsulation for VLAN {vid}")
            check(f"ip address {vlan['gateway']} {nets[vid].netmask}" in body,f"Wrong gateway config for VLAN {vid}")
            check(f"ip access-group {vlan['acl']} in" in body,f"Missing inbound ACL for VLAN {vid}")
            check(bool(self.acls.get(vlan["acl"])) and self.acls[vlan["acl"]][-1]=="deny ip any any",f"Missing terminal deny for VLAN {vid}")
            if vlan["dhcp"]:
                n=nets[vid]
                check(f"ip dhcp excluded-address {n.network_address+1} {n.network_address+9}" in self.router,f"DHCP exclusions wrong for VLAN {vid}")
                pool=f"ip dhcp pool {vlan['name']}\n network {n.network_address} {n.netmask}\n default-router {vlan['gateway']}"
                check(pool in self.router,f"DHCP pool wrong for VLAN {vid}")
                check(permitted(self.acls.get(vlan["acl"],[]),Packet("0.0.0.0","255.255.255.255","udp",68,67)),f"DHCP blocked for VLAN {vid}")
        all_vlans=",".join(map(str,[*self.vlans,native]))
        for switch in self.design["switches"]:
            name=switch["name"];text=self.switches[name];blocks=interface_blocks(text)
            for vid in (*self.vlans,native):
                check(f"vlan {vid}\n" in text,f"{name} missing VLAN {vid}")
            for port in switch["trunks"]:
                body=blocks.get(port,[])
                for command in ("switchport mode trunk",f"switchport trunk native vlan {native}",f"switchport trunk allowed vlan {all_vlans}","no shutdown"):
                    check(command in body,f"{name} {port}: {command}")
            assigned={h["port"]:h for h in self.design["hosts"] if h["switch"]==name}
            for port,h in assigned.items():
                body=blocks.get(port,[])
                for cmd in ("switchport mode access",f"switchport access vlan {h['vlan']}","spanning-tree portfast","spanning-tree bpduguard enable","no shutdown"):
                    check(cmd in body,f"{name} {port}: {cmd}")
            for port in [f"FastEthernet0/{i}" for i in range(1,25)]+["GigabitEthernet0/1","GigabitEthernet0/2"]:
                if port not in assigned and port not in switch["trunks"]:
                    check("shutdown" in blocks.get(port,[]) and f"switchport access vlan {native}" in blocks.get(port,[]),f"Unused port not parked: {name} {port}")
            check(f"ip address {switch['management_ip']} {nets[99].netmask}" in blocks.get("Vlan99",[]),f"{name} management address")
            check(f"ip default-gateway {self.vlans[99]['gateway']}" in text,f"{name} management gateway")
        return issues
    def ingress(self,vlan,packet):
        trunk=self.design["router"]["trunk"]
        body=self.interfaces.get(f"{trunk}.{vlan}",[])
        acl=next((line.split()[2] for line in body if line.startswith("ip access-group ") and line.endswith(" in")),None)
        return acl is not None and permitted(self.acls.get(acl,[]),packet)
    def connection(self,source,destination,protocol,port=None):
        source_ip,source_vlan=self.endpoints[source]
        if destination not in self.endpoints:
            return False,"No connected destination or default route"
        dest_ip,dest_vlan=self.endpoints[destination]
        if source_vlan==dest_vlan and not destination.startswith("GW-"):
            return True,"Same VLAN; routed ACL is not traversed"
        if protocol=="icmp":
            request=Packet(source_ip,dest_ip,"icmp",icmp_type="echo")
            reply=Packet(dest_ip,source_ip,"icmp",icmp_type="echo-reply")
        elif protocol=="tcp":
            request=Packet(source_ip,dest_ip,"tcp",49152,port)
            reply=Packet(dest_ip,source_ip,"tcp",port,49152,established=True)
        else:
            raise ValueError("Only ICMP and TCP connectivity checks are supported")
        if not self.ingress(source_vlan,request):
            return False,f"Ingress ACL on VLAN {source_vlan} denied request"
        if destination.startswith("GW-"):
            return True,"Request permitted to router; router-generated reply"
        if not self.ingress(dest_vlan,reply):
            return False,f"Ingress ACL on VLAN {dest_vlan} denied return"
        return True,"Request and return path permitted"

def run_matrix(network=None):
    network=network or Network()
    issues=network.validate()
    if issues:
        raise ValueError("\n".join(issues))
    cases=json.loads((ROOT/"design/connectivity_cases.json").read_text())
    results=[]
    for case in cases:
        allowed,reason=network.connection(case["source"],case["destination"],case["protocol"],case.get("port"))
        results.append({**case,"observed_policy":"allow" if allowed else "deny","pass":allowed==(case["expected"]=="allow"),"reason":reason})
    return results

def main():
    results=run_matrix()
    output=ROOT/"reports/policy_validation.csv"
    columns=("id","source","destination","protocol","port","expected","observed_policy","pass","reason")
    with output.open("w",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,fieldnames=columns,lineterminator="\n")
        writer.writeheader();writer.writerows(results)
    passed=sum(row["pass"] for row in results)
    print(f"Configuration checks passed; {passed}/{len(results)} policy cases matched.")
    return 0 if passed==len(results) else 1

if __name__=="__main__":
    raise SystemExit(main())
