#!/usr/bin/env python3
"""Samsung Dialer 16.4.50.3 port patches.
Lessons from Gallery port: enumerate ALL Samsung framework refs first
(72 stub classes generated from exact call-site signatures), neutralise
sem* methods AND sem* fields on android.* classes, and choose SEM values
by tracing branches: SEM_PLATFORM_INT>=160000 selects SEP 160 series in
SearchCompat; SEM_INT thresholds in app are small (3101/3501), 160000
passes them. Zero was NOT used (Gallery Ged crash).
Manifest: uses-library com.samsung.device required=true blocks install on
non-Samsung -> false. Other Samsung uses-libraries already optional.
No secmedia provider needed: app queries MediaStore directly (no
content://secmedia references in dex).
"""
import os, re, shutil, sys
root = sys.argv[1]
manifest = os.path.join(root, 'AndroidManifest.xml')
s = open(manifest).read()
# all Samsung uses-library optional (required=true blocks install)
s = re.sub(r'(<uses-library android:name="(?:com\.samsung|com\.sec)[^"]*") android:required="true"/>',
           r'\1 android:required="false"/>', s)
s = re.sub(r'(<uses-library android:name="(?:com\.samsung|com\.sec)[^"]*")/>',
           r'\1 android:required="false"/>', s)
s = re.sub(r'(<uses-feature android:name="com\.samsung[^"]*")(?: android:required="true")?/>',
           r'\1 android:required="false"/>', s)
# Melon-port lessons
s = re.sub(r'android:extractNativeLibs="false"', 'android:extractNativeLibs="true"', s)
if 'requestLegacyExternalStorage' not in s:
    s = s.replace('<application ', '<application android:requestLegacyExternalStorage="true" ', 1)
print('manifest patched')
s = re.sub(r' android:sharedUserId="[^"]*"', '', s)
s = s.replace(' coreApp="true"', '')

# Dialer: ensure runtime phone permissions declared (IMS cache thread
# crashes without READ_PHONE_STATE on non-Samsung)
for perm in ('READ_PHONE_STATE','READ_PHONE_NUMBERS','CALL_PHONE','READ_CALL_LOG','WRITE_CALL_LOG','ANSWER_PHONE_CALLS','MANAGE_OWN_CALLS','READ_CONTACTS','WRITE_CONTACTS','RECORD_AUDIO','POST_NOTIFICATIONS'):
    if f'android.permission.{perm}' not in s:
        s=s.replace('</manifest>', f'    <uses-permission android:name="android.permission.{perm}"/>\n</manifest>')

open(manifest, 'w').write(s)
yml = os.path.join(root, 'apktool.yml')
if os.path.exists(yml):
    y = open(yml).read()
    y = re.sub(r'targetSdkVersion:.*', 'targetSdkVersion: 34', y)
    y = re.sub(r'minSdkVersion:.*', 'minSdkVersion: 28', y)
    open(yml, 'w').write(y)
smali_dirs = sorted(d for d in os.listdir(root) if d.startswith('smali'))
dest = os.path.join(root, smali_dirs[-1])
stubs_src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), 'stubs')
shutil.copytree(stubs_src,
                dest, dirs_exist_ok=True)

SEM_FIELD = re.compile(
    r'(?P<indent>[ ]*)sget(?P<obj>-object)? (?P<reg>[vp]\d+), '
    r'Landroid/os/(?:Build\$VERSION|UserHandle);->(?P<field>SEM\w+):[\w/$;]+')

def sem_value(field):
    if field in ('SEM_PLATFORM_INT', 'SEM_INT'):
        return '0x27100'  # 160000 = One UI 7
    if field == 'SEM_FIRST_SDK_INT':
        return '0x22'     # 34
    return '0x0'
SEM_CALL = re.compile(
    r'(?P<indent>[ ]*)invoke-(?:static|virtual|direct|super|interface)'
    r'(?P<range>/range)? \{(?P<regs>[^}]*)\}, '
    r'Landroid/[\w/$]+;->(?P<name>sem\w+)\((?P<params>[^)]*)\)(?P<ret>[\w/\[\];$]+)\n'
    r'(?P<mid>(?:[ ]*\.line \d+\n|[ ]*\n)*)'
    r'(?P<move>[ ]*move-result(?P<wide>-wide|-object)? (?P<mreg>[vp]\d+)\n)?')
