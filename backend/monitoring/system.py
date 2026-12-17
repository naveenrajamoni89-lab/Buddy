"""Local resource sampling."""
import winreg

import psutil


def available_ram():
    memory = psutil.virtual_memory()
    return {"available_bytes": memory.available, "total_bytes": memory.total, "used_percent": memory.percent}


def gpu_names():
    names = set()
    display_class = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, display_class) as adapters:
            for index in range(winreg.QueryInfoKey(adapters)[0]):
                try:
                    with winreg.OpenKey(adapters, winreg.EnumKey(adapters, index)) as adapter:
                        names.add(winreg.QueryValueEx(adapter, "DriverDesc")[0])
                except OSError:
                    continue
    except OSError:
        pass
    return sorted(names)


def snapshot(data_dir):
    disk = psutil.disk_usage(data_dir.anchor)
    return {"cpu_percent": psutil.cpu_percent(interval=0.1), "ram": available_ram(),
            "disk": {"free_bytes": disk.free, "total_bytes": disk.total},
            "gpus": gpu_names()}

