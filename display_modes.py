"""Interactive Windows display tests. Only select modes advertised by the driver."""
import ctypes as ct
import struct



def displays():
    api = ct.windll.user32
    np, nm = ct.c_uint32(), ct.c_uint32()
    if api.GetDisplayConfigBufferSizes(2, ct.byref(np), ct.byref(nm)):
        raise RuntimeError('Cannot read the active Windows desktop')
    paths, modes = ct.create_string_buffer(np.value*72), ct.create_string_buffer(nm.value*64)
    if api.QueryDisplayConfig(2, ct.byref(np), ct.byref(paths), ct.byref(nm), ct.byref(modes), None):
        raise RuntimeError('Display configuration changed. Try again.')

    def name(kind, identity, size, offset):
        packet = ct.create_string_buffer(struct.pack('<II', kind, size)+identity, size)
        if api.DisplayConfigGetDeviceInfo(ct.byref(packet)):
            raise RuntimeError('Cannot identify connected displays')
        return packet.raw[offset:offset+(64 if kind==1 else 128)].decode('utf-16le').split(chr(0))[0]

    result = {}
    for i in range(np.value):
        path = paths.raw[i*72:(i+1)*72]
        source = name(1, path[:12], 84, 20)
        target = name(2, path[20:32], 420, 36)
        index, = struct.unpack_from('<I', path, 32)
        if source in result or index >= nm.value:
            result[source] = None
            continue
        n, d, w, h = struct.unpack_from('<IIII', modes, 64*index+32)
        result[source] = (target,w,h,n/d) if d and n else None
    return {k:v for k,v in result.items() if v}


def mode(device, index=-1):
    dm = ct.create_string_buffer(220)
    struct.pack_into('<H', dm, 68, 220)
    if ct.windll.user32.EnumDisplaySettingsW(ct.c_wchar_p(device), index, ct.byref(dm)):
        return dm
    if index == -1:
        raise RuntimeError('Display disconnected')


def dimensions(dm):
    width,height,flags,hz = struct.unpack_from('<IIII',dm,172)
    return width,height,hz


def available(device):
    result = {}
    for i in range(10000):
        dm = mode(device,i)
        if dm is None:
            break
        if struct.unpack_from('<I',dm,168)[0]==32 and not dm[180][0]&2:
            w,h,hz = dimensions(dm)
            if hz>1:
                result[f'{w} × {h}  ·  {hz} Hz'] = dm
    return result


def switch(device,dm,flags):
    buf = ct.create_string_buffer(dm.raw,len(dm))
    struct.pack_into('<I',buf,72,0x580000)
    code = ct.windll.user32.ChangeDisplaySettingsExW(ct.c_wchar_p(device),ct.byref(buf),None,flags,None)
    if code:
        raise RuntimeError(f'Windows rejected the display change ({code})')


