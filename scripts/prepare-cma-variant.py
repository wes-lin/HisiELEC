#!/usr/bin/env python3
"""Prepare a same-kernel FIP with a different dynamic MMZ CMA size; never flash."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline',type=Path)
p.add_argument('output',type=Path)
p.add_argument('--mib',type=int,default=256)
a=p.parse_args()
if a.mib not in (192,256,320):p.error('supported pools: 192, 256, 320 MiB')
data=bytearray(a.baseline.read_bytes());original=bytes(data)
assert struct.unpack_from('<I',data)[0]==0xaa640001,'bad FIP magic'
entries=[]
for pos in range(struct.unpack_from('<I',data,12)[0] or 16,len(data),40):
 uuid=bytes(data[pos:pos+16])
 if not any(uuid):break
 offset,size,_=struct.unpack_from('<QQQ',data,pos+16)
 assert offset+size<=len(data),'FIP entry out of bounds'
 entries.append((uuid,offset,size))
_,offset,size=next(e for e in entries if e[0].hex()=='d6d0eea7fcead54b97829934f234b6e4')
assert offset%0x200000==0,'BL33 must retain 2 MiB alignment'
header=bytearray(data[offset:offset+64]);assert struct.unpack_from('>I',header)[0]==0x27051956
hcrc=struct.unpack_from('>I',header,4)[0];struct.pack_into('>I',header,4,0)
assert zlib.crc32(header)&0xffffffff==hcrc,'baseline uImage header CRC mismatch'
payload_size=struct.unpack_from('>I',header,12)[0]
assert payload_size+64<size,'expected DTB appended after uImage payload'
payload_start=offset+64;payload_end=payload_start+payload_size
assert zlib.crc32(data[payload_start:payload_end])&0xffffffff==struct.unpack_from('>I',header,24)[0]
# Find the appended FDT by requiring its totalsize to end exactly at payload end.
candidates=[]
start=payload_start
while True:
 start=data.find(b'\xd0\x0d\xfe\xed',start,offset+size)
 if start<0:break
 if start+40<=offset+size and start+struct.unpack_from('>I',data,start+4)[0]==offset+size:candidates.append(start)
 start+=4
assert len(candidates)==1,'ambiguous appended FDT'
fdt=candidates[0];_,total,struct_off,strings_off=struct.unpack_from('>IIII',data,fdt)
position=fdt+struct_off;stack=[];locations=[]
while position<fdt+total:
 token=struct.unpack_from('>I',data,position)[0];position+=4
 if token==1:
  end=data.index(0,position);stack.append(bytes(data[position:end]).decode());position=(end+4)&~3
 elif token==2:stack.pop()
 elif token==3:
  length,name_off=struct.unpack_from('>II',data,position);position+=8
  name_start=fdt+strings_off+name_off;name_end=data.index(0,name_start)
  name=bytes(data[name_start:name_end]).decode()
  if stack==['','reserved-memory','mmz-pool'] and name=='size':locations.append((position,length))
  position=(position+length+3)&~3
 elif token==4:pass
 elif token==9:break
 else:raise RuntimeError('invalid FDT token')
assert len(locations)==1 and locations[0][1]==8,'unexpected MMZ size property'
location,_=locations[0];old=struct.unpack_from('>Q',data,location)[0]
assert old==192*1024*1024,'baseline is not tested 192 MiB pool'
struct.pack_into('>Q',data,location,a.mib*1024*1024)
struct.pack_into('>I',data,offset+24,zlib.crc32(data[payload_start:payload_end])&0xffffffff)
struct.pack_into('>I',data,offset+4,0)
struct.pack_into('>I',data,offset+4,zlib.crc32(data[offset:offset+64])&0xffffffff)
# Only DT pool size and uImage CRC fields are permitted to differ.
allowed=set(range(location,location+8))|set(range(offset+4,offset+8))|set(range(offset+24,offset+28))
assert all(i in allowed for i,(x,y) in enumerate(zip(original,data)) if x!=y)
assert len(data)<32*1024*1024,'image exceeds test-board kernel partition'
assert zlib.crc32(data[payload_start:payload_end])&0xffffffff==struct.unpack_from('>I',data,offset+24)[0]
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_bytes(data)
a.output.with_suffix('.dtb').write_bytes(data[fdt:fdt+total])
report={'baseline':str(a.baseline),'baseline_sha256':hashlib.sha256(original).hexdigest(),
 'output':str(a.output),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),
 'mmz_mib_before':192,'mmz_mib_after':a.mib,'bl33_offset':offset,
 'validation':'FIP bounds/alignment, baseline CRCs, output payload CRC, and byte-difference allowlist checked; kernel Image and BL31 unchanged',
 'deployment':'not flashed'}
a.output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