# builder-style calls whose result is chained: return the receiver
RETURN_RECEIVER = {'semSetPopOverOptions', 'semSetChooserPopOverPosition',
                   'semAddTag'}

def fix_sem_call(m):
    indent, name, ret = m.group('indent'), m.group('name'), m.group('ret')
    if name == 'semSetMarginsRelative':
        return m.group(0).replace('semSetMarginsRelative', 'setMarginsRelative')
    if ret == 'V':
        return f'{indent}nop\n'
    mreg = m.group('mreg')
    if not mreg:  # result ignored
        return f'{indent}nop\n'
    if name in RETURN_RECEIVER:
        receiver = m.group('regs').split(',')[0].strip().split(' ')[0]
        if '..' in receiver:
            receiver = receiver.split('..')[0].strip()
        return f'{indent}move-object {mreg}, {receiver}\n'
    if ret in 'JD':
        return f'{indent}const-wide/16 {mreg}, 0x0\n'
    return f'{indent}const/16 {mreg}, 0x0\n'

SEM_FIELD_ACCESS = re.compile(
    r'(?P<indent>[ ]*)(?P<op>[is](?:get|put)(?P<kind>-boolean|-byte|-char'
    r'|-short|-object|-wide)?) (?P<reg>[vp]\d+)(?:, [vp]\d+)?, '
    r'Landroid/[\w/$]+;->sem[A-Z]\w*:[\w/\[\];$]+')

def fix_sem_field(m):
    indent, op, reg = m.group('indent'), m.group('op'), m.group('reg')
    if 'put' in op:
        return f'{indent}nop'
    if m.group('kind') == '-wide':
        return f'{indent}const-wide/16 {reg}, 0x0'
    return f'{indent}const/16 {reg}, 0x0'

changed = 0
for d in smali_dirs:
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            if not f.endswith('.smali'):
                continue
            p = os.path.join(dp, f)
            t = open(p, errors='ignore').read()
            orig = t
            t = t.replace('LOCALIZED_NATURAL', 'LOCALIZED')
            t = SEM_FIELD.sub(
                lambda m: (f"{m.group('indent')}const/4 {m.group('reg')}, 0x0"
                           if m.group('obj') else
                           f"{m.group('indent')}const {m.group('reg')}, "
                           f"{sem_value(m.group('field'))}"), t)
            t = SEM_CALL.sub(fix_sem_call, t)
            t = SEM_FIELD_ACCESS.sub(fix_sem_field, t)
            if t != orig:
                open(p, 'w').write(t)
                changed += 1
print(f'patched manifest + stubs into {dest}; sem-neutralised {changed} files')

# values-v37 references private android colors; only loaded on API37, replace
import glob
for f in glob.glob(os.path.join(root,'res','values-v37','*.xml')):
    t=open(f).read(); t=re.sub(r'@android:color/[A-Za-z0-9_]+','@android:color/black',t); open(f,'w').write(t)

