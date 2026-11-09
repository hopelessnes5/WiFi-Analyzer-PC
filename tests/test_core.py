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
        bss=[{'ssid':'MyNet','bssid':'12:34:56:78:9A:BC','dbm':-57.,'frequency':5220,'channel':44},
             {'ssid':'MyNet','bssid':'12:34:56:78:9A:BD','dbm':-67.,'frequency':5180,'channel':36},
             {'ssid':'WiFi-6E','bssid':'02:11:22:33:44:55','dbm':-52.,'frequency':6135,'channel':37}]
        with patch.object(app.native_wifi, 'active_scan', return_value={'networks':bss,'status':'completed','driver_scan_completed':True,'error':None}):
            networks, error=app.windows_scan()
        self.assertIsNone(error)
        self.assertEqual(len(networks),3)
        self.assertEqual(networks[0]['frequency'],5220)
        self.assertEqual(networks[0]['dbm'],-57)
        self.assertFalse(networks[0]['estimated'])
        self.assertEqual(networks[2]['band'],'6 GHz')
        self.assertEqual(networks[2]['frequency'],6135)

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

class TestFastMonitoring(unittest.TestCase):
    def test_windows_native_bss_layout(self):
        import ctypes
        import native_wifi
        self.assertEqual(ctypes.sizeof(native_wifi.WLAN_BSS_ENTRY), 360)
        self.assertEqual(native_wifi.WLAN_BSS_ENTRY.ulChCenterFrequency.offset, 92)
        self.assertEqual(native_wifi.WLAN_BSS_ENTRY.ulIeSize.offset, 356)
        self.assertEqual(native_wifi.channel_for_mhz(2412), 1)
        self.assertEqual(native_wifi.channel_for_mhz(5180), 36)
        self.assertEqual(native_wifi.channel_for_mhz(6135), 37)

    def test_native_rssi_replaces_approximation(self):
        bss = [{'ssid':'MyNet','bssid':'12:34:56:78:9A:BC','dbm':-57.0,'frequency':5220,'channel':44,'estimated':False}]
        with patch.object(app, 'PLATFORM', 'windows'), patch.object(app.native_wifi, 'active_scan',
                    return_value={'networks':bss,'status':'completed','driver_scan_completed':True,'error':None}):
            result, error = app.get_scan()
        target = next(n for n in result if n['bssid'] == '12:34:56:78:9A:BC')
        self.assertEqual(target['dbm'], -57.0)
        self.assertFalse(target['estimated'])

    def test_live_signal_reports_multiple_bss_observations(self):
        bss = [{'bssid':'12:34:56:78:9A:BC','dbm':-53.0, 'frequency':5220, 'channel':44}]
        link={'ssid':'MyNet','bssid':'12:34:56:78:9A:BC','signal_percent':80,
              'dbm':-54.0,'link_rx_mbps':300,'link_tx_mbps':300}
        with patch.object(app, 'PLATFORM', 'windows'), \
             patch.object(app.native_wifi, 'current_connection', return_value=link), \
             patch.object(app.native_wifi, 'read_bss', return_value=bss):
            signal = app.live_signal()
        self.assertEqual(signal['connected']['dbm'], -53.0)
        self.assertFalse(signal['estimated'])
        self.assertEqual(len(signal['network_updates']), 1)

    def test_full_scan_cache_responds_without_waiting(self):
        import time
        cache = app.ScanCache(4)
        with patch.object(app, 'snapshot', side_effect=lambda: (time.sleep(0.3) or {
            'timestamp':'2026-11-07T00:00:00Z','networks':[], 'error':'test'})):
            cache.start()
            begin = time.monotonic()
            value = cache.get()
            elapsed = time.monotonic()-begin
            self.assertLess(elapsed, .08)
            self.assertTrue(value['scan_in_progress'])
            cache.stop.set()
            cache.wake.set()
            cache.thread.join(1)
