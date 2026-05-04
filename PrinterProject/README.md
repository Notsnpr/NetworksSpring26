# LPD Print Server for Raspberry Pi 5

A pure-Python RFC 1179 Line Printer Daemon that accepts print jobs from any standard `lpr` client (Linux, macOS, Windows) and forwards them to a USB printer at `/dev/usb/lp0`.

## Requirements

- Python 3.11+ (ships with Raspberry Pi OS Bookworm)
- USB printer attached and visible at `/dev/usb/lp0`
- No third-party packages — standard library only

## File layout

```
PrinterProject/
├── server.py        # Entry point, TCP server + print worker thread
├── lpd_handler.py   # RFC 1179 protocol state machine
├── printer.py       # Writes data to /dev/usb/lp0
├── job_queue.py     # Thread-safe job queue
└── logger.py        # Console + file logging
```

## Running the server

Port 515 requires elevated privileges. Pick one approach:

### Option A — run as root (simplest)
```bash
sudo python3 server.py
```

### Option B — authbind (no root shell)
```bash
sudo apt install authbind
sudo touch /etc/authbind/byport/515
sudo chmod 500 /etc/authbind/byport/515
sudo chown pi /etc/authbind/byport/515   # replace 'pi' with your username
authbind --deep python3 server.py
```

### Option C — capability bit (persistent, no sudo at runtime)
```bash
sudo setcap cap_net_bind_service=+ep $(readlink -f $(which python3))
python3 server.py
```

### Printer device permissions
Your user must be able to write to `/dev/usb/lp0`. The `lp` group usually owns it:
```bash
sudo usermod -aG lp $USER   # log out and back in after
```

## Systemd service (auto-start on boot)

Create `/etc/systemd/system/lpd-server.service`:

```ini
[Unit]
Description=Python LPD Print Server
After=network.target

[Service]
ExecStart=/usr/bin/python3 /home/pi/PrinterProject/server.py
WorkingDirectory=/home/pi/PrinterProject
Restart=on-failure
User=root

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now lpd-server
sudo journalctl -u lpd-server -f   # follow logs
```

---

## Sending a test job

Replace `PI_IP` with your Raspberry Pi's IP address or hostname.

### Linux

```bash
# Single file
lpr -H PI_IP:515 -P raw document.txt

# From stdin
echo "Hello printer" | lpr -H PI_IP:515 -P raw

# Check the server log
tail -f /path/to/PrinterProject/lpd_server.log
```

### macOS

macOS ships with the BSD `lpr` command:

```bash
lpr -H PI_IP:515 -P raw document.pdf
```

To add the printer via System Settings → Printers & Scanners → "+" → "IP":
- Protocol: **Line Printer Daemon – LPD**
- Address: `PI_IP`
- Queue: `raw`

### Windows

Windows 10/11 includes a built-in LPR client (disabled by default).

**Enable it:**
1. Settings → Apps → Optional Features → "Add a feature"
2. Install **"LPR Port Monitor"** (or search "Print Services")

**Add the printer via GUI:**
1. Settings → Bluetooth & devices → Printers & scanners → "Add device" → "Add manually"
2. "Add a printer using a TCP/IP address or hostname"
3. Device type: **TCP/IP Device**
4. Hostname: `PI_IP`, Port name: `LPD_raw`
5. Uncheck "Query the printer"
6. Generic/Text Only driver

**Or use the command line (PowerShell, run as Admin):**
```powershell
# Enable LPR if not already
Enable-WindowsOptionalFeature -Online -FeatureName "Printing-Foundation-LPDPrintService"

# Send a file
lpr -S PI_IP -P raw C:\path\to\document.txt
```

---

## Protocol summary (RFC 1179)

```
Client → Server: 0x02 <queue_name> \n        # Receive Job
Server → Client: 0x00                         # ACK

Client → Server: 0x02 <count> SP <cfname> \n # Control file header
Server → Client: 0x00
Client → Server: <count bytes>               # Control data
Client → Server: 0x00                         # Trailing null
Server → Client: 0x00

Client → Server: 0x03 <count> SP <dfname> \n # Data file header
Server → Client: 0x00
Client → Server: <count bytes>               # Print data
Client → Server: 0x00
Server → Client: 0x00

Client closes connection
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Permission denied` on port 515 | Not root / no capability | Use authbind or `setcap` (see above) |
| `Device /dev/usb/lp0 not found` | Printer not plugged in | Check `ls /dev/usb/` and USB cable |
| `Permission denied` on `/dev/usb/lp0` | Not in `lp` group | `sudo usermod -aG lp $USER` |
| Job received but nothing printed | Wrong driver/format | Try sending raw text; check printer is online |
| `Connection refused` on client | Wrong IP or server not running | `sudo systemctl status lpd-server` |

Logs are written to both stdout and `lpd_server.log` in the working directory.
