"""Terminal branding; kept silent outside Kali interactive terminals."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_kali() -> bool:
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False
    return "kali" in text and ("id=kali" in text or "kali" in text)


def show_banner(stream=None, *, force: bool = False) -> bool:
    stream = stream or sys.stdout
    if not force and (not stream.isatty() or not is_kali()):
        return False
    color = "NO_COLOR" not in os.environ and getattr(stream, "isatty", lambda: False)()
    cyan, green, purple, reset = ("\033[96m", "\033[92m", "\033[95m", "\033[0m") if color else ("", "", "", "")
    lines = [
        f"{cyan}██╗    ██╗██╗███████╗██╗███████╗ ██████╗ ██████╗ ███████╗{reset}",
        f"{cyan}██║    ██║██║██╔════╝██║██╔════╝██╔═══██╗██╔══██╗██╔════╝{reset}",
        f"{green}██║ █╗ ██║██║█████╗  ██║███████╗██║   ██║██████╔╝█████╗  {reset}",
        f"{green}██║███╗██║██║██╔══╝  ██║╚════██║██║   ██║██╔═══╝ ██╔══╝  {reset}",
        f"{purple}╚███╔███╔╝██║██║     ██║███████║╚██████╔╝██║     ███████╗{reset}",
        f"{purple} ╚══╝╚══╝ ╚═╝╚═╝     ╚═╝╚══════╝ ╚═════╝ ╚═╝     ╚══════╝{reset}",
        f"{cyan}Tool Name: WiFiScope X{reset}  {green}Mode: Authorized Network Monitoring{reset}",
        "Developer: Dinesh Pathro  |  Version: 3.0.0",
        "Edition: Advanced Network Intelligence OS",
        "Platform: Kali Linux  |  License: MIT",
        "GitHub:    https://github.com/mrdineshpathro",
        "Instagram: https://www.instagram.com/mr_dineshpatro",
        "Support:   https://buymeacoffee.com/mrdineshpatro",
        "",
    ]
    print("\n".join(lines), file=stream)
    return True
