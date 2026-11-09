"""Optional Windows Native Wi-Fi BSS cache reader (stdlib ctypes only).

WlanGetNetworkBssList returns the driver's latest BSS observations, including
real RSSI (dBm). It does NOT force a new RF scan on every invocation.
On Windows builds that deny WLAN API reads, callers fall back to netsh.
"""
import ctypes as C
import sys
import uuid


class GUID(C.Structure):
    _fields_ = [('Data1', C.c_uint32), ('Data2', C.c_uint16), ('Data3', C.c_uint16), ('Data4', C.c_ubyte * 8)]


class DOT11_SSID(C.Structure):
    _fields_ = [('uSSIDLength', C.c_uint32), ('ucSSID', C.c_ubyte * 32)]


class WLAN_RATE_SET(C.Structure):
    _fields_ = [('uRateSetLength', C.c_uint32), ('usRateSet', C.c_uint16 * 126)]


class WLAN_BSS_ENTRY(C.Structure):
    _fields_ = [
        ('dot11Ssid', DOT11_SSID), ('uPhyId', C.c_uint32), ('dot11Bssid', C.c_ubyte * 6),
        ('dot11BssType', C.c_uint32), ('dot11BssPhyType', C.c_uint32), ('lRssi', C.c_int32),
        ('uLinkQuality', C.c_uint32), ('bInRegDomain', C.c_ubyte), ('usBeaconPeriod', C.c_uint16),
        ('ullTimestamp', C.c_uint64), ('ullHostTimestamp', C.c_uint64),
        ('usCapabilityInformation', C.c_uint16), ('ulChCenterFrequency', C.c_uint32),
        ('wlanRateSet', WLAN_RATE_SET), ('ulIeOffset', C.c_uint32), ('ulIeSize', C.c_uint32),
    ]


class WLAN_INTERFACE_INFO(C.Structure):
    _fields_ = [('InterfaceGuid', GUID), ('strInterfaceDescription', C.c_wchar * 256), ('isState', C.c_uint32)]


def channel_for_mhz(frequency):
    if frequency == 2484:
        return 14
    if 2412 <= frequency <= 2472:
        return (frequency - 2407) // 5
    if 5925 < frequency <= 7125:
        return (frequency - 5950) // 5
    if 5000 <= frequency < 5925:
        return (frequency - 5000) // 5
    return None


def list_interfaces():
    """Windows WLAN interface GUID/description/state; [] elsewhere or on access denial."""
    if sys.platform != 'win32':
        return []
    handle = C.c_void_p()
    interfaces = C.c_void_p()
    wlan = None
    try:
        wlan = C.WinDLL('wlanapi.dll')
        wlan.WlanOpenHandle.argtypes = [C.c_uint32,C.c_void_p,C.POINTER(C.c_uint32),C.POINTER(C.c_void_p)]
        wlan.WlanOpenHandle.restype = C.c_uint32
        wlan.WlanEnumInterfaces.argtypes = [C.c_void_p,C.c_void_p,C.POINTER(C.c_void_p)]
        wlan.WlanEnumInterfaces.restype = C.c_uint32
        wlan.WlanFreeMemory.argtypes = [C.c_void_p]
        wlan.WlanCloseHandle.argtypes = [C.c_void_p,C.c_void_p]
        version = C.c_uint32()
        if wlan.WlanOpenHandle(2,None,C.byref(version),C.byref(handle)) or wlan.WlanEnumInterfaces(handle,None,C.byref(interfaces)):
            return []
        if not interfaces.value:
            return []
        count = min(C.c_uint32.from_address(interfaces.value).value,32)
        result = []
        for i in range(count):
            inf = WLAN_INTERFACE_INFO.from_address(interfaces.value+8+i*C.sizeof(WLAN_INTERFACE_INFO))
            uid = str(uuid.UUID(bytes_le=C.string_at(C.byref(inf.InterfaceGuid),16)))
            result.append({'id':uid,'description':inf.strInterfaceDescription,
                           'name':inf.strInterfaceDescription,
                           'state':'connected' if inf.isState == 1 else 'disconnected'})
        return result
    except (OSError,ValueError,AttributeError):
        return []
    finally:
        try:
            if wlan and interfaces.value: wlan.WlanFreeMemory(interfaces)
            if wlan and handle.value: wlan.WlanCloseHandle(handle,None)
        except (OSError,AttributeError): pass


