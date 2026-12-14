import hashlib
import io
import queue
import shlex
import sys
import tarfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from zipfile import ZipFile

import paramiko

ROOT = Path(__file__).resolve().parent


def payload():
    buf = io.BytesIO()
    with ZipFile(ROOT / "payload.zip") as source, tarfile.open(fileobj=buf, mode="w") as archive:
        for name in source.namelist():
            data = source.read(name)
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    return buf.getvalue()


class TrustHost(paramiko.MissingHostKeyPolicy):
    def missing_host_key(self, client, hostname, key):
        digest = hashlib.sha256(key.asbytes()).hexdigest()
        if not ask("host", f"Verify this NBT host key before continuing:\n\n{hostname}\nSHA-256: {digest}"):
            raise paramiko.SSHException("Host key not accepted.")
        client.get_host_keys().add(hostname, key.get_name(), key)


def remote(client, action):
    script = (ROOT / "remote.sh").read_text(encoding="ascii")
    with client.get_transport().open_session(timeout=15) as channel:
        channel.settimeout(45)
        channel.set_combine_stderr(True)
        channel.exec_command(f"sh -c {shlex.quote(script)} nbt-xdrive {action}")
        if action in ("check", "install", "install-confirmed"):
            channel.sendall(payload())
        elif action == "reboot":
            channel.sendall((ROOT / "reboot" / "nbt_reset").read_bytes())
        channel.shutdown_write()
        with channel.makefile("rb") as stream:
            text = stream.read().decode("utf-8", "replace")
        return channel.recv_exit_status(), text


def ask(kind, text):
    event, answer = threading.Event(), []
    events.put((kind, text, event, answer))
    event.wait()
    return answer[0]


def work(action, host, password):
    try:
        with paramiko.SSHClient() as client:
            client.set_missing_host_key_policy(TrustHost())
            client.connect(host, username="root", password=password, look_for_keys=False,
                           allow_agent=False, timeout=10, banner_timeout=15, auth_timeout=15)
            code, text = remote(client, action)
            if action == "install" and code == 3:
                events.put(("log", text))
                if not ask("confirm", "Untested ECU combination. Type I CONFIRM to install, or cancel."):
                    events.put(("log", "Installation cancelled."))
                    return
                code, text = remote(client, "install-confirmed")
            events.put(("log", text or f"NBT returned exit code {code}."))
            if action == "logs" and code == 0:
                events.put(("save", text))
    except Exception as error:
        events.put(("log", f"{type(error).__name__}: {error}"))
    finally:
        events.put(("done",))


def log(text):
    output.configure(state="normal")
    output.insert("end", text.rstrip() + "\n")
    output.see("end")
    output.configure(state="disabled")


def start(action):
    if action == "reboot" and not messagebox.askyesno(
            "Reboot head unit", "Restart iDrive now? The SSH connection will close.", parent=window):
        return
    if action == "uninstall":
        value = simpledialog.askstring("Uninstall", "Restore xDrive ON first. Type UNINSTALL to continue.", parent=window)
        if value != "UNINSTALL":
            return
    address = host.get().strip()
    if not address:
        messagebox.showerror("NBT address", "Enter the NBT address.", parent=window)
        return
    for button in buttons:
        button.configure(state="disabled")
    log(f"Connecting to {address}…")
    threading.Thread(target=work, args=(action, address, password.get()), daemon=True).start()


def poll():
    try:
        while True:
            kind, *args = events.get_nowait()
            if kind == "log":
                log(args[0])
            elif kind == "save":
                path = filedialog.asksaveasfilename(parent=window, initialfile="NBTxDrive.log", defaultextension=".log")
                if path:
                    try:
                        Path(path).write_text(args[0], encoding="utf-8")
                        log(f"Saved: {path}")
                    except OSError as error:
                        log(f"Cannot save log: {error}")
            elif kind in ("host", "confirm"):
                text, event, answer = args
                if kind == "host":
                    answer.append(messagebox.askyesno("Verify SSH host", text, parent=window))
                else:
                    answer.append(simpledialog.askstring("Untested configuration", text, parent=window) == "I CONFIRM")
                event.set()
            elif kind == "done":
                for button in buttons:
                    button.configure(state="normal")
    except queue.Empty:
        pass
    window.after(60, poll)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        with tarfile.open(fileobj=io.BytesIO(payload())) as archive:
            assert len(archive.getnames()) == 7
        assert (ROOT / "reboot" / "nbt_reset").read_bytes().startswith(b"\x7fELF")
        assert "install-confirmed" in (ROOT / "remote.sh").read_text(encoding="ascii")
        sys.exit(0)

    events = queue.Queue()
    window = tk.Tk()
    window.title("NBTxDrive Installer")
    window.geometry("630x445")
    window.minsize(540, 380)
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="NBTxDrive", font=("Segoe UI", 22, "bold")).pack(anchor="w")
    ttk.Label(frame, text="BMW NBT · Windows installer").pack(anchor="w")
    fields = ttk.Frame(frame, padding=(0, 15))
    fields.pack(fill="x")
    fields.columnconfigure(1, weight=1)
    ttk.Label(fields, text="NBT address").grid(row=0, column=0, sticky="w")
    ttk.Label(fields, text="Root password").grid(row=1, column=0, sticky="w", pady=6)
    host = ttk.Entry(fields)
    host.insert(0, "169.254.199.99")
    password = ttk.Entry(fields, show="•")
    host.grid(row=0, column=1, sticky="ew", padx=(12, 0))
    password.grid(row=1, column=1, sticky="ew", padx=(12, 0))
    actions = ttk.Frame(frame)
    actions.pack(fill="x")
    buttons = []
    for action, label in (("check", "Check compatibility"), ("install", "Install"),
                          ("uninstall", "Uninstall"), ("logs", "Save logs"), ("reboot", "Reboot HU")):
        button = ttk.Button(actions, text=label, command=lambda action=action: start(action))
        button.pack(side="left", padx=(0, 6))
        buttons.append(button)
    journal = ttk.Frame(frame)
    journal.pack(fill="both", expand=True, pady=(14, 0))
    scrollbar = ttk.Scrollbar(journal, orient="vertical")
    output = tk.Text(journal, height=10, wrap="word", state="disabled",
                     font=("Consolas", 10), yscrollcommand=scrollbar.set)
    scrollbar.configure(command=output.yview)
    scrollbar.pack(side="right", fill="y")
    output.pack(side="left", fill="both", expand=True)
    log("Ready. Connect your PC to the NBT with SSH enabled.")
    window.after(60, poll)
    window.mainloop()
