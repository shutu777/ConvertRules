#!/usr/bin/env python3
"""
从 MetaCubeX/meta-rules-dat 下载 .list 规则文件，
转换为 QuantumultX 和 Loon 可用的规则集格式。
"""

import os
import sys
import urllib.request
import urllib.error

# MetaCubeX CDN 基础 URL
BASE_DOMAIN = "https://cdn.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@meta/geo/geosite"
BASE_IP = "https://cdn.jsdelivr.net/gh/MetaCubeX/meta-rules-dat@meta/geo/geoip"

# 域名规则映射: mihomo rule-provider name -> MetaCubeX geosite name
DOMAIN_RULES = {
    "private": "private",
    "cn_domain": "cn",
    "apple_domain": "apple-cn",
    "github_domain": "github",
    "youtube_domain": "youtube",
    "google_domain": "google",
    "telegram_domain": "telegram",
    "netflix_domain": "netflix",
    "ai_domain": "category-ai-chat-!cn",
    "microsoft_domain": "microsoft",
    "tiktok_domain": "tiktok",
    "paypal_domain": "paypal",
    "speedtest_domain": "ookla-speedtest",
    "games_domain": "category-games",
    "accelerator_cn_domain": "category-game-accelerator-cn",
    "porn_domain": "category-porn",
    "docker_domain": "docker",
    "not_cn_domain": "geolocation-!cn",
    "pt_cn_domain": "category-pt",
    "binance_domain": "binance",
}

# IP 规则映射: mihomo rule-provider name -> MetaCubeX geoip name
IP_RULES = {
    "private_ip": "private",
    "cn_ip": "cn",
    "google_ip": "google",
    "netflix_ip": "netflix",
    "telegram_ip": "telegram",
}

# YAML 格式规则映射: mihomo rule-provider name -> 自定义 URL
YAML_RULES = {
    "seedbox_domain": "https://nini618.oss-cn-hangzhou.aliyuncs.com/Clash/SeedBox.yaml",
    "manual_direct_domain": "https://nini618.oss-cn-hangzhou.aliyuncs.com/Clash/ManualDirect.yaml",
    "manual_proxies_domain": "https://nini618.oss-cn-hangzhou.aliyuncs.com/Clash/ManualProxies.yaml",
    "personal_domain": "https://sub.613625.xyz/share/file/personal?token=K150MHwC_9AxQ4iy-Dvo0",
}


def download(url, retries=3):
    """下载文件内容，支持重试"""
    import ssl
    ctx = ssl.create_default_context()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                return resp.read().decode("utf-8")
        except Exception as e:
            print(f"  [WARN] 第{attempt}次下载失败: {e}")
            if attempt == retries:
                print(f"  [ERROR] 最终下载失败: {url}")
                return None
            import time
            time.sleep(2)


# 需要额外生成 Surge DOMAIN-SET 的大体积纯域名规则
SURGE_DOMAINSET_RULES = {
    "cn_domain",
    "not_cn_domain",
    "porn_domain",
}


def convert_domainset_line(line):
    """
    转换单行域名为 Surge DOMAIN-SET 格式:
    +.domain.com -> .domain.com
    domain.com   -> domain.com
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("+."):
        return f".{line[2:]}"
    return line


def convert_domain_line(line):
    """
    转换单行域名规则:
    +.domain.com -> DOMAIN-SUFFIX,domain.com
    domain.com   -> DOMAIN,domain.com
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if line.startswith("+."):
        return f"DOMAIN-SUFFIX,{line[2:]}"
    else:
        return f"DOMAIN,{line}"


