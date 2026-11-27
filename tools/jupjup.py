#!/usr/bin/env python3
"""줍줍스토어 관리 도구. 자세한 사용법은 저장소의 CLAUDE.md를 보세요.

키는 스토어 링크의 # 뒤 22글자다. --link 로 넘기거나, 한 번 넘기면 .jupjup-key 에
저장돼서(깃에는 안 올라감) 다음부터는 생략해도 된다.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import sys
from collections import Counter
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'd'
KEYFILE = ROOT / '.jupjup-key'
PART = 16 * 1024 * 1024
KEY_RE = re.compile(r'([A-Za-z0-9_-]{22})\s*$')
NS = '{http://schemas.android.com/apk/res/android}'

PERMS = {
    'SYSTEM_ALERT_WINDOW': '다른 앱 위에 표시',
    'CAMERA': '카메라',
    'RECORD_AUDIO': '마이크',
    'READ_MEDIA_IMAGES': '사진 보기',
    'READ_MEDIA_VIDEO': '동영상 보기',
    'READ_MEDIA_AUDIO': '음악 파일 보기',
    'READ_MEDIA_VISUAL_USER_SELECTED': '고른 사진 보기',
    'READ_EXTERNAL_STORAGE': '저장공간 읽기',
    'WRITE_EXTERNAL_STORAGE': '저장공간에 저장',
    'MANAGE_EXTERNAL_STORAGE': '모든 파일 접근',
    'POST_NOTIFICATIONS': '알림 보내기',
    'RECEIVE_BOOT_COMPLETED': '폰 켜질 때 자동 시작',
    'PACKAGE_USAGE_STATS': '앱 사용 기록 보기',
    'QUERY_ALL_PACKAGES': '설치된 앱 목록 보기',
    'REQUEST_INSTALL_PACKAGES': '앱 업데이트 설치',
    'ACCESS_FINE_LOCATION': '정확한 위치',
    'ACCESS_COARSE_LOCATION': '대략적인 위치',
    'READ_CONTACTS': '연락처 보기',
    'WRITE_SETTINGS': '시스템 설정 바꾸기',
    'SCHEDULE_EXACT_ALARM': '정해진 시간에 알림',
    'USE_EXACT_ALARM': '정해진 시간에 알림',
    'BLUETOOTH_CONNECT': '블루투스',
    'NFC': 'NFC',
    'KILL_BACKGROUND_PROCESSES': '다른 앱 종료',
    'EXPAND_STATUS_BAR': '상단바 열기',
    'READ_PHONE_STATE': '전화 상태 보기',
}
SPECIAL = {
    'BIND_ACCESSIBILITY_SERVICE': '접근성 권한',
    'BIND_NOTIFICATION_LISTENER_SERVICE': '알림 읽기',
    'BIND_DEVICE_ADMIN': '기기 관리자',
    'BIND_INPUT_METHOD': '키보드로 쓰기',
    'BIND_VPN_SERVICE': 'VPN',
}


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def today() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m-%d')


def derive(secret: str) -> AESGCM:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b'jupjup-store', info=b'v1').derive(unb64u(secret))
    return AESGCM(key)


def seal(aes: AESGCM, data: bytes, aad: str) -> bytes:
    iv = os.urandom(12)
    return b'\x01' + iv + aes.encrypt(iv, data, aad.encode())


def unseal(aes: AESGCM, blob: bytes, aad: str) -> bytes:
    if blob[:1] != b'\x01':
        raise ValueError('알 수 없는 파일 형식')
    return aes.decrypt(blob[1:13], blob[13:], aad.encode())


# ---------- 키와 카탈로그 ----------

def get_secret(args) -> str:
    raw = getattr(args, 'link', None) or os.environ.get('JUPJUP_LINK') or (KEYFILE.read_text() if KEYFILE.exists() else '')
    m = KEY_RE.search(raw.strip())
    if not m:
        sys.exit('키가 없어요. --link 에 줍줍스토어 링크(# 뒤 22글자 포함)를 넘겨 주세요.')
    KEYFILE.write_text(m.group(1))
    return m.group(1)


def link_for(cat: dict, secret: str) -> str:
    base = cat['store'].get('base') or 'https://zuup7.github.io/'
    return base.rstrip('#') + '#' + secret


def qr_rows(text: str) -> list[str]:
    import qrcode
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(text)
    q.make(fit=True)
    return [''.join('1' if v else '0' for v in row) for row in q.get_matrix()]


def load_cat(aes: AESGCM) -> dict:
    p = DATA / 'c.bin'
    if not p.exists():
        sys.exit('스토어가 아직 없어요. init 부터 해 주세요.')
    try:
        return json.loads(unseal(aes, p.read_bytes(), 'c'))
    except Exception:
        sys.exit('키가 안 맞아요. 지금 쓰는 스토어 링크로 다시 해 주세요.')


def save_cat(aes: AESGCM, cat: dict, secret: str) -> None:
    cat['store']['qr'] = qr_rows(link_for(cat, secret))
    cat['store']['updated'] = today()
    DATA.mkdir(exist_ok=True)
    body = json.dumps(cat, ensure_ascii=False, separators=(',', ':')).encode()
    (DATA / 'c.bin').write_bytes(seal(aes, body, 'c'))


def find(cat: dict, app_id: str) -> dict | None:
    return next((a for a in cat['apps'] if a['id'] == app_id), None)


def need(cat: dict, app_id: str) -> dict:
    a = find(cat, app_id)
    if not a:
        sys.exit(f'{app_id} 항목이 없어요. list 로 id를 확인해 주세요.')
    return a


# ---------- 파일 ----------

def put_file(aes: AESGCM, data: bytes) -> list[dict]:
    fid = secrets.token_hex(6)
    parts = []
    for i in range(0, max(len(data), 1), PART):
        rel = f'd/{fid}-{i // PART}.bin'
        blob = seal(aes, data[i:i + PART], rel)
        (ROOT / rel).write_bytes(blob)
        parts.append({'src': rel, 'n': len(blob)})
    return parts


def read_file(aes: AESGCM, parts: list[dict]) -> bytes:
    return b''.join(unseal(aes, (ROOT / p['src']).read_bytes(), p['src']) for p in parts)


def drop(parts) -> None:
    for p in parts or []:
        (ROOT / p['src']).unlink(missing_ok=True)


def referenced(cat: dict) -> set[str]:
    out = {'d/c.bin'}
    for a in cat['apps']:
        out |= {p['src'] for p in (a.get('file') or {}).get('parts', [])}
        out |= {s['src'] for s in a.get('shots', [])}
    return out


# ---------- 이미지 ----------

def to_data_url(img, size=192) -> str:
    from PIL import Image
    img = img.convert('RGBA').resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, 'WEBP', quality=90, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode()


def square(img):
    """투명 여백을 잘라내고 정사각형으로 맞춘다."""
    from PIL import Image
    img = img.convert('RGBA')
    box = img.getchannel('A').point(lambda v: 255 if v > 16 else 0).getbbox()
    if box:
        w, h = img.size
        if (box[2] - box[0]) < w * 0.9 or (box[3] - box[1]) < h * 0.9:
            img = img.crop(box)
    w, h = img.size
    s = max(w, h)
    canvas = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    canvas.paste(img, ((s - w) // 2, (s - h) // 2), img)
    return canvas


def dominant(img) -> str:
    raw = img.convert('RGBA').resize((48, 48)).tobytes()
    px = [tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)]
    px = [p for p in px if p[3] > 200]

    def sat(p):
        hi, lo = max(p[:3]), min(p[:3])
        return (hi - lo) / (hi or 1)

    cand = [p for p in px if 40 < max(p[:3]) < 248 and sat(p) > 0.25] or [p for p in px if 30 < max(p[:3]) < 235] or px
    if not cand:
        return '#ef5420'
    (r, g, b), _ = Counter((p[0] // 24, p[1] // 24, p[2] // 24) for p in cand).most_common(1)[0]
    r, g, b = (min(255, int((v * 24 + 12) * 0.82)) for v in (r, g, b))
    return '#%02x%02x%02x' % (r, g, b)


def load_image(path: Path):
    from PIL import Image
    return Image.open(path)


# ---------- APK 읽기 ----------

def quiet() -> None:
    try:
        from loguru import logger
        logger.remove()
    except Exception:
        pass


def res_candidates(res, ref: str, package: str):
    if not res or not ref or not ref.startswith('@'):
        return []
    body = ref[1:]
    try:
        if '/' in body:
            typ, name = body.split(':')[-1].split('/', 1)
            rid = res.get_res_id_by_key(package, typ, name)
        else:
            rid = int(body.split(':')[-1], 16)
        return res.get_resolved_res_configs(rid) or []
    except Exception:
        return []


def raster_from(a, cands):
    from PIL import Image
    best, best_d = None, -1
    for cfg, val in cands:
        if isinstance(val, str) and re.search(r'\.(png|webp|jpe?g)$', val, re.I):
            try:
                d = cfg.get_density() or 0
            except Exception:
                d = 0
            if d >= 0xFFFE:
                d = 1
            if d > best_d:
                best, best_d = val, d
    if not best:
        return None
    try:
        return Image.open(io.BytesIO(a.get_file(best))).convert('RGBA')
    except Exception:
        return None


def adaptive_from(a, res, cands, package):
    """adaptive-icon xml의 배경·전경이 그림이나 색이면 합쳐서 보이는 영역만 잘라낸다."""
    from PIL import Image
    from androguard.core.axml import AXMLPrinter
    xml_path = next((v for _, v in cands if isinstance(v, str) and v.endswith('.xml')), None)
    if not xml_path:
        return None
    try:
        root = AXMLPrinter(a.get_file(xml_path)).get_xml_obj()
    except Exception:
        return None
    if root is None or not str(root.tag).endswith('adaptive-icon'):
        return None
    size = 432
    layers = {}
    for el in root:
        tag = str(el.tag).split('}')[-1]
        if tag not in ('background', 'foreground'):
            continue
        ref = el.get(NS + 'drawable') or ''
        sub = res_candidates(res, ref, package)
        img = raster_from(a, sub)
        if img is not None:
            layers[tag] = img.resize((size, size), Image.LANCZOS)
            continue
        color = next((v for _, v in sub if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6,8}', v)), None)
        if color:
            c = color[1:]
            argb = c if len(c) == 8 else 'ff' + c
            layers[tag] = Image.new('RGBA', (size, size), tuple(int(argb[i:i + 2], 16) for i in (2, 4, 6, 0)))
    if 'foreground' not in layers:
        return None
    canvas = layers.get('background') or Image.new('RGBA', (size, size), (255, 255, 255, 255))
    canvas = canvas.copy()
    canvas.alpha_composite(layers['foreground'])
    m = size * 18 // 108
    return canvas.crop((m, m, size - m, size - m))


def apk_icon(a, package):
    res = a.get_android_resources()
    ref = a.get_attribute_value('application', 'icon') or ''
    cands = res_candidates(res, ref, package)
    img = adaptive_from(a, res, cands, package) if cands else None
    if img is None:
        img = raster_from(a, cands)
        if img is not None:
            img = square(img)
    if img is None:
        files = [f for f in a.get_files() if re.search(r'^res/(mipmap|drawable)[^/]*/(ic_launcher|app_icon|icon)[^/]*\.(png|webp)$', f)]
        best = None
        for f in files:
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(a.get_file(f)))
                if best is None or im.size[0] > best.size[0]:
                    best = im
            except Exception:
                pass
        img = square(best) if best is not None else None
    return img


def parse_apk(path: Path) -> dict:
    quiet()
    from androguard.core.apk import APK
    a = APK(str(path))
    package = a.get_package()
    info = {
        'label': a.get_app_name() or '',
        'package': package,
        'version': a.get_androidversion_name() or '',
        'code': int(a.get_androidversion_code() or 0),
        'minSdk': int(a.get_min_sdk_version() or 0),
    }
    labels: list[str] = []

    def add(x):
        if x and x not in labels:
            labels.append(x)

    for p in a.get_permissions():
        if not p.startswith('android.permission.'):
            continue
        short = p.rsplit('.', 1)[-1]
        if short.startswith('FOREGROUND_SERVICE'):
            add('화면 캡처' if short.endswith('MEDIA_PROJECTION') else '백그라운드에서 계속 실행')
        else:
            add(PERMS.get(short))
    xml = a.get_android_manifest_xml()
    for el in xml.iter():
        tag = str(el.tag)
        if tag in ('service', 'receiver'):
            perm = (el.get(NS + 'permission') or '').rsplit('.', 1)[-1]
            add(SPECIAL.get(perm))
        elif tag == 'category' and el.get(NS + 'name') == 'android.intent.category.HOME':
            add('홈 화면 앱으로 쓰기')
    info['perms'] = labels
    try:
        certs = a.get_certificates()
    except Exception:
        certs = []
    if certs:
        c = certs[0]
        info['signer'] = hashlib.sha256(c.dump()).hexdigest()[:16]
        try:
            info['debugSigned'] = 'Android Debug' in c.subject.human_friendly
        except Exception:
            pass
    try:
        info['icon'] = apk_icon(a, package)
    except Exception:
        info['icon'] = None
    return info


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', '', name) or 'app'


# ---------- 명령 ----------

def cmd_init(args):
    if (DATA / 'c.bin').exists() and not args.force:
        sys.exit('이미 스토어가 있어요. 처음부터 새로 만들려면 --force (지금 링크는 못 쓰게 돼요)')
    secret = b64u(os.urandom(16))
    KEYFILE.write_text(secret)
    DATA.mkdir(exist_ok=True)
    for f in DATA.glob('*.bin'):
        f.unlink()
    cat = {'v': 1, 'store': {'name': '줍줍스토어', 'owner': args.owner, 'base': args.base}, 'apps': []}
    save_cat(derive(secret), cat, secret)
    print(link_for(cat, secret))


def apply_meta(a: dict, args, aes) -> None:
    for f in ('name', 'kind', 'summary', 'desc'):
        v = getattr(args, f, None)
        if v is not None:
            a[f] = v.replace('\\n', '\n') if f == 'desc' else v
    if getattr(args, 'tags', None) is not None:
        a['tags'] = [t.strip() for t in args.tags.split(',') if t.strip()]
    if getattr(args, 'icon', None):
        img = square(load_image(Path(args.icon)))
        a['icon'] = to_data_url(img)
        a['color'] = dominant(img)
        a['iconFixed'] = True
    if getattr(args, 'color', None):
        a['color'] = args.color
    if getattr(args, 'shot', None):
        from PIL import Image
        drop(a.get('shots'))
        shots = []
        for p in args.shot:
            im = Image.open(p).convert('RGB')
            if im.height > 1600:
                im = im.resize((round(im.width * 1600 / im.height), 1600), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, 'WEBP', quality=82, method=6)
            part = put_file(aes, buf.getvalue())[0]
            shots.append({'src': part['src'], 'w': im.width, 'h': im.height, 't': 'image/webp'})
        a['shots'] = shots


def cmd_set(args):
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    a = find(cat, args.id)
    if not a:
        a = {'id': args.id, 'kind': 'app', 'name': args.id, 'summary': '', 'desc': '', 'tags': []}
        cat['apps'].append(a)
    apply_meta(a, args, aes)
    if args.before:
        cat['apps'].remove(a)
        idx = next((i for i, x in enumerate(cat['apps']) if x['id'] == args.before), len(cat['apps']))
        cat['apps'].insert(idx, a)
    save_cat(aes, cat, secret)
    print(f"{a['id']}: {a.get('name')} 저장")


def cmd_upload(args):
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    a = need(cat, args.id)
    path = Path(args.file)
    data = path.read_bytes()
    warns = []
    prev_version = a.get('version')
    had_file = bool(a.get('file'))
    if path.suffix.lower() == '.apk':
        info = parse_apk(path)
        for o in cat['apps']:
            if o is not a and o.get('package') == info['package']:
                warns.append(f"{o['name']}이랑 패키지 이름({info['package']})이 같아요. 하나를 깔면 다른 하나가 지워져요.")
        if a.get('code') and info['code'] and info['code'] < a['code']:
            warns.append(f"버전 코드가 낮아졌어요({a['code']} → {info['code']}). 이미 깐 친구는 지우고 다시 깔아야 해요.")
        if a.get('signer') and info.get('signer') and info['signer'] != a['signer']:
            a['resign'] = True
            warns.append('서명이 이전 버전이랑 달라요. 이미 깐 친구는 지우고 다시 깔아야 해요.')
        else:
            a.pop('resign', None)
        if info.get('debugSigned'):
            warns.append('디버그 키로 서명된 APK예요. 다음 업데이트도 같은 키로 서명해야 덮어쓰기 설치가 돼요.')
        a.update(type='apk', package=info['package'], code=info['code'], minSdk=info['minSdk'], perms=info['perms'])
        a['version'] = args.version or info['version'] or prev_version or '1.0'
        if info.get('signer'):
            a['signer'] = info['signer']
        if info.get('icon') is not None and not a.get('iconFixed'):
            a['icon'] = to_data_url(info['icon'])
            a['color'] = dominant(info['icon'])
        if not a.get('name') or a.get('name') == a['id']:
            a['name'] = info['label']
        fname = f"{safe_name(a['name'])}_{a['version']}.apk"
        label = info['label']
    elif path.suffix.lower() in ('.html', '.htm'):
        a.update(type='web')
        a['version'] = args.version or prev_version or '1.0'
        for k in ('package', 'code', 'minSdk', 'perms', 'signer', 'resign'):
            a.pop(k, None)
        fname = f"{safe_name(a['name'])}.html"
        label = ''
    else:
        sys.exit('APK나 HTML 파일만 올릴 수 있어요.')
    if had_file:
        hist = a.setdefault('history', [])
        hist.insert(0, {'version': prev_version, 'date': a.get('updated'), 'changes': a.get('changes', [])})
        del hist[10:]
        drop(a['file'].get('parts'))
    a['file'] = {'name': fname, 'parts': put_file(aes, data)}
    a['size'] = len(data)
    a['sha256'] = hashlib.sha256(data).hexdigest()
    if args.changes:
        a['changes'] = [c.strip() for c in args.changes.split('|') if c.strip()]
    elif not had_file:
        a['changes'] = ['처음 올렸어요']
    a['updated'] = today()
    a.setdefault('added', today())
    save_cat(aes, cat, secret)
    print(f"{a['id']}: {a['name']} {a['version']} 올림 ({len(data) / 1048576:.1f}MB, 조각 {len(a['file']['parts'])}개)"
          + (f" / APK 속 이름: {label}" if label else ''))
    for w in warns:
        print('주의:', w)


def cmd_remove(args):
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    a = need(cat, args.id)
    drop((a.get('file') or {}).get('parts'))
    drop(a.get('shots'))
    cat['apps'].remove(a)
    save_cat(aes, cat, secret)
    print(f"{args.id} 지움")


def cmd_list(args):
    secret = get_secret(args)
    cat = load_cat(derive(secret))
    for a in cat['apps']:
        f = a.get('file')
        state = f"{a.get('type')} {a.get('version')} {a.get('size', 0) / 1048576:.1f}MB {a.get('updated')}" if f else '파일 없음'
        print(f"{a['id']:<14} {a.get('kind', ''):<5} {a.get('name', ''):<12} {state}")
    print('링크:', link_for(cat, secret))


def cmd_export(args):
    secret = get_secret(args)
    aes = derive(secret)
    a = need(load_cat(aes), args.id)
    Path(args.out).write_bytes(read_file(aes, a['file']['parts']))
    print('꺼냄:', args.out)


def cmd_rotate(args):
    old = get_secret(args)
    old_aes = derive(old)
    cat = load_cat(old_aes)
    new = b64u(os.urandom(16))
    aes = derive(new)
    stale = []
    for a in cat['apps']:
        if a.get('file'):
            data = read_file(old_aes, a['file']['parts'])
            stale += a['file']['parts']
            a['file']['parts'] = put_file(aes, data)
        shots = []
        for s in a.get('shots', []):
            img = unseal(old_aes, (ROOT / s['src']).read_bytes(), s['src'])
            stale.append(s)
            shots.append({**s, 'src': put_file(aes, img)[0]['src']})
        if shots:
            a['shots'] = shots
    drop(stale)
    KEYFILE.write_text(new)
    save_cat(aes, cat, new)
    print('새 링크:', link_for(cat, new))
    print('예전 링크는 이제 안 열려요. 계속 쓸 친구한테 새 링크를 보내 주세요.')


def cmd_check(args):
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    bad = 0
    for a in cat['apps']:
        if a.get('file'):
            data = read_file(aes, a['file']['parts'])
            ok = hashlib.sha256(data).hexdigest() == a.get('sha256', hashlib.sha256(data).hexdigest())
            bad += not ok
            print(f"{a['id']:<14} {'OK' if ok else '깨짐'}")
    refs = referenced(cat)
    orphans = [p for p in DATA.glob('*.bin') if f'd/{p.name}' not in refs]
    for p in orphans:
        if args.clean:
            p.unlink()
    print(f"안 쓰는 파일 {len(orphans)}개" + (' 지움' if args.clean and orphans else ''))
    sys.exit(1 if bad else 0)


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--link', help='줍줍스토어 링크 (또는 # 뒤 22글자)')
    ap = argparse.ArgumentParser(description='줍줍스토어 관리 도구')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('init', help='새 스토어와 새 링크 만들기')
    p.add_argument('--base', default='https://zuup7.github.io/')
    p.add_argument('--owner', default='zuup7')
    p.add_argument('--force', action='store_true')
    p.set_defaults(fn=cmd_init)

    def meta(p):
        p.add_argument('--name')
        p.add_argument('--kind', choices=['game', 'app'])
        p.add_argument('--summary', help='한 줄 소개')
        p.add_argument('--desc', help='자세한 소개 (줄바꿈은 \\n)')
        p.add_argument('--tags', help='쉼표로 구분')
        p.add_argument('--icon', help='아이콘 그림 파일 (APK 아이콘 대신)')
        p.add_argument('--color', help='배너 색 #rrggbb')
        p.add_argument('--shot', action='append', help='스크린샷 (여러 번 쓸 수 있음, 기존 것 교체)')

    p = sub.add_parser('set', parents=[common], help='항목 만들기/소개 고치기')
    p.add_argument('id')
    meta(p)
    p.add_argument('--before', help='이 id 앞으로 순서 옮기기')
    p.set_defaults(fn=cmd_set)

    p = sub.add_parser('upload', parents=[common], help='APK나 HTML 올리기 (새 버전 포함)')
    p.add_argument('id')
    p.add_argument('file')
    p.add_argument('--version', help='버전 이름 직접 지정')
    p.add_argument('--changes', help='바뀐 점, | 로 구분')
    p.set_defaults(fn=cmd_upload)

    p = sub.add_parser('remove', parents=[common], help='항목 지우기')
    p.add_argument('id')
    p.set_defaults(fn=cmd_remove)

    p = sub.add_parser('list', parents=[common], help='목록 보기')
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser('export', parents=[common], help='올린 파일 꺼내기 (확인용)')
    p.add_argument('id')
    p.add_argument('out')
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser('rotate', parents=[common], help='링크 바꾸기 (예전 링크 막기)')
    p.set_defaults(fn=cmd_rotate)

    p = sub.add_parser('check', parents=[common], help='파일이 다 멀쩡한지 확인')
    p.add_argument('--clean', action='store_true', help='안 쓰는 파일 지우기')
    p.set_defaults(fn=cmd_check)

    args = ap.parse_args()
    args.fn(args)


if __name__ == '__main__':
    main()
