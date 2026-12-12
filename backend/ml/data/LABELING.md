# Labelling rules for real tickets

Put labelled CSVs in `backend/ml/data/external/` with columns `subject,description,category` (optional `ticket_id`). Categories: Network, VPN, Email, Software, Hardware, Access, Security, General IT.

Decide by the **thing that is broken or requested**, not by where the user is:
- VPN login or connection failures -> **VPN** (not Network, not Access)
- Outlook asking for a password, mailbox full, calendar, send/receive -> **Email**
- Teams / Zoom / Office / browser / app install or crash (including camera or mic inside the app) -> **Software**
- Printers, monitors, laptops, keyboards, docks, new equipment -> **Hardware**
- MFA, permissions, new-joiner access, leavers, locked accounts, password resets -> **Access**
- Phishing, malware, lost or stolen device, data leak, suspicious call or USB -> **Security** (when unsure between Security and anything else, choose Security)
- Wi-Fi, LAN, DNS, internet down, intranet unreachable -> **Network**
- Not an IT problem, or too vague to tell (for example "it is not working") -> **General IT**

Have two people label a sample of 100 and compare. Fix the rules where they disagree before labelling the rest.
