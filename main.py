import subprocess
import requests
import datetime
import time
import re
import os
import pandas as pd
from concurrent.futures import ThreadPoolExecutor

ADB = "adb"
URL = "https://defaultdf2127944e254763b2b81b7b7a5969.75.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/d521059a4b8047b0a6be81cbe057cbac/triggers/manual/paths/invoke?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=zMAkOepaT4B9TRP3ddHWUCmFr90VSSX3nxnp5mFpBX4"
PATH_EXCEL = r"C:\Users\maylv\OneDrive\Documents\Input IP Power Apps.xlsx"

def adb(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.stdout.strip()

def baca_ip_dari_excel():
    if not os.path.exists(PATH_EXCEL):
        print(f"[ERROR] File Excel tidak ditemukan di: {PATH_EXCEL}")
        return []
    try:
        df = pd.read_excel(PATH_EXCEL)
        list_ip = df['IPAddress'].dropna().tolist()

        cleaned_ip = []
        for ip in list_ip:
            ip_str = str(ip).strip()
            if ip_str and ":5555" not in ip_str:
                ip_str = f"{ip_str}:5555"
            cleaned_ip.append(ip_str)

        return cleaned_ip
    except KeyError:
        print("[ERROR] Kolom bernama 'IPAddress' tidak ditemukan di dalam Excel!")
        return []
    except Exception as e:
        print(f"[ERROR] Gagal membaca Excel: {e}")
        return []

def connect_devices(devices_list):
    print("Menghubungkan ke device...")
    for device in devices_list:
        cmd = f"{ADB} connect {device}"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        print(device, "->", result.stdout.strip())

def get_devices():
    output = adb(f"{ADB} devices")
    devices = set()
    for line in output.splitlines():
        if "\tdevice" in line:
            device = line.split("\t")[0]
            if ":5555" in device:
                devices.add(device)
    return list(devices)

def ambil_memory(serial):
    raw = adb(f"{ADB} -s {serial} shell cat /proc/meminfo")
    lines = raw.splitlines()
    mem_info = []
    for line in lines[:3]:
        mem_info.append(line.strip())
    return "\n".join(mem_info) if mem_info else "Gagal mengambil data RAM"

def ambil_storage(serial):
    raw = adb(f"{ADB} -s {serial} shell df -h /data")
    lines = raw.splitlines()
    if len(lines) >= 2:
        return lines[1].strip()
    return "no data"

def ambil_location(serial):
    raw = adb(f"{ADB} -s {serial} shell dumpsys location")
    m = re.search(r"(-?\d+\.\d+),\s*(-?\d+\.\d+)", raw)
    return f"{m.group(1)},{m.group(2)}" if m else "unknown"

def ambil_battery(serial):
    raw = adb(f"{ADB} -s {serial} shell dumpsys battery")
    level, health, voltage, temp = 0, 0, 0, 0
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("level:"): level = int(line.split(":")[1].strip())
        elif line.startswith("health:"): health = int(line.split(":")[1].strip())
        elif line.startswith("voltage:"): voltage = int(line.split(":")[1].strip())
        elif line.startswith("temperature:"): temp = int(line.split(":")[1].strip())
    temperatureC = "{:.2f}".format(temp / 10)
    health_map = {1:"1", 2:"2", 3:"3", 4:"4", 5:"5", 6:"6", 7:"7"}
    return level, health_map.get(health, str(health)), voltage, temperatureC

def ambil_ip(serial):
    raw = adb(f"{ADB} -s {serial} shell ip addr show wlan0")
    m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)", raw)
    return m.group(1) if m else "unknown"

def ambil_data(serial):
    device = adb(f"{ADB} -s {serial} shell getprop ro.product.model")
    serialno = adb(f"{ADB} -s {serial} shell getprop ro.serialno")
    osversion = adb(f"{ADB} -s {serial} shell getprop ro.build.version.release")
    rawProcessor = adb(f"{ADB} -s {serial} shell getprop ro.board.platform")
    processor = "MediaTek Helio G99" if rawProcessor == "mt6789" else rawProcessor

    memory = ambil_memory(serial)
    storage = ambil_storage(serial)
    location = ambil_location(serial)
    ipaddress = ambil_ip(serial)
    level, health, voltage, temperature = ambil_battery(serial)

    return {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "device": device,
        "serialNumber": serialno,
        "osVersion": osversion,
        "processor": processor,
        "memory": memory,
        "storage": storage,
        "IPAddress": ipaddress,
        "location": location,
        "temperature": temperature,
        "batteryLevel": level,
        "batteryHealth": health,
        "voltage": voltage
    }

def kirim(data):
    try:
        r = requests.post(URL, json=data)
        print(f"Kirim {data['IPAddress']} -> Status: {r.status_code}")
    except Exception as e:
        print(f"Gagal kirim {data.get('IPAddress')}: {e}")

def proses_satu_device(device_serial):
    print(f"[Jalur Paralel] Memproses device: {device_serial}")
    try:
        data = ambil_data(device_serial)
        kirim(data)
    except Exception as e:
        print(f"[Eror Jalur] Gagal memproses {device_serial}: {e}")

while True:
    devices_from_excel = baca_ip_dari_excel()

    if devices_from_excel:
        print(f"\n[INFO] IP dari Excel ditemukan: {len(devices_from_excel)} device.")
        connect_devices(devices_from_excel)
    else:
        print("\nPeringatan: Tidak ada daftar IP di Excel atau file bermasalah.")

    devices = get_devices()

    if not devices:
        print("Tidak ada device terhubung via ADB. Mencoba lagi dalam 60 detik...")
        time.sleep(60)
        continue

    print(f"\nMulai memproses {len(devices)} device secara PARALEL...")
    
    with ThreadPoolExecutor(max_workers=4) as executor:
        executor.map(proses_satu_device, devices)

    print("Semua device selesai diproses pada kloter ini!")
    time.sleep(600)