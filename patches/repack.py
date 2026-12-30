#!/usr/bin/env python3
"""Repack deflating everything except baseline profiles (stored)."""
import sys,zipfile
src,dst=sys.argv[1],sys.argv[2]
STORE={'resources.arsc','assets/dexopt/baseline.prof','assets/dexopt/baseline.profm'}
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst,'w') as zout:
 for item in zin.infolist():
  n=item.filename
  if n.startswith('META-INF/') and n.rsplit('.',1)[-1] in ('MF','SF','RSA','DSA','EC'): continue
  info=zipfile.ZipInfo(n,date_time=item.date_time);info.external_attr=item.external_attr
  info.compress_type=zipfile.ZIP_STORED if n in STORE else zipfile.ZIP_DEFLATED
  zout.writestr(info,zin.read(n),compresslevel=9)
print('repacked',dst)
