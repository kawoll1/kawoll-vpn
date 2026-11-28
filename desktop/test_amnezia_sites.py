import unittest

from desktop.kawollvpn import routes


class AmneziaSitesTests(unittest.TestCase):
    def test_import_uses_explicit_ips_and_preserves_network_prefixes(self):
        self.assertEqual(routes.import_amnezia_sites('''[
          {"hostname":"service.example","ips":["192.0.2.7","2001:db8::7"],"ip":"192.0.2.7"},
          {"hostname":"198.51.100.0/24","ips":[],"ip":""},
          {"hostname":"other.example"}
        ]'''), '192.0.2.7\n2001:db8::7\n198.51.100.0/24\nother.example')

    def test_invalid_entries_do_not_partially_import(self):
        for text in ('[]', '{}', '["192.0.2.1"]', '[{"hostname":"example.org","ips":["not-an-ip.example"]}]'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                routes.import_amnezia_sites(text)

    def test_merging_keeps_entries_and_deduplicates(self):
        self.assertEqual(routes.import_amnezia_sites('[{"hostname":"203.0.113.1"}]',
                                                     '203.0.113.1, EXAMPLE.ORG'),
                         '203.0.113.1\nexample.org')