def read_bss(adapter_id=None):
    """List of AP dictionaries, or [] when unsupported/unavailable.

    Throws no exceptions. Function is inexpensive relative to an RF scan.
    Data freshness is entirely determined by the WLAN adapter/driver.
    """
    if sys.platform != 'win32':
        return []
    handle = C.c_void_p()
    interfaces = C.c_void_p()
    wlan = None
    try:
        wlan = C.WinDLL('wlanapi.dll')
        wlan.WlanOpenHandle.argtypes = [C.c_uint32, C.c_void_p, C.POINTER(C.c_uint32), C.POINTER(C.c_void_p)]
        wlan.WlanOpenHandle.restype = C.c_uint32
        wlan.WlanEnumInterfaces.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p)]
        wlan.WlanEnumInterfaces.restype = C.c_uint32
        wlan.WlanGetNetworkBssList.argtypes = [C.c_void_p, C.POINTER(GUID), C.c_void_p, C.c_uint32, C.c_int32, C.c_void_p, C.POINTER(C.c_void_p)]
        wlan.WlanGetNetworkBssList.restype = C.c_uint32
        wlan.WlanFreeMemory.argtypes = [C.c_void_p]
        wlan.WlanCloseHandle.argtypes = [C.c_void_p, C.c_void_p]
        ver = C.c_uint32()
        if wlan.WlanOpenHandle(2, None, C.byref(ver), C.byref(handle)) != 0:
            return []
        if wlan.WlanEnumInterfaces(handle, None, C.byref(interfaces)) != 0 or not interfaces.value:
            return []
        addr = interfaces.value
        count = min(C.c_uint32.from_address(addr).value, 32)
        stride = C.sizeof(WLAN_INTERFACE_INFO)
        item_offset = 8
        discovered = {}
        for i in range(count):
            iface = WLAN_INTERFACE_INFO.from_address(addr + item_offset + i * stride)
            guid = str(uuid.UUID(bytes_le=C.string_at(C.byref(iface.InterfaceGuid),16)))
            if adapter_id and guid.lower() != str(adapter_id).strip('{}').lower():
                continue
            bss = C.c_void_p()
            try:
                # dot11_BSS_type_any = 3; no SSID filter and no security filter.
                if wlan.WlanGetNetworkBssList(handle, C.byref(iface.InterfaceGuid), None, 3, 0, None, C.byref(bss)) != 0 or not bss.value:
                    continue
                header_addr = bss.value
                total_size = C.c_uint32.from_address(header_addr).value
                number = min(C.c_uint32.from_address(header_addr + 4).value, 2048)
                base = header_addr + 8
                size = C.sizeof(WLAN_BSS_ENTRY)
                if total_size < 8 or number * size > total_size - 8:
                    continue
                for j in range(number):
                    entry = WLAN_BSS_ENTRY.from_address(base + j * size)
                    if not -110 <= entry.lRssi <= -5:
                        continue
                    freq = round(entry.ulChCenterFrequency / 1000)
                    if not 2400 <= freq <= 7130:
                        continue
                    bssid = ':'.join(f'{b:02X}' for b in entry.dot11Bssid)
                    name = bytes(entry.dot11Ssid.ucSSID[:min(32,entry.dot11Ssid.uSSIDLength)]).decode('utf-8', 'replace').strip()
                    result = {'ssid': name or '(скрытая сеть)', 'bssid': bssid,
                              'dbm': float(entry.lRssi), 'frequency': freq,
                              'channel': channel_for_mhz(freq), 'estimated': False, 'adapter_id': guid}
                    if bssid not in discovered or result['dbm'] > discovered[bssid]['dbm']:
                        discovered[bssid] = result
            finally:
                if bss.value:
                    wlan.WlanFreeMemory(bss)
        return list(discovered.values())
    except (OSError, ValueError, AttributeError):
        return []
    finally:
        try:
            if wlan and interfaces.value:
                wlan.WlanFreeMemory(interfaces)
            if wlan and handle.value:
                wlan.WlanCloseHandle(handle, None)
        except (OSError, AttributeError):
            pass