def convert_ip_line(line):
    """
    转换单行 IP 规则:
    x.x.x.x/xx  -> IP-CIDR,x.x.x.x/xx,no-resolve
    xxxx::/xx    -> IP-CIDR6,xxxx::/xx,no-resolve
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if ":" in line:
        return f"IP-CIDR6,{line},no-resolve"
    else:
        return f"IP-CIDR,{line},no-resolve"


def convert_yaml_rules(content):
    """
    转换 YAML 格式规则:
    解析 Clash YAML 格式的 domain 和 ip 规则，转换为 QuantumultX 格式
    """
    import re
    lines = []

    # 提取 Clash payload 格式的规则
    # 匹配: - RULE-TYPE,value[,no-resolve] #comment
    rule_pattern = re.compile(r"^\s*-\s+(DOMAIN-SUFFIX|DOMAIN|DOMAIN-KEYWORD|IP-CIDR|IP-CIDR6),([^,#\s]+)(?:,([^,#\s]+))?(?:\s*#\s*(.*))?$")

    for line in content.splitlines():
        # 尝试匹配 Clash 规则
        rule_match = rule_pattern.match(line)
        if rule_match:
            rule_type = rule_match.group(1)
            value = rule_match.group(2)
            no_resolve = rule_match.group(3)

            # 转换为 QuantumultX 格式
            if rule_type in ["DOMAIN-SUFFIX", "DOMAIN", "DOMAIN-KEYWORD"]:
                # 域名规则直接转换
                if rule_type == "DOMAIN-SUFFIX":
                    # 移除开头的 +. 或 .
                    if value.startswith("+."):
                        value = value[2:]
                    elif value.startswith("."):
                        value = value[1:]
                qx_type = rule_type
                lines.append(f"{qx_type},{value}")
            elif rule_type in ["IP-CIDR", "IP-CIDR6"]:
                # IP 规则
                resolve = ",no-resolve" if no_resolve == "no-resolve" or "no-resolve" in line else ""
                lines.append(f"{rule_type},{value}{resolve}")

    return lines


def process_rules(output_dir):
    """处理所有规则"""
    os.makedirs(output_dir, exist_ok=True)

    # 处理域名规则
    print("=== 处理域名规则 ===")
    domainset_dir = os.path.join(output_dir, "domainset")
    os.makedirs(domainset_dir, exist_ok=True)
    for name, geosite in DOMAIN_RULES.items():
        url = f"{BASE_DOMAIN}/{geosite}.list"
        print(f"  下载: {name} <- {geosite}.list")
        content = download(url)
        if content is None:
            continue

        lines = []
        ds_lines = []
        for raw_line in content.splitlines():
            converted = convert_domain_line(raw_line)
            if converted:
                lines.append(converted)
            if name in SURGE_DOMAINSET_RULES:
                ds_converted = convert_domainset_line(raw_line)
                if ds_converted:
                    ds_lines.append(ds_converted)

        out_path = os.path.join(output_dir, f"{name}.list")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"  写入: {out_path} ({len(lines)} 条规则)")

        if name in SURGE_DOMAINSET_RULES:
            ds_path = os.path.join(domainset_dir, f"{name}.list")
            with open(ds_path, "w", encoding="utf-8") as f:
                f.write("\n".join(ds_lines) + "\n")
            print(f"  写入 DOMAIN-SET: {ds_path} ({len(ds_lines)} 条规则)")

    # 处理 IP 规则
    print("\n=== 处理 IP 规则 ===")
    for name, geoip in IP_RULES.items():
        url = f"{BASE_IP}/{geoip}.list"
        print(f"  下载: {name} <- {geoip}.list")
        content = download(url)
        if content is None:
            continue

        lines = []
        for raw_line in content.splitlines():
            converted = convert_ip_line(raw_line)
            if converted:
                lines.append(converted)

        out_path = os.path.join(output_dir, f"{name}.list")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"  写入: {out_path} ({len(lines)} 条规则)")

    # 处理 YAML 格式规则
    print("\n=== 处理 YAML 格式规则 ===")
    for name, url in YAML_RULES.items():
        print(f"  下载: {name} <- {url}")
        content = download(url)
        if content is None:
            continue

        lines = convert_yaml_rules(content)

        out_path = os.path.join(output_dir, f"{name}.list")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"  写入: {out_path} ({len(lines)} 条规则)")


if __name__ == "__main__":
    output_dir = sys.argv[1] if len(sys.argv) > 1 else "rules"
    process_rules(output_dir)
    print("\n✅ 规则转换完成!")
