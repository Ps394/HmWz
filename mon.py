import subprocess

import psutil


def get_service_pid(service_name: str = "hmwz.service") -> int:
    """Return the MainPID of a HmWz systemd service."""
    for candidate in (service_name, "discordbot.service"):
        try:
            output = subprocess.check_output(
                ["systemctl", "show", "-p", "MainPID", "--value", candidate],
                text=True,
            ).strip()
            pid = int(output)
            if pid > 0:
                return pid
        except (subprocess.CalledProcessError, ValueError):
            continue
    raise RuntimeError(f"No valid PID found for {service_name}")


def main() -> None:
    pid = get_service_pid()
    hmwz = psutil.Process(pid)
    memory = psutil.virtual_memory()

    print(f"HmWz service PID: {pid}")
    print(f"Total memory: {memory.total / (1024 ** 3):.2f} GB")
    print(f"Available memory: {memory.available / (1024 ** 3):.2f} GB")
    print(f"Used memory: {memory.used / (1024 ** 3):.2f} GB")
    print(f"Memory usage: {memory.percent}%")

    cpu = psutil.cpu_percent(interval=1)
    print(f"CPU usage: {cpu}%")

    print(f"HmWz memory usage: {hmwz.memory_info().rss / (1024 ** 2):.2f} MB")


if __name__ == "__main__":
    main()