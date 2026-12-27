"""Local QNX 6.5 build. Pass a directory with the two matching NBT framework libraries."""
from pathlib import Path
import subprocess,sys,io,zipfile,os,re,hashlib
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=Path('installer/build-native')
out.mkdir(exist_ok=True)
version=Path('installer/version.txt').read_text(encoding='ascii').strip()
if not re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+(?:-beta(?:[.][0-9]+)?)?",version):
    raise SystemExit("Invalid installer/version.txt")
version_header=out/'build_version.hpp'
version_header.write_text(f'#define NBTXDRIVE_VERSION "{version}"\n',encoding='ascii')
q=['qcc','-V4.4.2,gcc_ntox86','-lang-c++','-Os','-Wall','-Wextra','-s','-DNBTXDRIVE_USE_BUILD_VERSION=1','-I'+str(out)]
for tool in ['nbt_xdrive_check','nbt_xdrive_switch']:
    subprocess.run(q+['-Isrc/diagnostics/ref','src/diagnostics/'+tool+'.cpp',
        'src/diagnostics/ref/most/client.cpp','src/diagnostics/ref/dsi_client.cpp','-o',str(out/tool)],check=True)
subprocess.run(q+['-shared','-fPIC','-fno-exceptions','-fno-rtti','-Y_cpp-ne',
    'src/idrive/xdrive_plugin.cpp','-L'+sys.argv[1],'-lAppFramework.A','-lCoreFramework.A',
    '-o',str(out/'libNbtXDrive.so')],check=True)


def repack(data, replace):
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(buf,"w") as dst:
        for item in src.infolist():
            dst.writestr(item,replace(Path(item.filename).name,src.read(item)))
    return buf.getvalue()

def resource(name,data):
    ru=name=="ru.txt"
    text=data.decode('utf8')
    lines={int(k):v for k,v in (line.split("=",1) for line in text.splitlines() if "=" in line)}
    lines[16]="NBTxDrive "+version
    lines[5]="Мотор работает, 0 км/ч" if ru else "Engine on, 0 km/h"
    lines[9]="Статус недоступен" if ru else "Status unavailable"
    lines[28]="Статус: Переключение…" if ru else "Status: Switching..."
    if not ru:
        lines[7]="Selector in Park"
        lines[19]="Check selector in Park"
        lines[27]="Selector in Park"
    messages=[
        ("MOST unavailable","Нет связи с MOST"),
        ("DSC timeout","DSC не отвечает"),
        ("LMV timeout","LMV не отвечает"),
        ("EGS timeout","EGS не отвечает"),
        ("EME timeout","EME не отвечает"),
        ("RPM timeout","Нет данных об оборотах"),
        ("Speed timeout","Нет данных о скорости"),
        ("Command rejected","Команда отклонена"),
        ("Read rejected","Отказ при чтении"),
        ("MOST request failed","Сбой запроса MOST"),
        ("No command ACK","Нет ответа на команду"),
        ("State unconfirmed","Статус не подтверждён"),
        ("Stop the vehicle","Остановите автомобиль"),
        ("Shift to Park","Переведите в P"),
        ("Park status unknown","Положение P неизвестно"),
        ("Readings expired","Данные устарели"),
        ("LMV state unknown","Статус LMV неизвестен"),
        ("DSC state unknown","Статус DSC неизвестен"),
        ("xDrive already OFF","xDrive уже выключен"),
        ("Gearbox in neutral","Коробка в нейтрали"),
        ("Shift to neutral, release clutch","Нейтраль, отпустите сцепление"),
        ("Manual gearbox conditions unavailable","Условия МКПП не подтверждены"),
        ("Manual gearbox not confirmed","Тип МКПП не подтверждён"),
    ]
    for key,pair in enumerate(messages,29):
        lines[key]=pair[int(ru)]
    return ''.join(f"{k}={v}\n" for k,v in lines.items()).encode('utf8')

def member(name,data):
    if name in ('nbt_xdrive_check','nbt_xdrive_switch','libNbtXDrive.so'):
        return (out/name).read_bytes()
    if name=='NbtXDrive.xml':
        return re.sub(rb'NBTxDrive v[0-9]+[.][0-9]+[.][0-9]+(?:-beta(?:[.][0-9]+)?)?', ('NBTxDrive '+version).encode('ascii'),Path('src/idrive/NbtXDrive.xml').read_bytes())
    if name=='NbtXDrive.manifest':
        return Path('src/idrive/NbtXDrive.manifest').read_bytes()
    if name=='NbtXDrive_ALL_Texts.zip':
        return repack(data,resource)
    return data

payload=Path('installer/payload.zip')
data=repack(payload.read_bytes(),member)
with zipfile.ZipFile(io.BytesIO(data)) as z:
    assert z.testzip() is None
with zipfile.ZipFile(io.BytesIO(data)) as z:
    for name in ('nbt_xdrive_check','nbt_xdrive_switch','libNbtXDrive.so'):
        blob=z.read('NbtXDrive/'+name)
        if blob[:5]!=b'\x7fELF\x01' or blob[18:20]!=b'\x03\x00' or version.encode('ascii') not in blob:
            raise SystemExit(f'Invalid native payload member: {name}')
    if ('NBTxDrive '+version).encode('ascii') not in z.read('NbtXDrive/NbtXDrive.xml'):
        raise SystemExit('Payload descriptor version mismatch')
new=payload.with_suffix('.zip.new')
new.write_bytes(data)
os.replace(new,payload)
print('Native payload',version,hashlib.sha256(data).hexdigest())
