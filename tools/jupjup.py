#!/usr/bin/env python3
"""줍줍스토어 관리 도구. 자세한 사용법은 저장소의 CLAUDE.md를 보세요.

키는 스토어 링크의 # 뒤 22글자다. --link 로 넘기거나, 한 번 넘기면 .jupjup-key 에
저장돼서(깃에는 안 올라감) 다음부터는 생략해도 된다.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import gzip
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


def pack(data: bytes) -> bytes:
    """웹 게임(HTML)은 암호화하기 전에 gzip으로 줄인다. 암호문은 서버가 줄여 줄 수 없어서, 안 하면 원래 크기 그대로 받게 된다."""
    return gzip.compress(data, compresslevel=9, mtime=0)


def file_data(aes: AESGCM, f: dict) -> bytes:
    """올린 파일을 원래 모양으로 꺼낸다(줄여 둔 웹 게임은 풀어서)."""
    raw = read_file(aes, f['parts'])
    return gzip.decompress(raw) if f.get('z') == 'gzip' else raw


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


def local(tag) -> str:
    return str(tag).split('}')[-1]


def argb(v: str):
    """'#AARRGGBB' / '#RRGGBB' → (r, g, b, a)."""
    c = v.lstrip('#')
    if len(c) in (3, 4):
        c = ''.join(ch * 2 for ch in c)
    if len(c) == 6:
        c = 'ff' + c
    return int(c[2:4], 16), int(c[4:6], 16), int(c[6:8], 16), int(c[0:2], 16)


def xml_root(a, path):
    from androguard.core.axml import AXMLPrinter
    try:
        return AXMLPrinter(a.get_file(path)).get_xml_obj()
    except Exception:
        return None


def resolve_value(res, package, v):
    """참조(@7F..)를 따라가서 색 문자열이나 xml 경로를 돌려준다."""
    if isinstance(v, str) and v.startswith('@'):
        for _, val in res_candidates(res, v, package):
            if isinstance(val, str):
                return val
        return None
    return v


def vector_svg(a, res, package, root) -> str | None:
    """안드로이드 벡터 드로어블을 SVG로 바꾼다."""
    defs, n = [], [0]

    def attr(el, k, d=None):
        return el.get(NS + k, d)

    def num(v, d=0.0):
        try:
            return float(re.sub(r'[a-z%]+$', '', str(v)))
        except (TypeError, ValueError):
            return d

    def paint(v, alpha):
        v = resolve_value(res, package, v)
        if not v:
            return None
        if re.fullmatch(r'#[0-9a-fA-F]{3,8}', v):
            r, g, b, al = argb(v)
            return f'rgb({r},{g},{b})', al / 255 * alpha
        if v.endswith('.xml'):
            g = xml_root(a, v)
            if g is not None and local(g.tag) == 'selector':
                item = next(iter(g), None)
                return paint(item.get(NS + 'color') if item is not None else None, alpha)
            if g is None or local(g.tag) != 'gradient':
                return None
            n[0] += 1
            gid = f'g{n[0]}'
            stops = []
            items = [it for it in g if local(it.tag) == 'item']
            if items:
                for it in items:
                    r, gg, b, al = argb(resolve_value(res, package, it.get(NS + 'color')) or '#000')
                    stops.append((num(it.get(NS + 'offset')), r, gg, b, al))
            else:
                cols = [(0, attr(g, 'startColor')), (0.5, attr(g, 'centerColor')), (1, attr(g, 'endColor'))]
                for off, cv in cols:
                    cv = resolve_value(res, package, cv)
                    if cv:
                        r, gg, b, al = argb(cv)
                        stops.append((off, r, gg, b, al))
            st = ''.join(f'<stop offset="{o}" stop-color="rgb({r},{gg},{b})" stop-opacity="{al / 255:.3f}"/>' for o, r, gg, b, al in stops)
            if str(attr(g, 'type', '0')) in ('1', 'radial'):
                defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{num(attr(g, "centerX"))}" cy="{num(attr(g, "centerY"))}" r="{num(attr(g, "gradientRadius"), 1)}">{st}</radialGradient>')
            else:
                defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{num(attr(g, "startX"))}" y1="{num(attr(g, "startY"))}" x2="{num(attr(g, "endX"))}" y2="{num(attr(g, "endY"))}">{st}</linearGradient>')
            return f'url(#{gid})', alpha
        return None

    caps = {'0': 'butt', '1': 'round', '2': 'square'}
    joins = {'0': 'miter', '1': 'round', '2': 'bevel'}

    def walk(children):
        out = []
        kids = list(children)
        for i, el in enumerate(kids):
            t = local(el.tag)
            if t == 'path':
                d = attr(el, 'pathData')
                if not d:
                    continue
                s = f'<path d="{d}"'
                f = paint(attr(el, 'fillColor'), num(attr(el, 'fillAlpha', 1), 1))
                s += f' fill="{f[0]}" fill-opacity="{f[1]:.3f}"' if f else ' fill="none"'
                if str(attr(el, 'fillType', '0')) in ('1', 'evenOdd'):
                    s += ' fill-rule="evenodd"'
                st = paint(attr(el, 'strokeColor'), num(attr(el, 'strokeAlpha', 1), 1))
                if st and num(attr(el, 'strokeWidth')) > 0:
                    s += (f' stroke="{st[0]}" stroke-opacity="{st[1]:.3f}" stroke-width="{num(attr(el, "strokeWidth"))}"'
                          f' stroke-linecap="{caps.get(str(attr(el, "strokeLineCap", "0")), "butt")}"'
                          f' stroke-linejoin="{joins.get(str(attr(el, "strokeLineJoin", "0")), "miter")}"')
                out.append(s + '/>')
            elif t == 'group':
                px, py = num(attr(el, 'pivotX')), num(attr(el, 'pivotY'))
                tr = (f'translate({num(attr(el, "translateX")) + px} {num(attr(el, "translateY")) + py}) '
                      f'rotate({num(attr(el, "rotation"))}) scale({num(attr(el, "scaleX", 1), 1)} {num(attr(el, "scaleY", 1), 1)}) '
                      f'translate({-px} {-py})')
                out.append(f'<g transform="{tr}">{walk(el)}</g>')
            elif t == 'clip-path':
                n[0] += 1
                defs.append(f'<clipPath id="c{n[0]}"><path d="{attr(el, "pathData", "")}"/></clipPath>')
                out.append(f'<g clip-path="url(#c{n[0]})">{walk(kids[i + 1:])}</g>')
                break
        return ''.join(out)

    vw, vh = num(attr(root, 'viewportWidth', 24), 24), num(attr(root, 'viewportHeight', 24), 24)
    body = walk(root)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}" preserveAspectRatio="none">'
            f'<defs>{"".join(defs)}</defs><g opacity="{num(attr(root, "alpha", 1), 1)}">{body}</g></svg>')


def render_drawable(a, res, package, ref, size, depth=0, trim=False):
    """드로어블 참조를 size×size 그림으로 그린다 (그림·색·벡터·shape·inset·adaptive-icon)."""
    from PIL import Image
    if depth > 5 or not ref:
        return None
    cands = res_candidates(res, ref, package) if str(ref).startswith('@') else [(None, ref)]
    for _, v in cands:
        if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{3,8}', v):
            return Image.new('RGBA', (size, size), argb(v))
    xml_path = next((v for _, v in cands if isinstance(v, str) and v.endswith('.xml')), None)
    if xml_path:
        root = xml_root(a, xml_path)
        t = local(root.tag) if root is not None else ''
        if t == 'adaptive-icon':
            big = size * 108 // 72
            layers = {local(el.tag): el.get(NS + 'drawable') for el in root}
            canvas = render_drawable(a, res, package, layers.get('background'), big, depth + 1) or Image.new('RGBA', (big, big), (255, 255, 255, 255))
            canvas = canvas.convert('RGBA').resize((big, big))
            fg = render_drawable(a, res, package, layers.get('foreground'), big, depth + 1)
            if fg is None:
                return None
            canvas.alpha_composite(fg.convert('RGBA').resize((big, big)))
            m = (big - size) // 2
            return canvas.crop((m, m, m + size, m + size))
        if t == 'vector':
            svg = vector_svg(a, res, package, root)
            try:
                import cairosvg
                png = cairosvg.svg2png(bytestring=svg.encode(), output_width=size, output_height=size)
                return Image.open(io.BytesIO(png)).convert('RGBA')
            except Exception:
                return None
        if t == 'shape':
            solid = next((el for el in root if local(el.tag) == 'solid'), None)
            col = resolve_value(res, package, solid.get(NS + 'color')) if solid is not None else None
            return Image.new('RGBA', (size, size), argb(col)) if col and col.startswith('#') else None
        if t in ('inset', 'bitmap'):
            inner = render_drawable(a, res, package, root.get(NS + 'drawable') or root.get(NS + 'src'), size, depth + 1)
            if inner is None or t == 'bitmap':
                return inner
            frac = str(root.get(NS + 'inset', '0'))
            pct = float(re.sub(r'[^0-9.]', '', frac) or 0) / (100 if '%' in frac else size)
            inner_size = max(1, int(size * (1 - 2 * min(pct, 0.45))))
            canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            canvas.alpha_composite(inner.resize((inner_size, inner_size)), ((size - inner_size) // 2, (size - inner_size) // 2))
            return canvas
        if t == 'layer-list':
            canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
            for it in root:
                im = render_drawable(a, res, package, it.get(NS + 'drawable'), size, depth + 1)
                if im is not None:
                    canvas.alpha_composite(im.convert('RGBA').resize((size, size)))
            return canvas
    img = raster_from(a, cands)
    if img is None:
        return None
    return (square(img) if trim else img.convert('RGBA')).resize((size, size))


def apk_icon(a, package):
    res = a.get_android_resources()
    ref = a.get_attribute_value('application', 'icon') or ''
    img = None
    try:
        img = render_drawable(a, res, package, ref, 288, trim=True)
    except Exception:
        img = None
    if img is None:
        cands = res_candidates(res, ref, package)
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
        elif tag in ('activity', 'activity-alias'):
            # <queries> 안의 HOME은 다른 앱을 찾는 용도라 빼고, 화면(activity)의 intent-filter만 본다.
            for c in el.iter('category'):
                if c.get(NS + 'name') == 'android.intent.category.HOME':
                    add('홈 화면 앱으로 쓰기')
    if package == APP_PKG and '앱 업데이트 설치' in labels:
        labels = ['앱 설치와 업데이트'] + [x for x in labels if x != '앱 업데이트 설치']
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
        zip_it = False
    elif path.suffix.lower() in ('.html', '.htm'):
        zip_it = True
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
    payload = pack(data) if zip_it else data
    a['file'] = {'name': fname, 'parts': put_file(aes, payload), **({'z': 'gzip'} if zip_it else {})}
    a['size'] = len(data)
    a['sha256'] = hashlib.sha256(data).hexdigest()
    if args.changes:
        a['changes'] = [c.strip() for c in args.changes.split('|') if c.strip()]
    elif not had_file:
        a['changes'] = ['처음 올렸어요']
    a['updated'] = today()
    a.setdefault('added', today())
    save_cat(aes, cat, secret)
    print(f"{a['id']}: {a['name']} {a['version']} 올림 ({len(data) / 1048576:.1f}MB"
          + (f" → 압축 {len(payload) / 1048576:.1f}MB" if zip_it else '') + f", 조각 {len(a['file']['parts'])}개)"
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
    Path(args.out).write_bytes(file_data(aes, a['file']))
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
    if SIGNING.exists():
        SIGNING.write_bytes(seal(aes, unseal(old_aes, SIGNING.read_bytes(), 'signing'), 'signing'))
    KEYFILE.write_text(new)
    save_cat(aes, cat, new)
    print('새 링크:', link_for(cat, new))
    print('예전 링크는 이제 안 열려요. 계속 쓸 친구한테 새 링크를 보내 주세요.')


def cmd_repack(args):
    """예전에 그대로 올린 웹 게임을 gzip으로 줄여서 다시 싼다. 버전, 바뀐 점, 지난 업데이트는 그대로 둔다."""
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    stale = []
    for a in cat['apps']:
        f = a.get('file')
        if not f or a.get('type') != 'web' or f.get('z') == 'gzip':
            continue
        data = read_file(aes, f['parts'])
        if a.get('sha256') and hashlib.sha256(data).hexdigest() != a['sha256']:
            sys.exit(f"{a['id']} 파일이 깨져 있어서 다시 싸지 않았어요.")
        stale += f['parts']
        f['parts'] = put_file(aes, pack(data))
        f['z'] = 'gzip'
        print(f"{a['id']:<14} {len(data) / 1048576:.2f}MB → {sum(p['n'] for p in f['parts']) / 1048576:.2f}MB")
    if stale:
        save_cat(aes, cat, secret)
        drop(stale)
    print(f"다시 싼 웹 게임 {len({p['src'].split('-')[0] for p in stale})}개")


APP = ROOT / 'app'
SIGNING = APP / 'signing.bin'
APP_PKG = 'io.github.zuup7.jupjup'


def app_signing(aes: AESGCM) -> dict:
    """줍줍스토어 앱 서명 키(PKCS12)를 꺼낸다. 없으면 새로 만든다.
    키는 스토어 키로 암호화해서 app/signing.bin 에 둔다. 같은 키로 서명해야 친구들이 덮어쓰기로 업데이트할 수 있다."""
    if SIGNING.exists():
        return json.loads(unseal(aes, SIGNING.read_bytes(), 'signing'))
    import subprocess
    import tempfile
    pw = secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory() as td:
        ks = Path(td) / 'k.p12'
        subprocess.run(['keytool', '-genkeypair', '-keystore', str(ks), '-storetype', 'PKCS12', '-storepass', pw,
                        '-keypass', pw, '-alias', 'jupjup', '-keyalg', 'RSA', '-keysize', '3072', '-validity', '10000',
                        '-dname', 'CN=zuup7, O=jupjup'], check=True, capture_output=True)
        sign = {'pass': pw, 'p12': base64.b64encode(ks.read_bytes()).decode()}
    SIGNING.write_bytes(seal(aes, json.dumps(sign).encode(), 'signing'))
    print('새 서명 키를 만들었어요: app/signing.bin')
    return sign


def cmd_app_build(args):
    """줍줍스토어 앱을 서명해서 빌드하고, incoming/jupjup/ 에 APK를, .well-known/assetlinks.json 에 앱 링크 확인 파일을 둔다."""
    import shutil
    import subprocess
    import tempfile
    from cryptography.hazmat.primitives.serialization import pkcs12
    secret = get_secret(args)
    aes = derive(secret)
    sign = app_signing(aes)
    with tempfile.TemporaryDirectory() as td:
        ks = Path(td) / 'k.p12'
        ks.write_bytes(base64.b64decode(sign['p12']))
        env = {**os.environ, 'JJ_KEYSTORE': str(ks), 'JJ_KEYSTORE_PASS': sign['pass']}
        gradle = str(APP / 'gradlew') if (APP / 'gradlew').exists() else 'gradle'
        subprocess.run([gradle, '-p', str(APP), ':store:assembleRelease', '--console=plain', '-q'], check=True, env=env)
        _, cert, _ = pkcs12.load_key_and_certificates(ks.read_bytes(), sign['pass'].encode())
        fp = cert.fingerprint(hashes.SHA256()).hex().upper()
    fp = ':'.join(fp[i:i + 2] for i in range(0, len(fp), 2))
    wk = ROOT / '.well-known'
    wk.mkdir(exist_ok=True)
    (wk / 'assetlinks.json').write_text(json.dumps([{
        'relation': ['delegate_permission/common.handle_all_urls'],
        'target': {'namespace': 'android_app', 'package_name': APP_PKG, 'sha256_cert_fingerprints': [fp]}}], indent=2) + '\n')
    apk = APP / 'store/build/outputs/apk/release/store-release.apk'
    info = parse_apk(apk)
    out = ROOT / 'incoming' / 'jupjup' / f"jupjup-{info['version']}.apk"
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(apk, out)
    print(f"빌드: {out} ({out.stat().st_size / 1048576:.1f}MB, {info['version']}, 코드 {info['code']})")
    print('인증서 SHA-256:', fp)
    print('다음: python3 tools/jupjup.py upload jupjup', out.relative_to(ROOT))


COMMENT_URL = re.compile(r'^https://[a-z0-9-]+(\.[a-z0-9-]+)*\.(firebasedatabase\.app|firebaseio\.com)$')


OWNERFILE = ROOT / '.jupjup-owner'


def owner_key() -> str:
    """댓글 관리 키. 규칙과 만든 사람 폰에만 있고 카탈로그·깃에는 안 넣는다(.jupjup-owner, 깃에서 무시됨)."""
    if OWNERFILE.exists():
        k = OWNERFILE.read_text().strip()
        if re.fullmatch(r'[\w-]{20,64}', k):
            return k
    abc = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    k = ''.join(secrets.choice(abc) for _ in range(32))
    OWNERFILE.write_text(k + '\n')
    return k


def comment_rules(ns: str, owner: str) -> str:
    """파이어베이스 Realtime Database 규칙. 방 이름(ns) 아래 앱마다 새로 쓰기와 지우기만 된다(고치기 불가).
    지우기는 같은 요청에서 _p/<앱>/<id>에 그 댓글의 지우기 키(_k, 올릴 때 함께 씀) 또는 관리 키(owner)를 써야 허락된다."""
    app = '$app.matches(/^[a-z0-9_-]+$/) && $app.length <= 40'
    room = f"root.child('{ns}')"
    return json.dumps({'rules': {ns: {
        '_k': {'$app': {'$id': {'.write': '!data.exists() && newData.isString() && newData.val().length >= 20 && newData.val().length <= 64'
                                          f' && !{room}.child($app).child($id).exists() && newData.parent().parent().parent().child($app).child($id).exists()'}}},
        '_p': {'$app': {'$id': {'.write': f"newData.isString() && (newData.val() === {room}.child('_k').child($app).child($id).val() || newData.val() === '{owner}')"}}},
        '$app': {'.read': app, '$id': {
        '.write': "(!data.exists() && newData.exists()) || (data.exists() && !newData.exists() && newData.parent().parent().child('_p').child($app).child($id).exists())",
        '.validate': app + " && newData.hasChildren(['n', 'm', 't'])",
        'n': {'.validate': 'newData.isString() && newData.val().length >= 1 && newData.val().length <= 20'},
        'm': {'.validate': 'newData.isString() && newData.val().length >= 1 && newData.val().length <= 500'},
        't': {'.validate': 'newData.val() === now'},
        'd': {'.validate': 'newData.isString() && newData.val().length <= 20'},
        '$other': {'.validate': False}}}}}}, indent=2, ensure_ascii=False)


def cmd_comments(args):
    """댓글 저장소(파이어베이스) 설정. 주소와 방 이름은 카탈로그 안에만 둔다."""
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    st = cat.setdefault('store', {})
    c = dict(st.get('comments') or {})
    changed = False
    if not re.fullmatch(r'[A-Za-z0-9]{8,40}', c.get('ns') or ''):
        abc = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
        c['ns'] = 'c' + ''.join(secrets.choice(abc) for _ in range(21))
        c.setdefault('url', '')
        changed = True
    if args.action == 'url':
        u = (args.value or '').strip().rstrip('/')
        if not COMMENT_URL.match(u):
            sys.exit('파이어베이스 Realtime Database 주소가 아니에요 (https://…firebasedatabase.app)')
        c['url'] = u
        changed = True
    elif args.action == 'off':
        c['url'] = ''
        changed = True
    if changed:
        st['comments'] = c
        save_cat(aes, cat, secret)
    if args.action == 'rules':
        print(comment_rules(c['ns'], owner_key()))
        return
    if args.action == 'owner':
        print(owner_key())
        return
    print('댓글:', f"켜짐 ({c['url']})" if c.get('url') else '꺼짐 (comments url <주소> 로 켠다)')


def cmd_store(args):
    """다운로드 알림(ntfy 주제)과 횟수(abacus 이름공간) 설정."""
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    st = cat['store']
    for key, val in (('ntfy', args.ntfy), ('stats', args.stats)):
        if val is None:
            continue
        if val == 'off':
            st.pop(key, None)
        elif val == 'auto':
            st[key] = 'jupjup-' + secrets.token_hex(6)
        elif re.fullmatch(r'[A-Za-z0-9_-]{3,64}', val):
            st[key] = val
        else:
            sys.exit(f'{key} 값은 영문·숫자·-·_ 3~64자여야 해요.')
    save_cat(aes, cat, secret)
    print('알림 주제(ntfy):', st.get('ntfy', '없음'))
    print('횟수 이름공간(abacus):', st.get('stats', '없음'))


def cmd_check(args):
    secret = get_secret(args)
    aes = derive(secret)
    cat = load_cat(aes)
    bad = 0
    for a in cat['apps']:
        if a.get('file'):
            data = file_data(aes, a['file'])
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

    p = sub.add_parser('store', parents=[common], help='다운로드 알림·횟수 설정 (auto, off, 직접 이름)')
    p.add_argument('--ntfy', help='ntfy.sh 알림 주제')
    p.add_argument('--stats', help='abacus 횟수 이름공간')
    p.set_defaults(fn=cmd_store)

    p = sub.add_parser('comments', parents=[common], help='댓글 켜기·끄기, 파이어베이스 규칙 보기')
    p.add_argument('action', nargs='?', default='status', choices=['status', 'url', 'off', 'rules', 'owner'])
    p.add_argument('value', nargs='?', help='url 일 때 파이어베이스 Realtime Database 주소')
    p.set_defaults(fn=cmd_comments)

    p = sub.add_parser('app-build', parents=[common], help='줍줍스토어 앱 빌드 (서명, assetlinks.json)')
    p.set_defaults(fn=cmd_app_build)

    p = sub.add_parser('repack', parents=[common], help='예전에 올린 웹 게임을 압축해서 다시 싸기')
    p.set_defaults(fn=cmd_repack)

    p = sub.add_parser('check', parents=[common], help='파일이 다 멀쩡한지 확인')
    p.add_argument('--clean', action='store_true', help='안 쓰는 파일 지우기')
    p.set_defaults(fn=cmd_check)

    args = ap.parse_args()
    args.fn(args)


if __name__ == '__main__':
    main()