# ---------------------------------------------------------------------------
# Privileged-call shims (CMF Phone 1 crash 2026-12-30 17:10 Tehran, bugreport
# post 25 @titaniumproject):
#  1) ImsSim1Manager$networkChangeReceiver.onReceive ->
#     SubscriptionManager.getActiveSubscriptionInfoForSimSlotIndex threw
#     SecurityException while RequestPermissionsActivity was still showing
#     (READ_PHONE_STATE not yet granted; on Samsung the dialer is a system
#     app and never hits this).
#  2) Relaunch: DialtactsActivity.onStart -> Settings.System.putInt threw
#     SecurityException WRITE_SETTINGS (special access, not runtime-grantable;
#     CI smoke granted every runtime permission first, so it never saw either).
# Fix: redirect the privileged/permission-gated call sites below to generated
# PortShims methods that try the real call first (feature preserved when the
# permission/access is granted, e.g. user enables "modify system settings")
# and return a safe default on RuntimeException instead of crashing.
# ContentResolver calls are included because first launch without
# READ_CONTACTS/READ_CALL_LOG otherwise dies the same way on provider access.
SHIM_CLS = 'Lcom/samsung/android/dialer/port/PortShims;'
# (kind, owner, name, params, ret)  kind: 'static' keeps params,
# 'virtual' prepends the receiver as first shim parameter.
SHIM_TARGETS = [
    # Settings writes (WRITE_SETTINGS / WRITE_SECURE_SETTINGS gated)
    ('static', 'Landroid/provider/Settings$System;', 'putInt', 'Landroid/content/ContentResolver;Ljava/lang/String;I', 'Z'),
    ('static', 'Landroid/provider/Settings$System;', 'putString', 'Landroid/content/ContentResolver;Ljava/lang/String;Ljava/lang/String;', 'Z'),
    ('static', 'Landroid/provider/Settings$System;', 'putLong', 'Landroid/content/ContentResolver;Ljava/lang/String;J', 'Z'),
    ('static', 'Landroid/provider/Settings$System;', 'putFloat', 'Landroid/content/ContentResolver;Ljava/lang/String;F', 'Z'),
    ('static', 'Landroid/provider/Settings$Global;', 'putInt', 'Landroid/content/ContentResolver;Ljava/lang/String;I', 'Z'),
    ('static', 'Landroid/provider/Settings$Global;', 'putString', 'Landroid/content/ContentResolver;Ljava/lang/String;Ljava/lang/String;', 'Z'),
    ('static', 'Landroid/provider/Settings$Global;', 'putLong', 'Landroid/content/ContentResolver;Ljava/lang/String;J', 'Z'),
    ('static', 'Landroid/provider/Settings$Global;', 'putFloat', 'Landroid/content/ContentResolver;Ljava/lang/String;F', 'Z'),
    ('static', 'Landroid/provider/Settings$Secure;', 'putInt', 'Landroid/content/ContentResolver;Ljava/lang/String;I', 'Z'),
    ('static', 'Landroid/provider/Settings$Secure;', 'putString', 'Landroid/content/ContentResolver;Ljava/lang/String;Ljava/lang/String;', 'Z'),
    ('static', 'Landroid/provider/Settings$Secure;', 'putLong', 'Landroid/content/ContentResolver;Ljava/lang/String;J', 'Z'),
    ('static', 'Landroid/provider/Settings$Secure;', 'putFloat', 'Landroid/content/ContentResolver;Ljava/lang/String;F', 'Z'),
    # SubscriptionManager (READ_PHONE_STATE / privileged gated)
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getActiveSubscriptionInfo', 'I', 'Landroid/telephony/SubscriptionInfo;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getActiveSubscriptionInfoForSimSlotIndex', 'I', 'Landroid/telephony/SubscriptionInfo;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getActiveSubscriptionInfoList', '', 'Ljava/util/List;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getAvailableSubscriptionInfoList', '', 'Ljava/util/List;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getCompleteActiveSubscriptionInfoList', '', 'Ljava/util/List;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'getPhoneNumber', 'I', 'Ljava/lang/String;'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'addOnSubscriptionsChangedListener', 'Ljava/util/concurrent/Executor;Landroid/telephony/SubscriptionManager$OnSubscriptionsChangedListener;', 'V'),
    ('virtual', 'Landroid/telephony/SubscriptionManager;', 'removeOnSubscriptionsChangedListener', 'Landroid/telephony/SubscriptionManager$OnSubscriptionsChangedListener;', 'V'),
    # TelecomManager (READ_PRIVILEGED_PHONE_STATE / default-dialer gated)
    ('virtual', 'Landroid/telecom/TelecomManager;', 'getUserSelectedOutgoingPhoneAccount', '', 'Landroid/telecom/PhoneAccountHandle;'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'getCallCapablePhoneAccounts', '', 'Ljava/util/List;'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'getSelfManagedPhoneAccounts', '', 'Ljava/util/List;'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'getPhoneAccount', 'Landroid/telecom/PhoneAccountHandle;', 'Landroid/telecom/PhoneAccount;'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'cancelMissedCallsNotification', '', 'V'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'placeCall', 'Landroid/net/Uri;Landroid/os/Bundle;', 'V'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'showInCallScreen', 'Z', 'V'),
    ('virtual', 'Landroid/telecom/TelecomManager;', 'isInCall', '', 'Z'),
    # TelephonyManager sensitive getters / privileged setters
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getVoiceMailNumber', '', 'Ljava/lang/String;'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getVoiceMailAlphaTag', '', 'Ljava/lang/String;'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getNetworkType', '', 'I'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getVoiceNetworkType', '', 'I'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getServiceState', '', 'Landroid/telephony/ServiceState;'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getSimState', '', 'I'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'getSimState', 'I', 'I'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'isDataEnabled', '', 'Z'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'isDataEnabledForReason', 'I', 'Z'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'setDataEnabled', 'Z', 'V'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'sendDialerSpecialCode', 'Ljava/lang/String;', 'V'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'registerTelephonyCallback', 'Ljava/util/concurrent/Executor;Landroid/telephony/TelephonyCallback;', 'V'),
    ('virtual', 'Landroid/telephony/TelephonyManager;', 'unregisterTelephonyCallback', 'Landroid/telephony/TelephonyCallback;', 'V'),
    # ContentResolver provider access (contacts/call-log/Samsung authorities)
    ('virtual', 'Landroid/content/ContentResolver;', 'query', 'Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;', 'Landroid/database/Cursor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'query', 'Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Landroid/os/CancellationSignal;', 'Landroid/database/Cursor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'query', 'Landroid/net/Uri;[Ljava/lang/String;Landroid/os/Bundle;Landroid/os/CancellationSignal;', 'Landroid/database/Cursor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'insert', 'Landroid/net/Uri;Landroid/content/ContentValues;', 'Landroid/net/Uri;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'bulkInsert', 'Landroid/net/Uri;[Landroid/content/ContentValues;', 'I'),
    ('virtual', 'Landroid/content/ContentResolver;', 'update', 'Landroid/net/Uri;Landroid/content/ContentValues;Ljava/lang/String;[Ljava/lang/String;', 'I'),
    ('virtual', 'Landroid/content/ContentResolver;', 'update', 'Landroid/net/Uri;Landroid/content/ContentValues;Landroid/os/Bundle;', 'I'),
    ('virtual', 'Landroid/content/ContentResolver;', 'delete', 'Landroid/net/Uri;Ljava/lang/String;[Ljava/lang/String;', 'I'),
    ('virtual', 'Landroid/content/ContentResolver;', 'call', 'Landroid/net/Uri;Ljava/lang/String;Ljava/lang/String;Landroid/os/Bundle;', 'Landroid/os/Bundle;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'call', 'Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/os/Bundle;', 'Landroid/os/Bundle;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'applyBatch', 'Ljava/lang/String;Ljava/util/ArrayList;', '[Landroid/content/ContentProviderResult;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'openInputStream', 'Landroid/net/Uri;', 'Ljava/io/InputStream;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'openOutputStream', 'Landroid/net/Uri;', 'Ljava/io/OutputStream;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'openFileDescriptor', 'Landroid/net/Uri;Ljava/lang/String;', 'Landroid/os/ParcelFileDescriptor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'openFileDescriptor', 'Landroid/net/Uri;Ljava/lang/String;Landroid/os/CancellationSignal;', 'Landroid/os/ParcelFileDescriptor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'openAssetFileDescriptor', 'Landroid/net/Uri;Ljava/lang/String;', 'Landroid/content/res/AssetFileDescriptor;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'registerContentObserver', 'Landroid/net/Uri;ZLandroid/database/ContentObserver;', 'V'),
    ('virtual', 'Landroid/content/ContentResolver;', 'unregisterContentObserver', 'Landroid/database/ContentObserver;', 'V'),
    ('virtual', 'Landroid/content/ContentResolver;', 'notifyChange', 'Landroid/net/Uri;Landroid/database/ContentObserver;', 'V'),
    ('virtual', 'Landroid/content/ContentResolver;', 'notifyChange', 'Landroid/net/Uri;Landroid/database/ContentObserver;I', 'V'),
    ('virtual', 'Landroid/content/ContentResolver;', 'notifyChange', 'Landroid/net/Uri;Landroid/database/ContentObserver;Z', 'V'),
    ('virtual', 'Landroid/content/ContentResolver;', 'getType', 'Landroid/net/Uri;', 'Ljava/lang/String;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'acquireContentProviderClient', 'Landroid/net/Uri;', 'Landroid/content/ContentProviderClient;'),
    ('virtual', 'Landroid/content/ContentResolver;', 'acquireUnstableContentProviderClient', 'Landroid/net/Uri;', 'Landroid/content/ContentProviderClient;'),
    ('static', 'Landroid/content/ContentResolver;', 'setSyncAutomatically', 'Landroid/accounts/Account;Ljava/lang/String;Z', 'V'),
    ('static', 'Landroid/content/ContentResolver;', 'setMasterSyncAutomatically', 'Z', 'V'),
    ('static', 'Landroid/content/ContentResolver;', 'getSyncAutomatically', 'Landroid/accounts/Account;Ljava/lang/String;', 'Z'),
    ('static', 'Landroid/content/ContentResolver;', 'getIsSyncable', 'Landroid/accounts/Account;Ljava/lang/String;', 'I'),
    # Accounts / notifications / component state (privileged gated)
    ('virtual', 'Landroid/accounts/AccountManager;', 'getAccounts', '', '[Landroid/accounts/Account;'),
    ('virtual', 'Landroid/accounts/AccountManager;', 'getAccountsByType', 'Ljava/lang/String;', '[Landroid/accounts/Account;'),
    ('virtual', 'Landroid/app/NotificationManager;', 'getActiveNotifications', '', '[Landroid/service/notification/StatusBarNotification;'),
    ('virtual', 'Landroid/content/pm/PackageManager;', 'setComponentEnabledSetting', 'Landroid/content/ComponentName;II', 'V'),
    ('virtual', 'Landroid/media/AudioManager;', 'setMode', 'I', 'V'),
    ('virtual', 'Landroid/media/AudioManager;', 'setParameters', 'Ljava/lang/String;', 'V'),
]

