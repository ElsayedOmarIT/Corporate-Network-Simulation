import unittest
import copy
from pathlib import Path
from tools.build_configs import load_design,router_config,switch_config
from tools.validate_network import Network,Packet,permitted,run_matrix

ROOT=Path(__file__).resolve().parents[1]

class NetworkTests(unittest.TestCase):
    def setUp(self):self.net=Network()
    def test_configuration_integrity(self):self.assertEqual(self.net.validate(),[])
    def test_inventory_counts(self):
        self.assertEqual(len(self.net.design["vlans"]),6)
        self.assertEqual(len(self.net.design["switches"]),2)
        self.assertEqual(len(self.net.design["hosts"]),9)
    def test_config_reproducibility(self):
        d=load_design()
        self.assertEqual(router_config(d),(ROOT/"configs/R1.txt").read_text())
        for s in d["switches"]:
            self.assertEqual(switch_config(d,s),(ROOT/f"configs/{s['name']}.txt").read_text())
    def test_all_cases(self):
        results=run_matrix(self.net)
        self.assertGreaterEqual(len(results),40)
        self.assertTrue(all(row["pass"] for row in results))
    def test_missing_native_vlan(self):
        net=Network(router=self.net.router.replace("encapsulation dot1Q 999 native","encapsulation dot1Q 999"))
        self.assertIn("Incorrect router native VLAN",net.validate())
    def test_mismatched_switch_trunk(self):
        sw=copy.deepcopy(self.net.switches)
        sw["SW2"]=sw["SW2"].replace("switchport trunk allowed vlan 10,20,30,40,50,99,999","switchport trunk allowed vlan 10,20,30,50,99,999")
        self.assertTrue(any("allowed vlan" in issue for issue in Network(switches=sw).validate()))
    def test_wrong_access_vlan(self):
        sw=copy.deepcopy(self.net.switches)
        sw["SW1"]=sw["SW1"].replace("switchport access vlan 10","switchport access vlan 20",1)
        self.assertTrue(any("FastEthernet0/1" in issue for issue in Network(switches=sw).validate()))
    def test_bad_duplicate_host(self):
        d=copy.deepcopy(self.net.design)
        d["hosts"][1]["ip"]=d["hosts"][0]["ip"]
        self.assertTrue(any("Duplicate address" in issue for issue in Network(design=d).validate()))
    def test_dhcp_initial_broadcast(self):
        for vid in (10,20,30,40):
            self.assertTrue(self.net.ingress(vid,Packet("0.0.0.0","255.255.255.255","udp",68,67)))
    def test_acl_order_first_match(self):
        rules=["deny ip any any","permit ip any any"]
        self.assertFalse(permitted(rules,Packet("10.40.10.10","10.40.50.10","icmp",icmp_type="echo")))
    def test_tcp_return_must_be_established(self):
        self.assertTrue(self.net.ingress(50,Packet("10.40.50.10","10.40.10.10","tcp",80,49152,established=True)))
        self.assertFalse(self.net.ingress(50,Packet("10.40.50.10","10.40.10.10","tcp",80,49152)))
    def test_guest_source_cannot_spoof_hr_address(self):
        self.assertFalse(self.net.ingress(40,Packet("10.40.10.10","10.40.50.10","tcp",49152,80)))
    def test_return_acl_removal_detected(self):
        changed=self.net.router.replace(" permit tcp host 10.40.50.10 eq 80 10.40.10.0 0.0.0.31 established\n","")
        net=Network(router=changed)
        allowed,reason=net.connection("HR-01","APP-01","tcp",80)
        self.assertFalse(allowed);self.assertIn("denied return",reason)
    def test_same_vlan_does_not_traverse_acl(self):
        self.assertTrue(self.net.connection("GUEST-01","GUEST-02","icmp")[0])
    def test_no_external_route(self):
        self.assertFalse(self.net.connection("GUEST-01","203.0.113.80","tcp",443)[0])
if __name__=="__main__":
    unittest.main()
