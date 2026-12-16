# -*- coding: utf-8 -*-
"""知枢工作台 2.0 商业授权码生成工具（供 Boss 向付费客户签发离线授权码）。

用法示例：
  python scripts/gen-license.py --tier pro_personal --holder "张三" --expires 2027-12-31
  python scripts/gen-license.py --tier studio_team --holder "某研究工作室" --max-devices 5
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import licensing


def main():
    ap = argparse.ArgumentParser(description="签发知枢工作台 2.0 商业授权码")
    ap.add_argument("--tier", choices=["pro_personal", "studio_team"], default="pro_personal")
    ap.add_argument("--holder", required=True, help="客户名称或邮箱标识")
    ap.add_argument("--expires", default="", help="到期日 YYYY-MM-DD（留空代表永久买断）")
    ap.add_argument("--max-devices", type=int, default=None, help="允许设备数（默认 Pro=3, Studio=5）")
    args = ap.parse_args()

    key = licensing.generate_license_key(
        args.tier,
        args.holder,
        expires=args.expires,
        max_devices=args.max_devices,
    )
    verified = licensing.verify_license_key(key)
    print("LICENSE_KEY=" + key)
    print(json.dumps(verified, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
