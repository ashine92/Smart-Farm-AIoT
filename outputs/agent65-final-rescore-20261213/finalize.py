from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import xml.etree.ElementTree as ET
p=Path(__file__).parent/'agent65-final-results.xlsx'
with ZipFile(p) as z:data={n:z.read(n) for n in z.namelist()}
for name,raw in data.items():
    if name.endswith('.xml'):
        data[name]=raw.replace(b"encoding='utf8'",b"encoding='UTF-8'")
        ET.fromstring(data[name])
with ZipFile(p,'w',ZIP_DEFLATED) as z:
    for name,raw in data.items():z.writestr(name,raw)
print('All workbook XML parts well formed')