def parse_types(params):
    out, i = [], 0
    while i < len(params):
        if params[i] == '[':
            j = i
            while params[j] == '[':
                j += 1
            if params[j] == 'L':
                j = params.index(';', j) + 1
            else:
                j += 1
            out.append(params[i:j]); i = j
        elif params[i] == 'L':
            j = params.index(';', i) + 1
            out.append(params[i:j]); i = j
        else:
            out.append(params[i]); i += 1
    return out

def shim_name(idx, owner, name):
    short = owner[1:-1].split('/')[-1].replace('$', '_')
    return f's{idx}_{short}_{name}'

def default_lines(ret, types, is_virtual):
    """Safe-default return for the catch handler; uses v0/v1."""
    if ret == 'V':
        return ['    return-void']
    if ret in 'ZBCSIF':
        return ['    const/4 v0, 0x0', '    return v0']
    if ret in 'JD':
        return ['    const-wide/16 v0, 0x0', '    return-wide v0']
    if ret == 'Ljava/util/List;':
        return ['    new-instance v0, Ljava/util/ArrayList;',
                '    invoke-direct {v0}, Ljava/util/ArrayList;-><init>()V',
                '    return-object v0']
    if ret == 'Landroid/os/Bundle;':
        return ['    new-instance v0, Landroid/os/Bundle;',
                '    invoke-direct {v0}, Landroid/os/Bundle;-><init>()V',
                '    return-object v0']
    if ret == 'Landroid/database/Cursor;':
        # Empty MatrixCursor carrying the requested projection columns so
        # getColumnIndex() in callers keeps working. Projection is the
        # 2nd parameter of every ContentResolver.query overload.
        proj_reg = 'p2'  # p0=resolver, p1=uri, p2=projection
        return [f'    if-nez {proj_reg}, :have_proj',
                '    const/4 v0, 0x0',
                '    new-array v0, v0, [Ljava/lang/String;',
                '    goto :make_cursor',
                '    :have_proj',
                f'    move-object v0, {proj_reg}',
                '    :make_cursor',
                '    new-instance v1, Landroid/database/MatrixCursor;',
                '    invoke-direct {v1, v0}, Landroid/database/MatrixCursor;-><init>([Ljava/lang/String;)V',
                '    return-object v1']
    if ret == 'Ljava/io/InputStream;':
        return ['    const/4 v0, 0x0',
                '    new-array v0, v0, [B',
                '    new-instance v1, Ljava/io/ByteArrayInputStream;',
                '    invoke-direct {v1, v0}, Ljava/io/ByteArrayInputStream;-><init>([B)V',
                '    return-object v1']
    if ret.startswith('['):
        return ['    const/4 v0, 0x0',
                f'    new-array v0, v0, {ret}',
                '    return-object v0']
    return ['    const/4 v0, 0x0', '    return-object v0']

