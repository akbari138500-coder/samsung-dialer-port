#!/usr/bin/env python3
import hashlib,hmac,json,secrets,sys,time,urllib.request,urllib.parse
EXPECTED='3b470a80f38ee7a7f041f4fb4ca2792b52124601ae30c4787e221689e4aa865f'
APP_CODE,FILE_ID='753157','1253864075'
API='https://www.uptodown.app';UA='Dalvik/2.1.0 (Linux; U; Android 16; Pixel 8 Pro Build/BP4A.260205.001)'
HMAC_KEY='MDGMXUMdvHJBG/vjdFgmqX6LUdy7ecfwvYNd0gyfOCs='
def req(m,u,data=None,token=None):
 r=urllib.request.Request(u,data=data,method=m);r.add_header('User-Agent',UA);r.add_header('Identificador','Uptodown_Android');r.add_header('Identificador-Version','739')
 if token:r.add_header('Authorization',f'Bearer {token}')
 if data:r.add_header('Content-Type','application/x-www-form-urlencoded')
 return urllib.request.urlopen(r,timeout=180)
ts=str(int(time.time()));sig=hmac.new(HMAC_KEY.encode(),ts.encode(),hashlib.sha256).hexdigest()
body=urllib.parse.urlencode({'identifier':secrets.token_hex(8),'id_plataforma':'13','lang':'en','unixtime':ts,'hmac':sig}).encode()
_a=json.load(req('POST',f'{API}/eapi/auth/token',body));token=_a.get('token') or _a['data']['token']
info=json.load(req('GET',f'{API}/eapi/apps/{APP_CODE}/file/{FILE_ID}/downloadUrl',token=token))
url=(info.get('data') or info)['downloadURL'];print('downloading')
data=req('GET',url).read();d=hashlib.sha256(data).hexdigest();print(d,len(data))
if d!=EXPECTED:sys.exit('SHA mismatch')
open(sys.argv[1] if len(sys.argv)>1 else 'dialer.apk','wb').write(data);print('OK')
