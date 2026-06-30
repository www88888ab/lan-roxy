from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src = ROOT.parent / "lan-proxy" / "lanproxy" / "core"
dst = ROOT / "lanproxy" / "internal"

if not src.is_dir():
    raise SystemExit(f"未找到 Linux 核心目录: {src}")

files = [
    "vmess_parser.py",
    "vless_parser.py",
    "trojan_parser.py",
    "ss_parser.py",
    "node_parser.py",
    "node_record.py",
    "icon_resolver.py",
    "importer.py",
    "singbox_config_builder.py",
]
for name in files:
    text = (src / name).read_text(encoding="utf-8")
    text = text.replace("lanproxy.core", "lanproxy.internal")
    if name == "singbox_config_builder.py":
        text = text.replace(
            "from lanproxy.internal.paths import PROXY_OUTBOUND_TAG, TUN_INTERFACE\n", ""
        )
        insert = '\nPROXY_OUTBOUND_TAG = "proxy"\nTUN_INTERFACE = "LanProxy"\n\n'
        marker = "from lanproxy.internal.node_parser import NodeInfo\n"
        if "PROXY_OUTBOUND_TAG =" not in text:
            text = text.replace(marker, marker + insert)
    elif name == "importer.py":
        text = text.replace(
            'USER_AGENT = "Clash/1.0 LanProxy/0.3.0"',
            "",
        )
        if "_APP_VERSION" not in text:
            text = text.replace(
                "SHARE_PREFIXES = ",
                'try:\n    from lanproxy import __version__ as _APP_VERSION\nexcept ImportError:\n    _APP_VERSION = "0.1.0"\n\nUSER_AGENT = f"Clash/1.0 LanProxy/{_APP_VERSION}"\n\nSHARE_PREFIXES = ',
            )
    (dst / name).write_text(text, encoding="utf-8")
print("copied", len(files), "files from", src)
