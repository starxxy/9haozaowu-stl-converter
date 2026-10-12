import os
import subprocess
import winreg


def find_bambu_studio():  # 原 bambu_launcher.py:6
    """Search for Bambu Studio installation path."""
    common_paths = [
        os.path.join(os.environ.get('PROGRAMFILES', 'C:\\Program Files'), 'Bambu Studio', 'bambu-studio.exe'),
        os.path.join(os.environ.get('PROGRAMFILES', 'C:\\Program Files'), 'BambuStudio', 'bambu-studio.exe'),
        os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Bambu Studio', 'bambu-studio.exe'),
        os.path.join(os.environ.get('LOCALAPPDATA', ''), 'BambuStudio', 'bambu-studio.exe'),
    ]
    for p in common_paths:
        if not p:
            continue
        if os.path.isfile(p):
            return p
    reg_paths = [
        (winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall'),
        (winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall'),
        (winreg.HKEY_CURRENT_USER, 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall'),
    ]
    for hive, key_path in reg_paths:
        try:
            with winreg.OpenKey(hive, key_path) as key:
                i = 0
                while True:
                    try:
                        subkey_name = winreg.EnumKey(key, i)
                        i += 1
                        if 'bambu' not in subkey_name.lower():
                            continue
                        with winreg.OpenKey(hive, f"{key_path}\\{subkey_name}") as subkey:
                            try:
                                install_loc = winreg.QueryValueEx(subkey, 'InstallLocation')[0]
                                exe_path = os.path.join(install_loc, 'bambu-studio.exe')
                                if os.path.isfile(exe_path):
                                    return exe_path
                            except Exception:
                                pass
                            try:
                                display_icon = winreg.QueryValueEx(subkey, 'DisplayIcon')[0]
                                if display_icon.lower().endswith('.exe') and os.path.isfile(display_icon):
                                    return display_icon
                            except Exception:
                                pass
                    except OSError:
                        break
        except Exception:
            continue
    return None


def open_in_bambu_studio(stl_path):  # 原 bambu_launcher.py:59
    """Open an STL file in Bambu Studio."""
    exe_path = find_bambu_studio()
    if exe_path is None:
        return False, '未找到拓竹切片软件，请确认已安装 Bambu Studio'
    try:
        subprocess.Popen([exe_path, stl_path])
        return True, exe_path
    except Exception as e:
        return False, str(e)
