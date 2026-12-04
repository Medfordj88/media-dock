import unittest
from relay.desktop import local_services

class DesktopTests(unittest.TestCase):
    def test_only_loopback_http_ports(self):
        config={"server_host":"127.0.0.1","services":[
            {"name":"Radarr","url":"http://{host}:7878"},
            {"name":"External","url":"http://example.com:8080"},
            {"name":"TLS","url":"https://127.0.0.1:443"},
        ]}
        self.assertEqual(local_services(config),[("Radarr",7878)])

if __name__=="__main__":
    unittest.main()
