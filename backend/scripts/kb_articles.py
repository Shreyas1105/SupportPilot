"""Knowledge-base articles added in Milestone 3. Each is (title, source, [steps]).

These are GENERIC, widely applicable IT procedures written for this project. Replace or extend them with your
organisation's real runbooks, then run `python -m scripts.build_kb` and `python -m scripts.build_index`.
"""
ARTICLES: dict[str, list[tuple[str, str, list[str]]]] = {
    "Network": [
        ("Slow Wi-Fi or Weak Signal", "wifi_faq", [
            "Move closer to the access point and check the signal bars on the Wi-Fi icon.",
            "Switch between the 2.4 GHz and 5 GHz networks if both are available; 5 GHz is faster at short range.",
            "Turn Wi-Fi off and on, then reconnect to the corporate network.",
            "Run a speed test and note the result in the ticket if it stays slow.",
            "Contact IT support if other people on the same floor have the same problem."]),
        ("Wi-Fi Keeps Disconnecting", "wifi_faq", [
            "Forget the corporate Wi-Fi network and reconnect with your credentials.",
            "Update the wireless network adapter driver through Windows Update or the manufacturer's tool.",
            "Disable power saving for the wireless adapter in Device Manager so it is not switched off to save battery.",
            "Restart the laptop and test again in a different room.",
            "Contact IT support with the times of the drops so they can check the access point logs."]),
        ("Cannot Reach Internal Websites or DNS Errors", "network_faq", [
            "Check whether public websites open; if they do, the problem is limited to internal names.",
            "Flush the DNS cache by running ipconfig /flushdns in a command prompt.",
            "Restart the network adapter or reconnect to the network.",
            "If you are working remotely, confirm the VPN is connected before opening internal sites.",
            "Contact IT support with the exact website address and the error message shown."]),
        ("Cannot Access Shared Network Drive", "network_faq", [
            "Confirm you are connected to the office network or the VPN.",
            "Open File Explorer and reconnect the mapped drive using the path provided by IT.",
            "Sign out and back in so your permissions refresh.",
            "Check that the drive path was not changed or renamed.",
            "Contact IT support to confirm you are a member of the group that owns the share."]),
        ("IP Address Conflict Error", "network_faq", [
            "Disconnect from the network for a few seconds and reconnect.",
            "Run ipconfig /release and then ipconfig /renew to get a new address.",
            "Restart the computer if the warning continues.",
            "Contact IT support if the error returns, because another device may have a fixed address that clashes."]),
        ("Ethernet Port or LAN Cable Not Working", "network_faq", [
            "Check both ends of the cable are firmly plugged in and try a different cable.",
            "Look for link lights on the port; no light means no connection.",
            "Try another wall port or a docking station port.",
            "Disable and re-enable the Ethernet adapter in network settings.",
            "Contact IT support with the wall port label if the port is still dead."]),
        ("Guest Wi-Fi Access for Visitors", "wifi_faq", [
            "Connect the visitor's device to the guest network, not the corporate network.",
            "Open a browser to reach the guest sign-in page and enter the visitor code from reception.",
            "Ask IT support to issue a new code if it has expired.",
            "Remind visitors that the guest network does not reach internal systems."]),
        ("Video Calls Lagging or Choppy", "network_faq", [
            "Close other applications that use the network, such as large downloads or cloud sync.",
            "Switch from Wi-Fi to a wired connection if possible.",
            "Turn off your camera or reduce the video quality for the call.",
            "Run a network speed test and compare it with the usual result.",
            "Contact IT support with the time of the call if the problem is repeated."]),
        ("Websites Blocked by Proxy or Content Filter", "network_faq", [
            "Note the full website address and the block message shown on screen.",
            "Check the website is a legitimate business site and not a personal or risky one.",
            "Confirm your proxy settings are set to automatic in the network options.",
            "Submit a request to IT support with the business reason if the site should be allowed."]),
        ("Limited Connectivity or Yellow Warning on Network Icon", "network_faq", [
            "Disconnect and reconnect to the network.",
            "Run the Windows network troubleshooter from the network settings.",
            "Restart the router or ask a colleague if the whole area is affected.",
            "Reset the network adapter or restart the computer.",
            "Contact IT support if the warning stays after a restart."]),
    ],
    "VPN": [
        ("VPN Authentication Failed", "vpn_faq", [
            "Check that Caps Lock is off and re-enter your username and password.",
            "Confirm your account is not locked and your password has not expired.",
            "Approve the multi-factor authentication prompt on your phone when it appears.",
            "Try signing in to another company service to confirm your credentials work.",
            "Contact IT support if the VPN still rejects a correct password."]),
        ("VPN Connects but Cannot Reach Internal Resources", "vpn_faq", [
            "Disconnect from the VPN and connect again.",
            "Use the full internal address of the resource, not a short name.",
            "Flush the DNS cache with ipconfig /flushdns after connecting.",
            "Check whether other internal sites work, to see if the problem is one server.",
            "Contact IT support with the resource address if the tunnel is up but nothing opens."]),
        ("VPN Keeps Disconnecting", "vpn_faq", [
            "Check that your home internet connection is stable and move closer to the router.",
            "Use a wired connection if you can.",
            "Install the latest version of the VPN client.",
            "Disable battery saving options that switch off the network adapter.",
            "Contact IT support with the times of the drops so they can check the gateway logs."]),
        ("VPN Client Installation Failed", "vpn_faq", [
            "Download the VPN client from the company software portal, not from a search result.",
            "Close other applications and run the installer as administrator, or request administrator help.",
            "Restart the computer and run the installer again.",
            "Remove any older version of the VPN client first.",
            "Contact IT support with the installer error code."]),
        ("VPN Certificate Expired or Missing", "vpn_faq", [
            "Check the error message for the words certificate or expired.",
            "Restart the computer so the certificate can renew automatically while connected to the office network.",
            "Request a new device certificate through the IT service portal.",
            "Contact IT support if the VPN profile is missing after an update."]),
        ("VPN Stuck on Connecting", "vpn_faq", [
            "Close the VPN client completely and open it again.",
            "Check that you have internet access without the VPN.",
            "Try another network, such as a mobile hotspot, to rule out a home router block.",
            "Restart the computer and connect again.",
            "Contact IT support if it still stops at the connecting screen."]),
        ("VPN Works on Phone but Not on Laptop", "vpn_faq", [
            "Compare the server address and profile in the laptop client with the phone.",
            "Update the VPN client and the operating system on the laptop.",
            "Check that security software is not blocking the VPN adapter.",
            "Contact IT support to reset the VPN profile on the laptop."]),
        ("VPN Traffic Not Routing to the Intranet (Split Tunnel)", "vpn_faq", [
            "Disconnect and reconnect so the routes are refreshed.",
            "Check that the VPN profile is the full company profile and not a limited one.",
            "Run ipconfig /flushdns after connecting.",
            "Contact IT support to check the split-tunnel routes for your group."]),
    ],
    "Email": [
        ("Cannot Send Email or Messages Stuck in Outbox", "outlook_faq", [
            "Check you are online; Outlook shows Working Offline when the connection is lost.",
            "Open the Outbox, and delete or move the stuck message after saving its text.",
            "Check the attachment size; very large files can block sending.",
            "Restart Outlook and send again.",
            "Contact IT support with any error code shown at the bottom of Outlook."]),
        ("Not Receiving Emails", "outlook_faq", [
            "Check the Junk and Other folders for the missing messages.",
            "Make sure Outlook is not in Work Offline mode.",
            "Check that your mailbox is not full.",
            "Ask the sender to confirm your address is spelled correctly.",
            "Contact IT support with the sender address and the time the message was sent."]),
        ("Outlook Keeps Asking for Password", "outlook_faq", [
            "Close Outlook and sign out and back in to your Windows account.",
            "Open Credential Manager and remove saved Outlook or Office credentials, then restart Outlook.",
            "Check that your password was not changed recently on another device.",
            "Confirm multi-factor authentication is working on your phone.",
            "Contact IT support if the prompt returns after a restart."]),
        ("Calendar Invites Not Appearing or Not Updating", "outlook_faq", [
            "Check that you are viewing the correct calendar and date range.",
            "Press Send/Receive in Outlook to refresh the calendar.",
            "Check that the invite was not sent to the Junk folder.",
            "Ask the organiser to resend the meeting invite.",
            "Contact IT support if shared calendars are not syncing."]),
        ("Email Attachment Too Large or Blocked", "outlook_faq", [
            "Check the size limit shown in the error message.",
            "Share a link to the file in OneDrive or SharePoint instead of attaching it.",
            "Compress the file into a zip if it is a large collection of files.",
            "Ask IT support to allow the file type if it was blocked for security reasons."]),
        ("Outlook Crashes on Start or Profile Is Corrupted", "outlook_faq", [
            "Start Outlook in safe mode by holding Ctrl while opening it.",
            "Disable add-ins one at a time to find the one that causes the crash.",
            "Repair the Office installation from Settings, Apps.",
            "Create a new Outlook profile from Control Panel, Mail.",
            "Contact IT support if the new profile also fails."]),
        ("Setting Up an Out-of-Office Automatic Reply", "outlook_faq", [
            "In Outlook choose File, then Automatic Replies.",
            "Select Send automatic replies and set the start and end dates.",
            "Write one message for people inside the organisation and one for outside senders.",
            "Select OK and send yourself a test message from another address."]),
        ("Legitimate Email Going to Junk or Spam", "outlook_faq", [
            "Select the message in Junk, and choose Not Junk.",
            "Add the sender to your safe senders list.",
            "Ask the sender to check that their message does not look like an advert or contain suspicious links.",
            "Contact IT support if many messages from the same company are marked as spam."]),
        ("Cannot Send to a Distribution List", "outlook_faq", [
            "Check that the list name is correct and resolves to the full address.",
            "Check whether the list only accepts messages from certain senders.",
            "Look for an error message that says you do not have permission.",
            "Contact IT support to confirm your permissions on the list."]),
    ],
    "Software": [
        ("Excel Not Responding or Crashing", "office_faq", [
            "Wait a few minutes, because large workbooks with formulas can take time to recalculate.",
            "Close Excel and reopen it; use the document recovery pane to restore unsaved work.",
            "Open Excel in safe mode by holding Ctrl and check whether it works without add-ins.",
            "Repair the Office installation from Settings, Apps.",
            "Contact IT support if one specific file always crashes."]),
        ("Word Document Corrupted or Will Not Open", "office_faq", [
            "Use File, Open, select the document, and choose Open and Repair.",
            "Open the file from a different location, such as a local copy.",
            "Check OneDrive or SharePoint version history for an earlier version.",
            "Contact IT support if the file cannot be recovered."]),
        ("Microsoft Office Not Activated or Unlicensed Product", "office_faq", [
            "Sign out of Office and sign in again with your work account.",
            "Check that you are connected to the internet so the licence can be verified.",
            "Close all Office apps and open them again.",
            "Contact IT support to confirm a licence is assigned to your account."]),
        ("Browser Running Slowly or Crashing", "browser_faq", [
            "Close tabs you do not need and restart the browser.",
            "Clear the cache and cookies for the last four weeks.",
            "Disable browser extensions to check whether one is causing the problem.",
            "Update the browser to the latest version.",
            "Contact IT support if the problem happens in more than one browser."]),
        ("Cannot Install Software: Administrator Rights Required", "software_policy", [
            "Check the company software portal for an approved version you can install yourself.",
            "Submit a software request with the name, version and business reason.",
            "Wait for approval from your manager and IT before the install is scheduled.",
            "Do not download installers from untrusted websites."]),
        ("Camera or Microphone Not Detected in Teams or Zoom", "teams_faq", [
            "Check that the camera or microphone is selected in the meeting settings.",
            "Check the computer privacy settings allow apps to use the camera and microphone.",
            "Close other apps that may be using the camera.",
            "Unplug and reconnect the device, then restart the meeting app.",
            "Contact IT support if the device is missing from the list."]),
        ("Application Update Failed", "software_faq", [
            "Restart the computer and try the update again.",
            "Check that there is enough free disk space.",
            "Close the application fully before updating.",
            "Download the latest installer from the company software portal if the in-app update keeps failing.",
            "Contact IT support with the update error code."]),
        ("PDF Will Not Open or Adobe Acrobat Errors", "software_faq", [
            "Check that the file is not password protected or damaged by opening another PDF.",
            "Update or repair Adobe Acrobat from the Help menu.",
            "Try opening the PDF in the web browser.",
            "Contact IT support if Acrobat shows a licence or sign-in error."]),
        ("Business Application Login or Server Error", "app_faq", [
            "Check whether colleagues have the same problem to tell if the system is down.",
            "Clear the browser cache or restart the desktop client.",
            "Sign out and sign back in with your work account.",
            "Note the exact error message and the time it appeared.",
            "Contact IT support with the application name and the error text."]),
        ("Software Licence Request or Renewal", "software_policy", [
            "Check the software portal to see if a licence is already available.",
            "Submit a licence request with the software name, version and cost centre.",
            "Wait for manager approval; IT will assign the licence to your account.",
            "Sign out and back in to the application after the licence is assigned."]),
    ],
    "Hardware": [
        ("Printer Paper Jam or Poor Print Quality", "printer_guide", [
            "Open the printer panels and remove jammed paper gently in the direction of the paper path.",
            "Check that the paper is the correct size and not damp or curled.",
            "Run the printer cleaning cycle from the printer menu for streaks or faded print.",
            "Replace the toner or ink cartridge if the warning light is on.",
            "Contact IT support if the jam message stays after clearing."]),
        ("Cannot Print: Printer Not Found or Not Listed", "printer_guide", [
            "Check you are on the office network or the VPN.",
            "Add the printer through Settings, Printers and scanners, using the printer name on its label.",
            "Restart the print spooler service or restart the computer.",
            "Cancel stuck print jobs in the print queue.",
            "Contact IT support with the printer name and location."]),
        ("Keyboard or Mouse Not Responding", "peripheral_faq", [
            "Check that the cable or USB receiver is plugged in firmly, and try another USB port.",
            "Replace or recharge the batteries in wireless devices.",
            "Turn the device off and on, and pair it again if it uses Bluetooth.",
            "Try the device on another computer to tell whether it is faulty.",
            "Request a replacement through IT support if the device is broken."]),
        ("External Monitor Not Detected or Wrong Resolution", "hardware_faq", [
            "Check both ends of the video cable and try another cable or port.",
            "Press Windows key + P and choose Extend or Duplicate.",
            "Open display settings and select Detect.",
            "Update the graphics driver and restart the computer.",
            "Contact IT support if the monitor still has no signal."]),
        ("Laptop Overheating or Fan Very Loud", "hardware_faq", [
            "Place the laptop on a hard, flat surface so the air vents are not blocked.",
            "Close heavy applications and check Task Manager for programs using high CPU.",
            "Keep the vents free of dust; do not use the laptop on a bed or sofa.",
            "Contact IT support if the laptop shuts down from heat."]),
        ("Laptop Battery Draining Fast or Not Charging", "hardware_faq", [
            "Try another power outlet and check the charger cable for damage.",
            "Unplug the charger, wait a minute, and plug it in again.",
            "Check the battery health report and reduce screen brightness.",
            "Update the BIOS and power drivers if IT recommends it.",
            "Contact IT support to replace the battery or charger if it still fails."]),
        ("Docking Station Not Working", "hardware_faq", [
            "Disconnect the dock from the laptop and from power, wait 30 seconds, and reconnect.",
            "Check that the dock firmware and drivers are up to date.",
            "Try another cable and another dock port for the monitor or network.",
            "Contact IT support if peripherals work directly on the laptop but not on the dock."]),
        ("Webcam Not Working", "peripheral_faq", [
            "Check for a physical privacy shutter and open it.",
            "Check the camera privacy settings allow apps to use the camera.",
            "Close other apps that may be using the camera and restart the meeting app.",
            "Update or reinstall the camera driver in Device Manager.",
            "Contact IT support if the camera is not listed in Device Manager."]),
        ("Headset or Microphone Not Detected", "audio_faq", [
            "Check the headset is plugged in or paired and is not muted.",
            "Select the headset as the input and output device in sound settings.",
            "Check the microphone privacy setting allows apps to use it.",
            "Try a different USB port, or another headset.",
            "Contact IT support if the device is not shown in sound settings."]),
        ("Blue Screen or Computer Restarts Unexpectedly", "hardware_faq", [
            "Write down the stop code shown on the blue screen.",
            "Disconnect new USB devices and restart the computer.",
            "Install pending Windows updates and driver updates.",
            "Save your work often until the problem is fixed.",
            "Contact IT support with the stop code and the time it happened."]),
        ("Request New Equipment or Replacement Hardware", "hardware_policy", [
            "Submit an equipment request in the IT service portal with the item and the business reason.",
            "Include your manager's name, because approval is needed.",
            "State whether you need a replacement for a faulty item and return the old one.",
            "IT will confirm stock and a delivery or collection date."]),
        ("Computer Freezing or Very Slow to Start", "performance_guide", [
            "Restart the computer, because a long uptime can slow it down.",
            "Open Task Manager and close programs using the most memory or disk.",
            "Check that at least 15 percent of the disk is free.",
            "Install pending updates and run a security scan.",
            "Contact IT support if the computer is still slow after a restart."]),
    ],
    "Access": [
        ("Forgot Password: Self-Service Reset", "identity_faq", [
            "Open the company password reset page and select Forgot password.",
            "Verify your identity with the code sent to your registered phone or email.",
            "Choose a new password that meets the policy and has not been used before.",
            "Sign in with the new password on all your devices.",
            "Contact the help desk if you cannot receive the verification code."]),
        ("Password Expired", "identity_faq", [
            "Use the Change password option on the sign-in screen or the password portal.",
            "Enter the old password, then choose a new one that meets the policy.",
            "Update the saved password on your phone, mail app and VPN.",
            "Contact the help desk if the old password is not accepted."]),
        ("Setting Up Multi-Factor Authentication on a New Phone", "identity_faq", [
            "Install the authenticator app on the new phone.",
            "Sign in to the security info page from a trusted computer.",
            "Add a new authenticator method and scan the QR code.",
            "Remove the old phone from your list of methods.",
            "Contact the help desk if you cannot sign in to reach the page."]),
        ("Lost or Replaced Phone: Reset Multi-Factor Authentication", "identity_faq", [
            "Contact the help desk and verify your identity with your manager's confirmation.",
            "Ask for the multi-factor authentication method to be reset.",
            "Set up the authenticator app on the new phone at your next sign-in.",
            "Report the old phone as lost to security if it was stolen."]),
        ("Single Sign-On Loop or Redirect Error", "identity_faq", [
            "Clear the browser cache and cookies for the site, and try a private window.",
            "Sign out of all company accounts and sign in again.",
            "Check that the date and time on your computer are correct.",
            "Try another browser to find out whether it is a browser problem.",
            "Contact IT support with the application name and the error text."]),
        ("Requesting Access to an Application or System", "access_policy", [
            "Submit an access request in the IT service portal and name the application.",
            "Give the access level you need and the business reason.",
            "Wait for approval from your manager and the system owner.",
            "IT will grant access and confirm by email; sign in again to refresh permissions."]),
        ("New Joiner Account Setup", "access_policy", [
            "The manager submits a new joiner request with the start date and job role.",
            "IT creates the account, mailbox and standard application access.",
            "The new employee receives sign-in instructions on the first day.",
            "Complete multi-factor authentication setup at the first sign-in."]),
        ("Cannot Open SharePoint or Teams Site: Permission Denied", "access_policy", [
            "Check that you are signed in with your work account.",
            "Click Request access on the page and add a short reason.",
            "Ask the site owner to add you to the members group.",
            "Sign out and back in after you are added.",
            "Contact IT support if the owner is not available."]),
        ("Remove Access for a Leaver", "access_policy", [
            "The manager submits a leaver request with the last working day.",
            "IT disables the account and removes access on that date.",
            "The mailbox and files are handed over to the manager as required.",
            "Company equipment must be returned before the leaving date."]),
        ("Change of Role: Updating Access Permissions", "access_policy", [
            "The manager submits an access change request with the new job role.",
            "List the applications to add and those to remove.",
            "IT updates the permissions after approval.",
            "Sign out and back in to receive the new access."]),
    ],
    "Security": [
        ("Clicked a Suspicious Link or Opened a Suspicious Attachment", "phishing_sop", [
            "Disconnect from the network or turn off Wi-Fi immediately.",
            "Do not enter any more information or passwords.",
            "Report the incident to the security team right away.",
            "Change your password from a clean device once the security team advises.",
            "Keep the email and do not delete it, so the team can investigate."]),
        ("Lost or Stolen Laptop or Phone", "incident_response_sop", [
            "Report the loss to the security team and the help desk immediately.",
            "Report theft to the police and note the report number.",
            "IT will remotely lock or wipe the device and disable its access.",
            "Change your passwords from another device.",
            "List any sensitive data that was stored on the device."]),
        ("Unknown Sign-In Alert or Suspicious Account Activity", "incident_response_sop", [
            "Do not ignore the alert, and sign in from a trusted device.",
            "Change your password and sign out of all sessions.",
            "Check that multi-factor authentication is still set up as you expect.",
            "Report the alert to the security team with the time and location shown."]),
        ("Antivirus Warning or Threat Detected", "incident_response_sop", [
            "Do not dismiss the warning; note the threat name shown.",
            "Let the antivirus quarantine or remove the item.",
            "Disconnect from the network if the threat is marked as active.",
            "Report the warning to the security team with a screenshot."]),
        ("Sensitive Data Sent to the Wrong Recipient", "data_protection_sop", [
            "Try to recall the message in Outlook straight away.",
            "Report the incident to the security or data protection team immediately.",
            "Write down what was sent, to whom, and when.",
            "Do not contact the recipient yourself unless the team asks you to."]),
        ("Suspicious USB Device or Unknown Hardware Found", "incident_response_sop", [
            "Do not plug the device into any computer.",
            "Hand it to the security team or the help desk.",
            "Report where and when you found it.",
            "Only use USB devices that were issued by the company."]),
        ("Fake Invoice or Urgent Payment Request", "phishing_sop", [
            "Do not pay, click links, or open attachments in the message.",
            "Check the sender's address carefully for small changes.",
            "Confirm the request with the person using a known phone number, not the number in the message.",
            "Report the message to the security team and the finance team."]),
        ("Suspicious Phone Call or Message Asking for Credentials", "phishing_sop", [
            "Do not give your password, codes, or personal details to anyone.",
            "Hang up and call back using the official company number.",
            "Remember that IT staff will never ask for your password.",
            "Report the call to the security team with the number and time."]),
        ("Suspected Compromised Account", "incident_response_sop", [
            "Change your password immediately from a trusted device.",
            "Sign out of all sessions and check your mailbox rules for unknown forwarding.",
            "Review recent sign-in activity for places you do not recognise.",
            "Report the incident to the security team so they can check for further access."]),
    ],
}
