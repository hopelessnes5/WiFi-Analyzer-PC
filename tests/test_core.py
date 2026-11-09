"""Run from project directory: python -m unittest discover -s tests -v"""
import unittest
from unittest.mock import patch
import app

WINDOWS_RESULT = '''
Interface name : Wi-Fi
SSID 1 : MyNet
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    BSSID 1                 : 12:34:56:78:9A:BC
         Signal             : 80%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 44
    BSSID 2                 : 12:34:56:78:9A:BD
         Signal             : 60%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 36
SSID 2 : WiFi-6E
    Authentication          : WPA3-Personal
    BSSID 1                 : 02:11:22:33:44:55
         Signal             : 92%
         Band               : 6 GHz
         Channel            : 37
'''

class TestWiFiCore(unittest.TestCase):
    def test_split_nmcli(self):
        line=r'*:Home\:Office:AA\:BB\:CC\:DD\:EE\:FF:36:5180 MHz:71:WPA2 WPA3'
        fields=app.split_nmcli(line)
        self.assertEqual(fields, ['*','Home:Office','AA:BB:CC:DD:EE:FF','36','5180 MHz','71','WPA2 WPA3'])

    def test_windows_scan_multiple_bssid_and_6ghz(self):
        with patch.object(app,'command', return_value=(WINDOWS_RESULT, 0)):
            networks, error=app.windows_scan()
        self.assertIsNone(error)
        self.assertEqual(len(networks),3)
        self.assertEqual(networks[0]['frequency'],5220)
        self.assertEqual(networks[0]['dbm'],-60)
        self.assertTrue(networks[0]['estimated'])
        self.assertEqual(networks[2]['band'],'6 GHz')
        self.assertEqual(networks[2]['frequency'],6135)
        self.assertEqual(networks[2]['security'],'WPA3-Personal')

    def test_channel_score_favors_uncrowded_channels(self):
        nets=[app.normalize_network('Crowded', 'AA:BB:CC:11:22:33', -40, 6, 2437),
              app.normalize_network('Crowded2','AA:BB:CC:11:22:44', -55, 6, 2437)]
        scores=app.channel_scores(nets)['2.4 GHz']
        self.assertTrue(scores[0]['channel'] in (1,11))
        self.assertLess(next(s['score'] for s in scores if s['channel']==6),scores[0]['score'])

    def test_rssi_estimate_and_hidden(self):
        n=app.normalize_network('', '00-11-22-33-44-55', 70, 11, 2462)
        self.assertEqual(n['ssid'],'(скрытая сеть)')
        self.assertEqual(n['bssid'],'00:11:22:33:44:55')
        self.assertEqual(n['dbm'],-65)
        self.assertEqual(n['band'],'2.4 GHz')

if __name__=='__main__':unittest.main()
