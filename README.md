# Samsung Dialer 16.4.50.3 port for CMF Phone 1
Latest build 2026-12-17/18, Samsung-signed original SHA-256 3b470a80f38ee7a7f041f4fb4ca2792b52124601ae30c4787e221689e4aa865f.
Port: targetSdk 34/minSdk 28, sharedUserId/coreApp removed, Samsung framework stubs from call-site signatures, sem* neutralised, SEM=160000, resources/dex deflated.
CI: fetch hash-verified, build, closure, emulator smoke (install, default-dialer role attempt, launch, DIAL intent).
Limits: Samsung account/cloud, Bixby text call, carrier/Samsung-only call features may not work; default dialer/InCall on CMF must be device-tested.