shim_methods = []
redirect = {}   # (kind, owner, name, params, ret) -> (shim_name, shim_params)
for idx, (kind, owner, name, params, ret) in enumerate(SHIM_TARGETS):
    types = parse_types(params)
    is_virtual = kind == 'virtual'
    shim_params = (owner + params) if is_virtual else params
    shim_types = parse_types(shim_params)
    sname = shim_name(idx, owner, name)
    redirect[(kind, owner, name, params, ret)] = (sname, shim_params)
    # parameter registers p0.. accounting for wide types (wide pairs are
    # listed as both registers, matching baksmali output)
    regs, r = [], 0
    for t in shim_types:
        regs.append(f'p{r}')
        if t in 'JD':
            regs.append(f'p{r + 1}')
            r += 2
        else:
            r += 1
    if len(regs) > 5:
        invoke = f'invoke-{kind}/range {{p0 .. p{r - 1}}}'
    else:
        invoke = f'invoke-{kind} {{{", ".join(regs)}}}'
    lines = [f'.method public static {sname}({shim_params}){ret}',
             '    .locals 2',
             '    :try_start',
             f'    {invoke}, {owner}->{name}({params}){ret}']
    if ret == 'V':
        lines.append('    return-void')
    elif ret in 'JD':
        lines += ['    move-result-wide v0', '    return-wide v0']
    elif ret.startswith(('L', '[')):
        lines += ['    move-result-object v0', '    return-object v0']
    else:
        lines += ['    move-result v0', '    return v0']
    lines += ['    :try_end',
              '    .catch Ljava/lang/RuntimeException; {:try_start .. :try_end} :catch_all',
              '    :catch_all']
    lines += default_lines(ret, types, is_virtual)
    lines.append('.end method')
    shim_methods.append('\n'.join(lines))

