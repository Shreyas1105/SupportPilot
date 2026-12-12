"""Domain vocabulary: product names, components and terms that strongly signal a category. Used to teach the model words
that a ticket may contain even when the surrounding sentence is new (for example "FortiClient stuck at 98%")."""
import random

TERMS = {
    "Network": ["Wi-Fi", "wifi", "wireless network", "SSID", "access point", "router", "switch", "Ethernet", "LAN cable", "DNS", "DHCP", "IP address", "gateway", "proxy", "bandwidth", "latency", "packet loss",
                "network drive", "mapped drive", "file share", "firewall block", "guest network", "internet connection", "network adapter", "wall socket", "VLAN", "ping", "broadband"],
    "VPN": ["VPN", "VPN client", "GlobalProtect", "AnyConnect", "Cisco AnyConnect", "FortiClient", "Pulse Secure", "OpenVPN", "WireGuard", "Palo Alto VPN", "remote access tunnel", "VPN gateway", "VPN profile",
            "VPN certificate", "split tunnel", "always-on VPN", "Zscaler", "Citrix Gateway", "remote desktop gateway"],
    "Email": ["Outlook", "Outlook client", "mailbox", "shared mailbox", "inbox", "outbox", "email", "webmail", "OWA", "calendar", "meeting invite", "distribution list", "email signature", "junk folder", "spam filter",
              "Exchange", "email attachment", "out of office", "mail profile", "PST file", "email sync"],
    "Software": ["Excel", "Word", "PowerPoint", "Microsoft Teams", "Zoom", "Slack", "Chrome", "Edge", "Firefox", "Adobe Acrobat", "Photoshop", "Visual Studio", "VS Code", "Python", "SAP", "Salesforce", "CRM",
                 "ERP", "Windows update", "installer", "software licence", "Office 365", "OneDrive sync", "SharePoint app", "Jira", "Tableau", "browser extension", "desktop application", "macro"],
    "Hardware": ["laptop", "desktop PC", "printer", "scanner", "monitor", "keyboard", "mouse", "docking station", "headset", "webcam", "speakers", "microphone", "charger", "battery", "power adapter", "toner",
                 "USB port", "external drive", "projector", "touchscreen", "laptop screen", "fan", "hard disk", "RAM upgrade", "trackpad", "HDMI cable", "Bluetooth device"],
    "Access": ["password", "account", "login", "user ID", "username", "MFA", "multi-factor authentication", "authenticator app", "verification code", "SSO", "single sign-on", "permissions", "access rights",
               "shared folder access", "Active Directory", "group membership", "admin rights", "access request", "new joiner account", "leaver account", "security group", "role-based access", "SharePoint permissions"],
    "Security": ["phishing email", "ransomware", "malware", "virus", "trojan", "spyware", "antivirus alert", "data breach", "data leak", "stolen laptop", "lost phone", "suspicious email", "suspicious link",
                 "fake invoice", "scam call", "compromised account", "unauthorised access", "suspicious login", "encrypted files", "USB found", "credential theft", "spoofed sender", "CEO fraud email"],
    "General IT": ["cafeteria", "parking", "payslip", "leave request", "annual leave", "holiday calendar", "meeting room booking", "stationery", "desk move", "travel policy", "expense claim", "ID card", "office temperature",
                   "training course", "lunch", "team outing", "visitor registration", "office move", "canteen menu", "air conditioning", "salary query"],
}
SYMPTOMS = {
    "IT": ["not working", "is not working", "has a problem", "is broken", "keeps failing", "issue", "error", "problem", "stopped working", "is slow", "needs help", "not responding", "failing since today",
           "acting strange", "won't work", "help needed", "request", "not available", "throwing an error", "since this morning"],
    "General IT": ["question", "request", "enquiry", "information needed", "how do I", "who handles this", "please advise", "needs to be arranged", "details needed"],
}
TEMPLATES = ["{t} {s}", "Problem with {t}", "{t}: {s}", "Need help with {t}", "{t} {s}, please help", "Issue with my {t}", "{t} - {s}", "Hi, {t} {s}.", "Urgent: {t} {s}", "Question about {t}"]


def rows(per_term: int = 6, seed: int = 11):
    rng = random.Random(seed)
    out = []
    for cat, terms in TERMS.items():
        syms = SYMPTOMS["General IT"] if cat == "General IT" else SYMPTOMS["IT"]
        for t in terms:
            for _ in range(per_term):
                text = rng.choice(TEMPLATES).format(t=t, s=rng.choice(syms))
                out.append((text, cat))
    return out
