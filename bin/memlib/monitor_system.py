"""Local machine counters for the single monitor worker. Memory sizes are bytes."""
import ctypes
from functools import lru_cache
import os
from pathlib import Path
import struct
import sys

_previous = None


def _cpu(ticks):
    """Busy percentage over the interval, unavailable on startup or counter wrap."""
    global _previous
    previous, _previous = _previous, ticks
    if ticks is None or previous is None:
        return None
    busy, idle = ticks[0] - previous[0], ticks[1] - previous[1]
    if min(busy, idle) < 0 or busy + idle == 0:
        return None
    return round(100 * busy / (busy + idle), 1)


@lru_cache(maxsize=1)
def _darwin():
    # Reuse a single Mach host port for the lifetime of this process.
    lib = ctypes.CDLL(None)
    return lib, lib.mach_host_self()


def _sysctl(name, layout, index=0):
    lib, _ = _darwin()
    data = ctypes.create_string_buffer(struct.calcsize(layout))
    size = ctypes.c_size_t(len(data))
    if lib.sysctlbyname(name, data, ctypes.byref(size), None, 0) == 0 and size.value == len(data):
        return struct.unpack(layout, data.raw)[index]
    return 0


def _mach(flavor, words):
    lib, port = _darwin()
    read = lib.host_statistics64 if flavor == 4 else lib.host_statistics
    count = ctypes.c_uint32(words)
    values = (ctypes.c_uint32 * words)()
    if read(port, flavor, values, ctypes.byref(count)) == 0 and count.value == words:
        return values
    return None


def _macos(data):
    data["ram_total"] = _sysctl(b"hw.memsize", "=Q")
    data["swap_used"] = _sysctl(b"vm.swapusage", "=QQQII", 2)  # xsw_usage.xsu_used
    level = _sysctl(b"kern.memorystatus_vm_pressure_level", "=I")
    data["pressure"] = {1: "normal", 2: "warn", 4: "critical"}.get(level, "unknown")

    # HOST_VM_INFO64_REV1_COUNT, 32-bit word offsets from mach/vm_statistics.h.
    # Approximate Memory Used. File cache, purgeable pages and the uncompressed
    # size of compressed pages would overstate how much physical RAM is in use.
    vm = _mach(4, 38)
    if vm is not None:
        wired, purgeable, compressor, anonymous = vm[3], vm[22], vm[32], vm[35]
        pages = wired + compressor + max(0, anonymous - purgeable)
        data["ram_used"] = min(data["ram_total"], pages * os.sysconf("SC_PAGE_SIZE"))
    cpu = _mach(3, 4)  # HOST_CPU_LOAD_INFO (user, system, idle, nice)
    if cpu is not None:
        return cpu[0] + cpu[1] + cpu[3], cpu[2]


def _parse_ticks(line):
    # guest and guest_nice are already included in user and nice.
    ticks = [int(x) for x in line.split()[1:9]]
    if len(ticks) >= 4:
        idle = sum(ticks[3:5])  # idle + iowait
        return sum(ticks) - idle, idle


def _linux_ticks():
    with open("/proc/stat", encoding="ascii") as file:
        return _parse_ticks(file.readline())


def _linux(data):
    sizes = {}
    try:
        lines = Path("/proc/meminfo").read_text(encoding="ascii").splitlines()
    except OSError:
        return _linux_ticks()
    for line in lines:
        fields = line.split()
        if len(fields) == 3 and fields[2] == "kB" and fields[1].isdigit():
            sizes[fields[0]] = int(fields[1]) * 1024
    total, available = sizes.get("MemTotal:", 0), sizes.get("MemAvailable:")
    data["ram_total"] = total
    if "SwapTotal:" in sizes and "SwapFree:" in sizes:
        data["swap_used"] = max(0, sizes["SwapTotal:"] - sizes["SwapFree:"])
    if total and available is not None:
        data["ram_used"] = max(0, total - available)
        # Linux has no macOS pressure levels. Estimate headroom incl. reclaimable cache.
        ratio = available / total
        data["pressure"] = "critical" if ratio <= .05 else "warn" if ratio <= .10 else "normal"
    return _linux_ticks()


def sample():
    """Read counters once, without waiting for a second CPU sample."""
    data = dict(cores=os.cpu_count() or 1, pressure="unknown", ram_total=0, ram_used=0, swap_used=0)
    ticks = None
    try:
        if sys.platform == "darwin":
            ticks = _macos(data)
        elif sys.platform == "linux":
            ticks = _linux(data)
    except (OSError, ValueError, AttributeError):
        pass  # An unavailable counter must not stop process collection.
    data["cpu"] = _cpu(ticks)
    return data