shim_dir = os.path.join(dest, 'com', 'samsung', 'android', 'dialer', 'port')
os.makedirs(shim_dir, exist_ok=True)
with open(os.path.join(shim_dir, 'PortShims.smali'), 'w') as fh:
    fh.write('# Generated by patches/patch.py: privileged-call shims.\n'
             '# Try the real call; safe default on RuntimeException\n'
             '# (SecurityException for ungranted permissions/access).\n'
             f'.class public final {SHIM_CLS}\n'
             '.super Ljava/lang/Object;\n\n'
             '.method public constructor <init>()V\n'
             '    .locals 0\n'
             '    invoke-direct {p0}, Ljava/lang/Object;-><init>()V\n'
             '    return-void\n'
             '.end method\n\n')
    fh.write('\n\n'.join(shim_methods))
    fh.write('\n')

INVOKE = re.compile(
    r'invoke-(static|virtual)(/range)? \{([^}]*)\}, '
    r'(L[\w/$]+;)->([\w$<>]+)\(([^)]*)\)([\w/\[;$]+)')
shimmed = 0
for d in smali_dirs:
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            if not f.endswith('.smali') or f == 'PortShims.smali':
                continue
            p = os.path.join(dp, f)
            t = open(p, errors='ignore').read()
            def _sub(m):
                global shimmed
                key = (m.group(1), m.group(4), m.group(5), m.group(6), m.group(7))
                if key not in redirect:
                    return m.group(0)
                shimmed += 1
                sname, shim_params = redirect[key]
                rng = m.group(2) or ''
                return (f'invoke-static{rng} {{{m.group(3)}}}, '
                        f'{SHIM_CLS}->{sname}({shim_params}){key[4]}')
            t2 = INVOKE.sub(_sub, t)
            if t2 != t:
                open(p, 'w').write(t2)
print(f'privileged-call shims: {len(SHIM_TARGETS)} shim methods, '
      f'{shimmed} call sites redirected')
