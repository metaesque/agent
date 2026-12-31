import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

# ==============================================================================
# MANDATE: CONTROLLED POPUP BROWSER ONLY
# This script utilizes Playwright to render MetaClaw framework documentation.
# It allows us to synchronize the terminal setup sequence with HTML guides,
# ensuring we have real control over the synchronization between the terminal
# and the HTML pages being shown.
#
# CRITICAL: Do NOT use this script for opening the OpenClaw Agent Dashboard
# (e.g., 'make gui' or 'make gui-setup'). The agent dashboard must ALWAYS open
# in the user's native, personal web browser via the OS-native command.
# ==============================================================================

# Suppress Node deprecation warnings from the underlying Playwright installation
os.environ["NODE_NO_WARNINGS"] = "1"

from playwright.sync_api import sync_playwright

PORT = 18790
USER_DATA_DIR = os.path.join(tempfile.gettempdir(), "metaclaw_browser_data")


def is_browser_running() -> bool:
    """Return True when the local Playwright CDP debugging port responds."""
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1)
        return True
    except Exception:
        return False


def kill_browser_on_port(port: int) -> None:
    """Forcefully kill any zombie listener holding the CDP debugging port."""
    try:
        if sys.platform == "win32":
            result = subprocess.run(
                ["netstat", "-ano"], capture_output=True, text=True, check=False
            )
            port_tag = f":{int(port)}"
            for line in result.stdout.splitlines():
                if "LISTENING" in line and port_tag in line:
                    parts = line.strip().split()
                    if parts and parts[-1].isdigit():
                        subprocess.run(
                            ["taskkill", "/F", "/PID", parts[-1]],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
        else:
            result = subprocess.run(
                ["lsof", "-t", "-i", f"TCP:{int(port)}", "-sTCP:LISTEN"],
                capture_output=True,
                text=True,
                check=False,
            )
            for pid_str in result.stdout.splitlines():
                clean = pid_str.strip()
                if clean.isdigit():
                    os.kill(int(clean), signal.SIGKILL)
    except Exception as exc:
        print(f"[Browser] Error during forceful cleanup: {exc}")


def get_system_chrome():
    """Locate an installed Chrome/Chromium/Edge/Brave binary if available."""
    if sys.platform == "win32":
        paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        ]
    elif sys.platform == "darwin":
        paths = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    else:
        paths = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium-browser",
            "/usr/bin/chromium",
            "/usr/bin/brave-browser",
            "/usr/bin/microsoft-edge-stable",
        ]
    for cand in paths:
        if os.path.exists(cand):
            return cand
    return None


def main() -> None:
    """Open or close the controlled documentation popup browser over CDP."""
    close_flag = "--close" in sys.argv
    urls = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    url = urls[0] if urls else None

    with sync_playwright() as p:
        if close_flag:
            if is_browser_running():
                try:
                    browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
                    context = browser.contexts[0]
                    page = context.pages[0] if context.pages else context.new_page()
                    client = context.new_cdp_session(page)
                    client.send("Browser.close")
                    print("[Browser] Teardown complete via CDP.")
                except Exception as exc:
                    print(f"[Browser] Error closing background instance via CDP: {exc}")

            kill_browser_on_port(PORT)
            return

        if not url:
            return

        if not is_browser_running():
            kill_browser_on_port(PORT)
            executable = get_system_chrome() or p.chromium.executable_path
            args = [
                executable,
                f"--remote-debugging-port={PORT}",
                f"--user-data-dir={USER_DATA_DIR}",
                "--no-first-run",
                "--no-default-browser-check",
                "--window-position=328,0",
                "--window-size=800,1000",
                url,
            ]

            if sys.platform == "win32":
                subprocess.Popen(
                    args,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.Popen(
                    args,
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            for _ in range(20):
                if is_browser_running():
                    break
                time.sleep(0.5)
            return

        try:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
            context = browser.contexts[0]
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(url)

            if "#" in url:
                fragment = url.split("#", 1)[1]
                page.evaluate(f"document.getElementById('{fragment}')?.scrollIntoView()")
        except Exception as exc:
            print(f"[Browser] Error interacting with daemon: {exc}")


if __name__ == "__main__":
    main()
