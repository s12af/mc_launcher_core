"""Minecraft 加载器安装命令行工具（安装专用，无启动命令拼接）。

子命令：
  install  <mc版本> <loader> [-v auto|<版本>] [-d .minecraft] [--vanilla-dir 名称]
  resolve  <mc版本> <loader>
  java     <版本id> [-d .minecraft]

loader 支持：fabric / quilt / forge / neoforge

示例：
  mc_launcher_core install 26.3 neoforge -v auto -d E:\\mwcl\\.minecraft --vanilla-dir 3开a
  mc_launcher_core install 1.20.1 forge -v auto -d E:\\mwcl\\.minecraft
  mc_launcher_core resolve 26.3 neoforge
  mc_launcher_core java 3开a -d E:\\mwcl\\.minecraft

打包示例（PyInstaller）：
  pyinstaller --onefile --name mc_launcher_core mc_launcher_core.py

打包后配置文件查找顺序：
  1. --config 指定路径
  2. EXE 同级目录/config/java_config.json
  3. EXE 同级目录/java_config.json
  4. 当前工作目录/config/java_config.json
  5. .minecraft/config/java_config.json 及其上级目录
  6. 模块目录或 _MEIPASS/config/java_config.json
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

BMCLAPI_BASE = 'https://bmclapi2.bangbang93.com'
SJTU_MIRROR_ROOT = 'https://mirror.sjtu.edu.cn/bmclapi'
DEFAULT_USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) mc_launcher_core/1.0'

FABRIC_PROFILE_URLS = [
    BMCLAPI_BASE + '/fabric-meta/v2/versions/loader/{mc}/{ver}/profile/json',
    'https://meta.fabricmc.net/v2/versions/loader/{mc}/{ver}/profile/json',
]
FABRIC_LOADER_LIST_URLS = [
    BMCLAPI_BASE + '/fabric-meta/v2/versions/loader/{mc}',
    'https://meta.fabricmc.net/v2/versions/loader/{mc}',
]

QUILT_PROFILE_URLS = [
    'https://meta.quiltmc.org/v3/versions/loader/{mc}/{ver}/profile/json',
]
QUILT_LOADER_LIST_URLS = [
    'https://meta.quiltmc.org/v3/versions/loader/{mc}',
]

FORGE_INSTALLER_URLS = [
    BMCLAPI_BASE + '/maven/net/minecraftforge/forge/{mc}-{ver}/forge-{mc}-{ver}-installer.jar',
    'https://maven.minecraftforge.net/net/minecraftforge/forge/{mc}-{ver}/forge-{mc}-{ver}-installer.jar',
]
FORGE_PROMOTIONS_URLS = [
    'https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json',
    BMCLAPI_BASE + '/forge/promotions_slim.json',
]

NEOFORGE_LEGACY_METADATA_URLS = [
    SJTU_MIRROR_ROOT + '/net/neoforged/forge/maven-metadata.xml',
    BMCLAPI_BASE + '/maven/net/neoforged/forge/maven-metadata.xml',
    'https://maven.neoforged.net/releases/net/neoforged/forge/maven-metadata.xml',
]
NEOFORGE_LEGACY_INSTALLER_URLS = [
    SJTU_MIRROR_ROOT + '/net/neoforged/forge/{mc}-{ver}/forge-{mc}-{ver}-installer.jar',
    BMCLAPI_BASE + '/maven/net/neoforged/forge/{mc}-{ver}/forge-{mc}-{ver}-installer.jar',
    'https://maven.neoforged.net/releases/net/neoforged/forge/{mc}-{ver}/forge-{mc}-{ver}-installer.jar',
]

NEOFORGE_MODERN_METADATA_URLS = [
    SJTU_MIRROR_ROOT + '/net/neoforged/neoforge/maven-metadata.xml',
    BMCLAPI_BASE + '/maven/net/neoforged/neoforge/maven-metadata.xml',
    'https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml',
]
NEOFORGE_MODERN_INSTALLER_URLS = [
    SJTU_MIRROR_ROOT + '/net/neoforged/neoforge/{ver}/neoforge-{ver}-installer.jar',
    BMCLAPI_BASE + '/maven/net/neoforged/neoforge/{ver}/neoforge-{ver}-installer.jar',
    'https://maven.neoforged.net/releases/net/neoforged/neoforge/{ver}/neoforge-{ver}-installer.jar',
]

MIRROR_MAP = [
    ('https://maven.neoforged.net/releases/', SJTU_MIRROR_ROOT + '/'),
    ('https://maven.minecraftforge.net/', BMCLAPI_BASE + '/maven/'),
    ('https://libraries.minecraft.net/', BMCLAPI_BASE + '/maven/'),
    ('https://maven.fabricmc.net/', BMCLAPI_BASE + '/maven/'),
    ('https://maven.quiltmc.org/repository/release/', BMCLAPI_BASE + '/maven/'),
    ('https://piston-meta.mojang.com/', BMCLAPI_BASE + '/'),
    ('https://piston-data.mojang.com/', BMCLAPI_BASE + '/'),
]

LOADER_TYPES = ('fabric', 'quilt', 'forge', 'neoforge')
_CURRENT_OS = {'linux': 'linux', 'darwin': 'osx', 'win32': 'windows'}.get(sys.platform, 'windows')
_CURRENT_ARCH = platform.machine().lower()

_QUIET = False


def log(msg):
    if not _QUIET:
        print('[mc_launcher_core] %s' % msg)


# ---------------- 自动版本解析 ----------------

def resolve_loader_version(mc_version, loader_type):
    loader_type = loader_type.lower()
    if loader_type == 'fabric':
        return _resolve_fabric_loader(mc_version)
    if loader_type == 'quilt':
        return _resolve_quilt_loader(mc_version)
    if loader_type == 'forge':
        return _resolve_forge_loader(mc_version)
    if loader_type == 'neoforge':
        return _resolve_neoforge_loader(mc_version)
    raise ValueError('不支持的加载器类型: %s' % loader_type)


def _resolve_fabric_loader(mc_version):
    urls = [u.format(mc=mc_version) for u in FABRIC_LOADER_LIST_URLS]
    data = json.loads(try_sources_bytes(urls).decode('utf-8'))
    if not isinstance(data, list) or not data:
        raise RuntimeError('Fabric Meta 返回空列表: MC %s' % mc_version)
    for item in data:
        loader = item.get('loader') or {}
        if loader.get('stable', False) and loader.get('version'):
            v = loader['version']
            log('Fabric 自动选中 stable 版本: %s' % v)
            return v
    v = (data[0].get('loader') or {}).get('version')
    if not v:
        raise RuntimeError('无法从 Fabric Meta 解析 loader 版本')
    log('Fabric 无 stable，取最新: %s' % v)
    return v


def _resolve_quilt_loader(mc_version):
    urls = [u.format(mc=mc_version) for u in QUILT_LOADER_LIST_URLS]
    data = json.loads(try_sources_bytes(urls).decode('utf-8'))
    if not isinstance(data, list) or not data:
        raise RuntimeError('Quilt Meta 返回空列表: MC %s' % mc_version)

    versions = []
    for item in data:
        loader = item.get('loader') or {}
        v = loader.get('version') or item.get('version')
        if v:
            versions.append(v)
    if not versions:
        raise RuntimeError('无法从 Quilt Meta 解析 loader 版本')

    # MC 26.x：排除内置 ASM 过旧的版本，避免 Java 25 字节码解析失败
    if _is_mc_version_at_least(mc_version, (26, 0)):
        blacklist = {
            '0.24.0', '0.23.0', '0.22.0', '0.21.0', '0.20.0',
            '0.19.0', '0.18.0', '0.17.0',
        }
        versions = [v for v in versions if v not in blacklist]
        for v in versions:
            if v.startswith(('0.31.', '0.32.', '0.33.')):
                log('Quilt 自动选中 MC 26.x 兼容版本: %s' % v)
                return v

    stable = [v for v in versions if '-' not in v]
    if stable:
        log('Quilt 自动选中稳定版: %s' % stable[0])
        return stable[0]
    log('Quilt 无稳定版，取最新预发布版: %s' % versions[0])
    return versions[0]


def _is_mc_version_at_least(mc_version, min_tuple):
    parts = mc_version.split('.')
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
    except (IndexError, ValueError):
        return False
    return (major, minor) >= min_tuple


def _resolve_forge_loader(mc_version):
    data = json.loads(try_sources_bytes(FORGE_PROMOTIONS_URLS).decode('utf-8'))
    promos = data.get('promos', data)
    recommended = promos.get(mc_version + '-recommended')
    latest = promos.get(mc_version + '-latest')
    raw = recommended or latest
    if not raw:
        raise RuntimeError('Forge promotions 中没有 MC %s 的推荐或最新版本' % mc_version)
    if '-' in raw and raw.startswith(mc_version + '-'):
        ver = raw.split('-', 1)[1]
    else:
        ver = raw
    log('Forge 自动选中版本: %s（%s）' % (ver, 'recommended' if recommended else 'latest'))
    return ver


def _is_mc_version_at_least_1_20_2(mc_version):
    parts = mc_version.split('.')
    try:
        major, minor = int(parts[0]), int(parts[1])
        patch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    except (IndexError, ValueError):
        return False
    if major > 1:
        return True
    if major == 1:
        if minor > 20:
            return True
        if minor == 20 and patch >= 2:
            return True
    return False


def _resolve_neoforge_loader(mc_version):
    if _is_mc_version_at_least_1_20_2(mc_version):
        xml_bytes = try_sources_bytes(NEOFORGE_MODERN_METADATA_URLS)
        root = ET.fromstring(xml_bytes)
        versions = [(node.text or '').strip() for node in root.iter('version') if (node.text or '').strip()]
        prefix = mc_version + '.'
        candidates = [
            v for v in versions
            if v.startswith(prefix) and not any(
                s in v.lower() for s in ('-beta', '-alpha', '-pre', '-snapshot')
            )
        ]
        if not candidates:
            candidates = [v for v in versions if v.startswith(prefix)]
        if not candidates:
            raise RuntimeError('NeoForge modern metadata 中没有匹配 MC %s 的版本' % mc_version)

        def ver_key(v):
            return tuple(int(re.match(r'(\d+)', p).group(1)) if re.match(r'(\d+)', p) else 0 for p in v.split('.'))
        candidates.sort(key=ver_key, reverse=True)
        chosen = candidates[0]
        log('NeoForge (modern) 自动选中版本: %s' % chosen)
        return chosen

    xml_bytes = try_sources_bytes(NEOFORGE_LEGACY_METADATA_URLS)
    root = ET.fromstring(xml_bytes)
    versions = [(node.text or '').strip() for node in root.iter('version') if (node.text or '').strip()]
    prefix_dash = mc_version + '-'
    candidates = [v for v in versions if v.startswith(prefix_dash)]
    if not candidates:
        raise RuntimeError('NeoForge legacy metadata 中没有匹配 MC %s 的版本' % mc_version)

    def legacy_ver_key(full_ver):
        loader_part = full_ver.split('-', 1)[1]
        return tuple(int(re.match(r'(\d+)', p).group(1)) if re.match(r'(\d+)', p) else 0 for p in loader_part.split('.'))
    candidates.sort(key=legacy_ver_key, reverse=True)
    chosen_full = candidates[0]
    chosen_loader_ver = chosen_full.split('-', 1)[1]
    log('NeoForge (legacy) 自动选中版本: %s（完整: %s）' % (chosen_loader_ver, chosen_full))
    return chosen_loader_ver


# ---------------- 网络 / 镜像 ----------------

def rewrite_mirror(url):
    for official, mirror in MIRROR_MAP:
        if url.startswith(official):
            return mirror + url[len(official):]
    return url


def _fetch_bytes(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': DEFAULT_USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def try_sources_bytes(urls, timeout=60, sha1=None):
    last_err = None
    for u in urls:
        if not u:
            continue
        try:
            data = _fetch_bytes(u, timeout)
            if sha1 and hashlib.sha1(data).hexdigest() != sha1:
                continue
            return data
        except Exception as e:
            last_err = e
    if last_err:
        raise last_err
    raise RuntimeError('all sources failed')


def sha1_of(path):
    if not os.path.isfile(path):
        return None
    h = hashlib.sha1()
    try:
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 16), b''):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def write_file_atomic(path, data):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.part'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)


def hardlink_or_copy(src, dst):
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def backup_file(path, backup_path):
    if os.path.isfile(path):
        try:
            shutil.copy2(path, backup_path)
        except Exception:
            pass


# ---------------- Java ----------------

def normalize_java_path(path):
    path = str(path).strip().strip('"')
    if path.lower().endswith('javaw.exe'):
        path = path[:-len('javaw.exe')] + 'java.exe'
    return path


def find_java_config(mc_dir=None, config_path=None):
    """兼容源码运行与 PyInstaller 打包后的配置查找。"""
    if config_path and os.path.isfile(config_path):
        return config_path
    candidates = []

    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        candidates.append(os.path.join(exe_dir, 'config', 'java_config.json'))
        candidates.append(os.path.join(exe_dir, 'java_config.json'))

    candidates.append(os.path.join(os.getcwd(), 'config', 'java_config.json'))

    if mc_dir:
        candidates.append(os.path.join(mc_dir, 'config', 'java_config.json'))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(mc_dir)), 'config', 'java_config.json'))

    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        candidates.append(os.path.join(sys._MEIPASS, 'config', 'java_config.json'))

    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config', 'java_config.json'))

    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def load_java_config(mc_dir=None, config_path=None):
    path = find_java_config(mc_dir, config_path)
    if not path:
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        raw = json.load(f)
    return {int(k): normalize_java_path(v) for k, v in raw.items()}


def get_java_path(java_version=None, mc_dir=None, config_path=None):
    javas = load_java_config(mc_dir, config_path)
    if not javas:
        return None
    if java_version is None:
        return javas[max(javas)]
    need = int(java_version)
    if need in javas:
        return javas[need]
    higher = [v for v in javas if v >= need]
    if higher:
        return javas[min(higher)]
    return javas[max(javas)]


def read_version_json(version_id, mc_dir):
    path = os.path.join(mc_dir, 'versions', version_id, version_id + '.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def get_required_java_major(version_id, mc_dir):
    seen, current, last = set(), version_id, version_id
    while current and current not in seen:
        seen.add(current)
        try:
            data = read_version_json(current, mc_dir)
        except Exception:
            break
        last = current
        jv = data.get('javaVersion')
        if isinstance(jv, dict) and jv.get('majorVersion') is not None:
            return int(jv['majorVersion']), current
        current = data.get('inheritsFrom')
    return None, last


def get_java_for_mc(mc_version, mc_dir=None, config_path=None):
    parts = mc_version.split('.')
    try:
        major, minor = int(parts[0]), int(parts[1])
        patch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    except (IndexError, ValueError):
        major, minor, patch = 1, 20, 0
    if (major, minor) < (1, 17):
        need = 8
    elif (major, minor) == (1, 17):
        need = 16
    elif (major, minor) < (1, 20) or ((major, minor) == (1, 20) and patch <= 4):
        need = 17
    else:
        need = 21
    return get_java_path(need, mc_dir, config_path)


def resolve_installer_java(mc_dir, vanilla_dir, mc_version, config_path=None, override_java=None):
    if override_java:
        return normalize_java_path(override_java)
    try:
        major, _ = get_required_java_major(vanilla_dir, mc_dir)
        if major is not None:
            p = get_java_path(major, mc_dir, config_path)
            if p:
                return p
    except Exception:
        pass
    return get_java_for_mc(mc_version, mc_dir, config_path) or 'java'


# ---------------- 临时标准目录 ----------------

def make_fake_standard_dir(mc_dir, vanilla_dir, mc_version):
    standard_dir = os.path.join(mc_dir, 'versions', mc_version)
    if os.path.isdir(standard_dir):
        return False
    custom_dir = os.path.join(mc_dir, 'versions', vanilla_dir)
    custom_json = os.path.join(custom_dir, vanilla_dir + '.json')
    custom_jar = os.path.join(custom_dir, vanilla_dir + '.jar')
    if not os.path.isfile(custom_json) or not os.path.isfile(custom_jar):
        raise RuntimeError('原版目录不完整: %s 缺少 json 或 jar' % custom_dir)
    os.makedirs(standard_dir, exist_ok=True)
    with open(custom_json, 'r', encoding='utf-8') as f:
        data = json.load(f)
    data['id'] = mc_version
    data['jar'] = mc_version
    with open(os.path.join(standard_dir, mc_version + '.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    hardlink_or_copy(custom_jar, os.path.join(standard_dir, mc_version + '.jar'))
    return True


def cleanup_fake_standard_dir(mc_dir, mc_version):
    standard_dir = os.path.join(mc_dir, 'versions', mc_version)
    if os.path.isdir(standard_dir):
        try:
            shutil.rmtree(standard_dir)
        except Exception:
            pass


# ---------------- Maven / 下载 ----------------

def maven_rel_path(name):
    ext = 'jar'
    if '@' in name:
        name, ext = name.rsplit('@', 1)
    parts = name.split(':')
    if len(parts) < 3:
        return None
    group, artifact, version = parts[0], parts[1], parts[2]
    classifier = '-' + parts[3] if len(parts) > 3 else ''
    return '%s/%s/%s/%s-%s%s.%s' % (
        group.replace('.', '/'), artifact, version, artifact, version, classifier, ext)


def arch_matches(arch):
    a = arch.lower()
    m = _CURRENT_ARCH
    return a == m or (a == 'x86' and m in ('x86', 'i386', 'i686')) or (a == 'x86_64' and m in ('x86_64', 'amd64'))


def match_rules(rules):
    if not rules:
        return True
    allowed = False
    for rule in rules:
        os_info = rule.get('os') or {}
        if os_info.get('name') and os_info['name'] != _CURRENT_OS:
            continue
        if os_info.get('arch') and not arch_matches(os_info['arch']):
            continue
        allowed = rule.get('action', 'allow') == 'allow'
    return allowed


def download_library(lib, mc_dir, mirror_first=True):
    name = lib.get('name')
    if not name:
        return None
    artifact = (lib.get('downloads') or {}).get('artifact') or {}
    rel = artifact.get('path') or maven_rel_path(name)
    if not rel:
        return None
    local = os.path.join(mc_dir, 'libraries', rel.replace('/', os.sep))
    if os.path.isfile(local):
        return local
    urls = []
    if artifact.get('url'):
        urls.append(artifact['url'])
    if lib.get('url'):
        urls.append(lib['url'].rstrip('/') + '/' + rel)
    urls.extend([
        'https://libraries.minecraft.net/' + rel,
        'https://maven.minecraftforge.net/' + rel,
        'https://maven.neoforged.net/releases/' + rel,
        'https://maven.fabricmc.net/' + rel,
        'https://repo1.maven.org/maven2/' + rel,
    ])
    expanded = []
    for u in urls:
        if mirror_first:
            m = rewrite_mirror(u)
            if m != u:
                expanded.append(m)
        expanded.append(u)
    os.makedirs(os.path.dirname(local), exist_ok=True)
    for u in expanded:
        try:
            write_file_atomic(local, _fetch_bytes(u, 60))
            return local
        except Exception:
            continue
    return None


def download_libraries(libs, mc_dir, mirror_first=True):
    ok = 0
    for lib in libs:
        if match_rules(lib.get('rules')) and download_library(lib, mc_dir, mirror_first):
            ok += 1
    return ok


def pre_download_installer_deps(installer_path, mc_dir, loader_type):
    log('预下载 %s 安装器依赖...' % loader_type)
    libs, seen = [], set()
    try:
        with zipfile.ZipFile(installer_path, 'r') as zf:
            names = zf.namelist()
            for fname in ('install_profile.json', 'version.json'):
                if fname in names:
                    data = json.loads(zf.read(fname).decode('utf-8'))
                    for lib in data.get('libraries', []):
                        n = lib.get('name')
                        if n and n not in seen:
                            seen.add(n)
                            libs.append(lib)
    except Exception as e:
        log('警告：解析安装器内部 JSON 失败: %s' % e)
        return 0
    ok = download_libraries(libs, mc_dir, True)
    log('预下载完成：%d/%d' % (ok, len(libs)))
    return ok


# ---------------- Fabric / Quilt ----------------

def _full_lib_name(lib):
    return lib.get('name', '')


def append_missing_vanilla_libs(target_data, vanilla_data):
    existing = {_full_lib_name(l) for l in target_data.get('libraries', [])}
    added = []
    for lib in vanilla_data.get('libraries', []):
        n = _full_lib_name(lib)
        if n and n not in existing:
            target_data.setdefault('libraries', []).append(lib)
            existing.add(n)
            added.append(n)
    if added:
        log('已补回 %d 个缺失的原版库（如 %s）' % (len(added), added[0]))


def flatten_merge_vanilla_and_loader(vanilla_data, loader_data, loader_kind):
    merged = json.loads(json.dumps(loader_data))
    libs = list(vanilla_data.get('libraries', []))
    existing = {_full_lib_name(l) for l in libs}
    for lib in loader_data.get('libraries', []):
        n = _full_lib_name(lib)
        if n and n not in existing:
            libs.append(lib)
            existing.add(n)
    merged['libraries'] = libs

    v_args = vanilla_data.get('arguments') or {}
    f_args = loader_data.get('arguments') or {}
    merged['arguments'] = {
        'default-user-jvm': v_args.get('default-user-jvm') or f_args.get('default-user-jvm', []),
        'jvm': list(v_args.get('jvm', [])) + list(f_args.get('jvm', [])),
        'game': list(v_args.get('game', [])) + list(f_args.get('game', [])),
    }
    for key in ('assetIndex', 'assets', 'downloads', 'javaVersion', 'logging',
                'releaseTime', 'time', 'type', 'complianceLevel', 'minimumLauncherVersion'):
        if key not in merged and key in vanilla_data:
            merged[key] = vanilla_data[key]
    if 'clientVersion' not in merged:
        merged['clientVersion'] = vanilla_data.get('clientVersion')
    return merged


def install_fabric_like(mc_version, loader_version, loader_type, mc_dir,
                        vanilla_dir=None, mirror_first=True, config_path=None):
    vanilla_dir = vanilla_dir or mc_version
    target_dir = os.path.join(mc_dir, 'versions', vanilla_dir)
    target_json = os.path.join(target_dir, vanilla_dir + '.json')
    if not os.path.isfile(target_json):
        raise RuntimeError('目标原版 JSON 不存在: %s' % target_json)
    with open(target_json, 'r', encoding='utf-8') as f:
        vanilla_data = json.load(f)

    urls = [u.format(mc=mc_version, ver=loader_version)
            for u in (FABRIC_PROFILE_URLS if loader_type == 'fabric' else QUILT_PROFILE_URLS)]
    profile = json.loads(try_sources_bytes(urls).decode('utf-8'))

    log('下载 %s 依赖库...' % loader_type)
    download_libraries(profile.get('libraries', []), mc_dir, mirror_first)

    merged = flatten_merge_vanilla_and_loader(vanilla_data, profile, loader_type)
    merged['id'] = vanilla_dir
    merged['jar'] = vanilla_dir
    merged.pop('inheritsFrom', None)

    backup_file(target_json, target_json + '.vanilla-backup')
    with open(target_json, 'w', encoding='utf-8') as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return vanilla_dir


# ---------------- Forge / NeoForge ----------------

def ensure_launcher_profiles(mc_dir):
    path = os.path.join(mc_dir, 'launcher_profiles.json')
    if not os.path.isfile(path):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'profiles': {}}, f, indent=2, ensure_ascii=False)


def download_installer(mc_version, loader_version, loader_type, mc_dir):
    cache_dir = os.path.join(mc_dir, 'installers')
    os.makedirs(cache_dir, exist_ok=True)
    dest = os.path.join(cache_dir, '%s-%s-installer.jar' % (loader_type, loader_version))

    if loader_type == 'neoforge':
        if _is_mc_version_at_least_1_20_2(mc_version):
            urls = [u.format(ver=loader_version) for u in NEOFORGE_MODERN_INSTALLER_URLS]
        else:
            urls = [u.format(mc=mc_version, ver=loader_version) for u in NEOFORGE_LEGACY_INSTALLER_URLS]
    else:
        urls = [u.format(mc=mc_version, ver=loader_version) for u in FORGE_INSTALLER_URLS]

    write_file_atomic(dest, try_sources_bytes(urls, timeout=120))
    return dest


def run_installer(java_path, installer_path, mc_dir, loader_type, offline=True):
    ensure_launcher_profiles(mc_dir)
    cmd = [java_path, '-jar', installer_path, '--installClient', os.path.abspath(mc_dir)]
    if offline:
        cmd.append('--offline')
    lines = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding='utf-8', errors='replace', bufsize=1)
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            print('  ' + line)
        lines.append(line)
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError('安装器失败 (exit=%d):\n%s' % (proc.returncode, '\n'.join(lines[-25:])))


def snapshot_versions(mc_dir):
    vdir = os.path.join(mc_dir, 'versions')
    return set(os.listdir(vdir)) if os.path.isdir(vdir) else set()


def find_generated_version(mc_dir, loader_type, loader_version, before_set):
    vdir = os.path.join(mc_dir, 'versions')
    after = set(os.listdir(vdir)) if os.path.isdir(vdir) else set()
    candidates = []
    for name in (after - before_set):
        jp = os.path.join(vdir, name, name + '.json')
        if os.path.isfile(jp):
            candidates.append((os.path.getmtime(jp), name))
    if candidates:
        return max(candidates)[1]
    for name in after:
        if loader_type in name.lower() and loader_version in name:
            jp = os.path.join(vdir, name, name + '.json')
            if os.path.isfile(jp):
                candidates.append((os.path.getmtime(jp), name))
    if candidates:
        return max(candidates)[1]
    raise RuntimeError('未找到安装器生成的版本目录')


def apply_generated_version_safely(mc_dir, generated_id, target_id,
                                    loader_type, loader_version):
    versions_dir = os.path.join(mc_dir, 'versions')
    gen_dir = os.path.join(versions_dir, generated_id)
    tgt_dir = os.path.join(versions_dir, target_id)
    os.makedirs(tgt_dir, exist_ok=True)

    gen_json = os.path.join(gen_dir, generated_id + '.json')
    gen_jar = os.path.join(gen_dir, generated_id + '.jar')
    tgt_json = os.path.join(tgt_dir, target_id + '.json')
    tgt_jar = os.path.join(tgt_dir, target_id + '.jar')

    if not os.path.isfile(gen_json):
        raise RuntimeError('安装器未生成 JSON: %s' % gen_json)

    with open(gen_json, 'r', encoding='utf-8') as f:
        data = json.load(f)

    vanilla_data = None
    if os.path.isfile(tgt_json):
        try:
            with open(tgt_json, 'r', encoding='utf-8') as f:
                cand = json.load(f)
            if not cand.get('inheritsFrom') and 'neoforge' not in (cand.get('mainClass') or '').lower():
                vanilla_data = cand
        except Exception:
            pass

    if data.get('inheritsFrom') and vanilla_data:
        data = flatten_merge_vanilla_and_loader(vanilla_data, data, loader_type)
    elif vanilla_data:
        append_missing_vanilla_libs(data, vanilla_data)

    # 防止旧数据污染：patched jar 只留在 libraries/，绝不能进版本 JSON
    data['libraries'] = [
        l for l in data.get('libraries', [])
        if 'minecraft-client-patched' not in (l.get('name') or '')
    ]

    data['id'] = target_id
    if data.get('jar') == generated_id:
        data['jar'] = target_id
    data.pop('inheritsFrom', None)

    backup_file(tgt_json, tgt_json + '.vanilla-backup')
    with open(tgt_json, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    if os.path.isfile(gen_jar):
        backup_file(tgt_jar, tgt_jar + '.vanilla-backup')
        shutil.move(gen_jar, tgt_jar)

    if os.path.abspath(gen_dir) != os.path.abspath(tgt_dir):
        try:
            shutil.rmtree(gen_dir)
        except Exception:
            pass
    log('安装器产物已应用到 %s' % tgt_dir)


def install_forge_like(mc_version, loader_version, loader_type, mc_dir,
                       vanilla_dir=None, mirror_first=True, config_path=None,
                       java_path=None):
    vanilla_dir = vanilla_dir or mc_version
    target_dir = os.path.join(mc_dir, 'versions', vanilla_dir)
    if not os.path.isdir(target_dir):
        raise RuntimeError('目标原版目录不存在: %s' % target_dir)

    installer_java = resolve_installer_java(
        mc_dir, vanilla_dir, mc_version, config_path, override_java=java_path)
    log('安装器使用 Java: %s' % installer_java)

    fake_created = False
    if vanilla_dir != mc_version:
        fake_created = make_fake_standard_dir(mc_dir, vanilla_dir, mc_version)

    try:
        before = snapshot_versions(mc_dir)
        installer = download_installer(mc_version, loader_version, loader_type, mc_dir)
        pre_download_installer_deps(installer, mc_dir, loader_type)
        try:
            run_installer(installer_java, installer, mc_dir, loader_type, offline=True)
        except RuntimeError:
            log('--offline 失败，尝试在线模式...')
            run_installer(installer_java, installer, mc_dir, loader_type, offline=False)
        generated_id = find_generated_version(mc_dir, loader_type, loader_version, before)
    finally:
        if fake_created:
            cleanup_fake_standard_dir(mc_dir, mc_version)

    if generated_id == vanilla_dir:
        return vanilla_dir
    apply_generated_version_safely(mc_dir, generated_id, vanilla_dir, loader_type, loader_version)
    return vanilla_dir


# ---------------- 统一入口 ----------------

def install_loader(mc_version, loader_version, loader_type, mc_dir,
                   vanilla_dir=None, mirror_first=True, config_path=None,
                   java_path=None):
    loader_type = loader_type.lower()
    if loader_type not in LOADER_TYPES:
        raise ValueError('不支持的加载器类型: %s' % loader_type)

    mc_dir = os.path.abspath(mc_dir)
    vanilla_dir = vanilla_dir or mc_version

    if not loader_version or str(loader_version).lower() == 'auto':
        loader_version = resolve_loader_version(mc_version, loader_type)
        log('自动选择的加载器版本: %s' % loader_version)

    if loader_type in ('fabric', 'quilt'):
        return install_fabric_like(mc_version, loader_version, loader_type, mc_dir,
                                   vanilla_dir, mirror_first, config_path)
    return install_forge_like(mc_version, loader_version, loader_type, mc_dir,
                              vanilla_dir, mirror_first, config_path, java_path)


# ---------------- CLI ----------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog='mc_launcher_core',
        description='Minecraft 加载器安装命令行工具（Fabric / Quilt / Forge / NeoForge）'
    )
    parser.add_argument('-q', '--quiet', action='store_true', help='减少日志输出')

    sub = parser.add_subparsers(dest='command', required=True)

    p_install = sub.add_parser('install', help='安装加载器')
    p_install.add_argument('mc_version', help='Minecraft 版本，如 26.3')
    p_install.add_argument('loader', choices=LOADER_TYPES, help='加载器类型')
    p_install.add_argument('-v', '--loader-version', default='auto',
                           help='加载器版本，默认 auto 自动选择')
    p_install.add_argument('-d', '--dir', default='.minecraft',
                           help='.minecraft 目录，默认当前目录下 .minecraft')
    p_install.add_argument('--vanilla-dir', default=None,
                           help='目标实例目录名（versions/ 下），默认等于 mc_version')
    p_install.add_argument('--config', default=None, help='java_config.json 路径')
    p_install.add_argument('--java', default=None, help='安装器使用的 Java 路径（覆盖配置）')
    p_install.add_argument('--official-first', action='store_true',
                           help='优先官方源，失败再回退镜像')

    p_resolve = sub.add_parser('resolve', help='仅解析自动选择的加载器版本')
    p_resolve.add_argument('mc_version', help='Minecraft 版本，如 26.3')
    p_resolve.add_argument('loader', choices=LOADER_TYPES, help='加载器类型')

    p_java = sub.add_parser('java', help='解析某版本应使用的 Java 路径')
    p_java.add_argument('version_id', help='versions/ 下的版本目录名')
    p_java.add_argument('-d', '--dir', default='.minecraft', help='.minecraft 目录')
    p_java.add_argument('--config', default=None, help='java_config.json 路径')

    return parser


def main(argv=None):
    global _QUIET
    parser = build_parser()
    args = parser.parse_args(argv)
    _QUIET = getattr(args, 'quiet', False)

    try:
        if args.command == 'install':
            final_id = install_loader(
                args.mc_version,
                args.loader_version,
                args.loader,
                args.dir,
                vanilla_dir=args.vanilla_dir,
                mirror_first=not args.official_first,
                config_path=args.config,
                java_path=args.java,
            )
            print('安装完成，最终版本 id:', final_id)
            return 0

        if args.command == 'resolve':
            ver = resolve_loader_version(args.mc_version, args.loader)
            print(ver)
            return 0

        if args.command == 'java':
            mc_dir = os.path.abspath(args.dir)
            major, root_id = get_required_java_major(args.version_id, mc_dir)
            if major is not None:
                java = get_java_path(major, mc_dir, args.config)
            else:
                java = get_java_for_mc(root_id, mc_dir, args.config)
            print(java or '')
            return 0

    except Exception as e:
        print('错误: %s' % e, file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
