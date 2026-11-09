"""Optional Windows Native Wi-Fi BSS cache reader (stdlib ctypes only).

WlanGetNetworkBssList returns the driver's latest BSS observations, including
real RSSI (dBm). It does NOT force a new RF scan on every invocation.
Windows location permissions and driver restrictions can prevent WLAN API reads.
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


def security_from_ies(capability, ies):
    """Basic RSN/WPA classification from management-frame information elements."""
    rsn = None; has_wpa = False
    i = 0
    while i + 2 <= len(ies):
        eid, length = ies[i], ies[i+1]
        i += 2
        if i + length > len(ies): break
        payload = ies[i:i+length]; i += length
        if eid == 48: rsn = payload
        if eid == 221 and payload.startswith(b'\x00\x50\xf2\x01'): has_wpa = True
    if rsn is not None:
        if b'\x00\x0f\xac\x08' in rsn or b'\x00\x0f\xac\x12' in rsn:
            return 'WPA3 / RSN'
        return 'WPA2 / RSN'
    if has_wpa: return 'WPA'
    if capability & 0x10: return 'WEP / защита неизвестна'
    return 'Открытая'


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
                    # IE bytes are pointed to by offset relative to this BSS entry.
                    entry_addr = base + j * size
                    ie_start = entry_addr + entry.ulIeOffset
                    ies = b''
                    if (entry.ulIeOffset >= size and entry.ulIeSize <= 65536
                            and ie_start >= header_addr and ie_start + entry.ulIeSize <= header_addr + total_size):
                        ies = C.string_at(ie_start, entry.ulIeSize)
                    security = security_from_ies(entry.usCapabilityInformation, ies)
                    result = {'ssid': name or '(скрытая сеть)', 'bssid': bssid,
                              'dbm': float(entry.lRssi), 'frequency': freq,
                              'channel': channel_for_mhz(freq), 'estimated': False, 'adapter_id': guid,
                              'security': security}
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

# Active scan and current link queries. The supported driver interface is
# WlanScan / WlanQueryInterface; no netsh or packet monitor is required.
import threading

class WLAN_NOTIFICATION_DATA(C.Structure):
    _fields_ = [('NotificationSource', C.c_uint32), ('NotificationCode', C.c_uint32),
                ('InterfaceGuid', GUID), ('dwDataSize', C.c_uint32), ('pData', C.c_void_p)]

class WLAN_ASSOCIATION_ATTRIBUTES(C.Structure):
    _fields_ = [('dot11Ssid', DOT11_SSID), ('dot11Bssid', C.c_ubyte * 6),
                ('dot11BssType', C.c_uint32), ('dot11BssPhyType', C.c_uint32),
                ('uDot11PhyIndex', C.c_uint32), ('wlanSignalQuality', C.c_uint32),
                ('ulRxRate', C.c_uint32), ('ulTxRate', C.c_uint32)]

class WLAN_SECURITY_ATTRIBUTES(C.Structure):
    _fields_ = [('bSecurityEnabled', C.c_int32), ('bOneXEnabled', C.c_int32),
                ('dot11AuthAlgorithm', C.c_uint32), ('dot11CipherAlgorithm', C.c_uint32)]

class WLAN_CONNECTION_ATTRIBUTES(C.Structure):
    _fields_ = [('isState', C.c_uint32), ('wlanConnectionMode', C.c_uint32),
                ('strProfileName', C.c_wchar * 256), ('wlanAssociationAttributes', WLAN_ASSOCIATION_ATTRIBUTES),
                ('wlanSecurityAttributes', WLAN_SECURITY_ATTRIBUTES)]


def _wlan_api():
    wlan = C.WinDLL('wlanapi.dll')
    wlan.WlanOpenHandle.argtypes = [C.c_uint32, C.c_void_p, C.POINTER(C.c_uint32), C.POINTER(C.c_void_p)]
    wlan.WlanOpenHandle.restype = C.c_uint32
    wlan.WlanCloseHandle.argtypes = [C.c_void_p, C.c_void_p]
    wlan.WlanCloseHandle.restype = C.c_uint32
    wlan.WlanEnumInterfaces.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p)]
    wlan.WlanEnumInterfaces.restype = C.c_uint32
    wlan.WlanFreeMemory.argtypes = [C.c_void_p]
    wlan.WlanScan.argtypes = [C.c_void_p, C.POINTER(GUID), C.c_void_p, C.c_void_p, C.c_void_p]
    wlan.WlanScan.restype = C.c_uint32
    wlan.WlanQueryInterface.argtypes = [C.c_void_p, C.POINTER(GUID), C.c_uint32, C.c_void_p,
                                         C.POINTER(C.c_uint32), C.POINTER(C.c_void_p), C.c_void_p]
    wlan.WlanQueryInterface.restype = C.c_uint32
    return wlan


def _for_each_interface(wlan, handle, adapter_id):
    addr = C.c_void_p()
    rc = wlan.WlanEnumInterfaces(handle, None, C.byref(addr))
    if rc or not addr.value:
        return [], rc
    try:
        count = min(C.c_uint32.from_address(addr.value).value, 32)
        items = []
        for i in range(count):
            info = WLAN_INTERFACE_INFO.from_address(addr.value + 8 + i * C.sizeof(WLAN_INTERFACE_INFO))
            uid = str(uuid.UUID(bytes_le=C.string_at(C.byref(info.InterfaceGuid), 16)))
            if not adapter_id or uid.casefold() == str(adapter_id).strip('{}').casefold():
                guid = GUID.from_buffer_copy(C.string_at(C.byref(info.InterfaceGuid), 16))
                items.append((uid, guid, info.isState))
        return items, 0
    finally:
        wlan.WlanFreeMemory(addr)


def active_scan(adapter_id=None, timeout=5):
    """Request a *real* WLAN scan, wait for ACM completion, then read BSS cache.

    Returns {'networks': [...], 'status': 'completed'|'timeout'|'failed',
             'error': ..., 'driver_scan_completed': bool}. A timeout is explicitly
    not represented as a fresh measurement. Zero results may be a valid scan.
    """
    if sys.platform != 'win32':
        return {'networks': [], 'status': 'unsupported', 'error': 'Native Wi-Fi доступен только в Windows',
                'driver_scan_completed': False}
    wlan = None
    handle = C.c_void_p()
    try:
        wlan = _wlan_api()
        ver = C.c_uint32()
        rc = wlan.WlanOpenHandle(2, None, C.byref(ver), C.byref(handle))
        if rc:
            raise OSError(f'WlanOpenHandle: ошибка Windows {rc}')
        interfaces, rc = _for_each_interface(wlan, handle, adapter_id)
        if rc:
            raise OSError(f'WlanEnumInterfaces: ошибка Windows {rc}')
        if not interfaces:
            raise OSError('Выбранный Wi-Fi-адаптер не обнаружен')
        # Source ACM = 8; ACM scan_complete = 7; scan_fail = 8.
        callback_type = C.WINFUNCTYPE(None, C.POINTER(WLAN_NOTIFICATION_DATA), C.c_void_p)
        pending = {uid: threading.Event() for uid, _, _ in interfaces}
        outcomes = {}

        @callback_type
        def on_event(pointer, context):
            try:
                entry = pointer.contents
                uid = str(uuid.UUID(bytes_le=C.string_at(C.byref(entry.InterfaceGuid), 16)))
                if entry.NotificationSource == 8 and entry.NotificationCode in (7, 8) and uid in pending:
                    outcomes[uid] = entry.NotificationCode == 7
                    pending[uid].set()
            except Exception:
                return

        wlan.WlanRegisterNotification.argtypes = [C.c_void_p, C.c_uint32, C.c_int32,
                    callback_type, C.c_void_p, C.c_void_p, C.POINTER(C.c_uint32)]
        wlan.WlanRegisterNotification.restype = C.c_uint32
        previous = C.c_uint32()
        rc = wlan.WlanRegisterNotification(handle, 8, False, on_event, None, None, C.byref(previous))
        if rc:
            raise OSError(f'WlanRegisterNotification: ошибка Windows {rc}')
        try:
            requested = []
            errors = []
            for uid, guid, _ in interfaces:
                rc = wlan.WlanScan(handle, C.byref(guid), None, None, None)
                if rc:
                    errors.append(f'{uid}: WlanScan код {rc}')
                else:
                    requested.append(uid)
            # Wait separately, bounded by the same total deadline.
            import time
            deadline = time.monotonic() + max(1, min(7, float(timeout)))
            for uid in requested:
                pending[uid].wait(max(0, deadline - time.monotonic()))
            completed = bool(requested) and all(outcomes.get(x, False) for x in requested)
            state = ('completed' if completed else 'failed' if errors or any(x in outcomes and not outcomes[x] for x in requested) else 'timeout')
            if state == 'timeout':
                errors.append('Нет уведомления о завершении сканирования; данные BSS могут быть из кэша драйвера')
            if state == 'failed' and not errors:
                errors.append('Драйвер сообщил об ошибке активного сканирования')
            # Result BSS read remains valid even on scan failure, but must be flagged stale.
            return {'networks': read_bss(adapter_id), 'status': state,
                    'driver_scan_completed': completed, 'error': '; '.join(errors) if errors else None}
        finally:
            wlan.WlanRegisterNotification(handle, 0, False, on_event, None, None, C.byref(C.c_uint32()))
    except (OSError, ValueError, AttributeError) as exc:
        return {'networks': read_bss(adapter_id), 'status': 'failed',
                'driver_scan_completed': False, 'error': str(exc)}
    finally:
        if wlan and handle.value:
            wlan.WlanCloseHandle(handle, None)


def current_connection(adapter_id=None):
    """Query physical association, link speeds, and quality without netsh."""
    if sys.platform != 'win32':
        return None
    wlan = None
    handle = C.c_void_p()
    try:
        wlan = _wlan_api()
        ver = C.c_uint32()
        if wlan.WlanOpenHandle(2, None, C.byref(ver), C.byref(handle)):
            return None
        interfaces, rc = _for_each_interface(wlan, handle, adapter_id)
        if rc: return None
        for uid, guid, state in interfaces:
            if state != 1: continue
            ptr, size = C.c_void_p(), C.c_uint32()
            try:
                if wlan.WlanQueryInterface(handle, C.byref(guid), 7, None,
                                            C.byref(size), C.byref(ptr), None) or not ptr.value:
                    continue
                if size.value < C.sizeof(WLAN_CONNECTION_ATTRIBUTES):
                    continue
                attrs = WLAN_CONNECTION_ATTRIBUTES.from_address(ptr.value)
                ap = attrs.wlanAssociationAttributes
                ssid = bytes(ap.dot11Ssid.ucSSID[:min(32, ap.dot11Ssid.uSSIDLength)]).decode('utf-8', 'replace')
                bssid = ':'.join(f'{x:02X}' for x in ap.dot11Bssid)
                result = {'adapter_id': uid, 'ssid': ssid, 'bssid': bssid,
                          'signal_percent': int(ap.wlanSignalQuality),
                          'link_rx_mbps': round(ap.ulRxRate / 1000, 1),
                          'link_tx_mbps': round(ap.ulTxRate / 1000, 1)}
                # RSSI opcode 0x10000102 from WLAN_INTF_OPCODE enumeration.
                rssiptr, rsize = C.c_void_p(), C.c_uint32()
                try:
                    code = wlan.WlanQueryInterface(handle, C.byref(guid), 0x10000102, None,
                                                   C.byref(rsize), C.byref(rssiptr), None)
                    if code == 0 and rssiptr.value and rsize.value >= 4:
                        rssi = C.c_int32.from_address(rssiptr.value).value
                        if -110 <= rssi <= -1:
                            result['dbm'] = float(rssi)
                finally:
                    if rssiptr.value: wlan.WlanFreeMemory(rssiptr)
                return result
            finally:
                if ptr.value: wlan.WlanFreeMemory(ptr)
        return None
    except (OSError, ValueError, AttributeError):
        return None
    finally:
        if wlan and handle.value:
            wlan.WlanCloseHandle(handle, None)
